from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
from app.services.currency import convert_currency
from app.models.enums import DataSource
from app.services.price_sanity import trusted_histories


def compute_listing_deal_metrics(
    current_price: Optional[float],
    original_price: Optional[float],
    currency: str,
    price_histories: List[Any],
    target_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Computes authentic deal metrics for a product listing based ONLY on stored PriceHistory records.
    Calculates historical low confidence score from real DataSource provenance.
    Never invents baselines or synthetic discounts.
    """
    if current_price is None or current_price <= 0:
        return {
            "current_price": None,
            "target_currency_price": None,
            "is_lowest_in_90_days": False,
            "is_all_time_low": False,
            "percentile_90_days": None,
            "discount_percent": 0.0,
            "historical_low_90d": None,
            "historical_high_90d": None,
            "deal_rating": "UNAVAILABLE",
            "verified_scrape_count": 0,
            "confidence_score": 0,
            "confidence_label": "No Data"
        }

    now = datetime.now(timezone.utc)
    ninety_days_ago = now - timedelta(days=90)

    # Convert current price to target currency for comparisons. With no exchange rate for the pair the metrics are computed in the
    # listing's own currency instead (readings quoted in another currency are skipped) and `target_currency_price` stays None,
    # so a native amount is never presented as a converted one.
    norm_current = convert_currency(current_price, currency, target_currency)
    converted = norm_current is not None
    if not converted:
        target_currency = (currency or "USD").upper().strip()
        norm_current = float(current_price)

    # Filter real recorded price histories
    hist_prices_all = []
    hist_prices_90d = []
    verified_scrapes = 0
    provenance_weights = []
    newest_seen = None
    stamps = []   # when each stored reading was taken, to know how much real history exists

    for h in trusted_histories(price_histories):
        rec_time = getattr(h, "recorded_at", None)
        p = getattr(h, "price", None)
        curr = getattr(h, "currency", currency)
        source = getattr(h, "data_source", DataSource.SCRAPED_LIVE)

        try:
            p_float = float(p) if p is not None else 0.0
        except (ValueError, TypeError):
            continue

        if p_float > 0:
            norm_p = convert_currency(p_float, curr, target_currency)
            if norm_p is None:
                continue    # a reading in a currency with no rate cannot be compared with the current price
            # Outlier Sanity Filter: reject extreme anomalies (< 0.1x or > 10x current price)
            if norm_current > 0 and (norm_p < 0.10 * norm_current or norm_p > 10.0 * norm_current):
                continue

            hist_prices_all.append(norm_p)
            verified_scrapes += 1

            # Weight by data provenance reliability
            if source in (DataSource.SCRAPED_LIVE, "scraped_live", "BROWSER_EXTENSION"):
                provenance_weights.append(1.0)
            elif source in (DataSource.MANUAL_OVERRIDE, "manual_override"):
                provenance_weights.append(0.85)
            elif source in (DataSource.STALE, "stale"):
                provenance_weights.append(0.5)
            else:
                provenance_weights.append(0.7)

            if rec_time:
                if rec_time.tzinfo is None:
                    rec_time_aware = rec_time.replace(tzinfo=timezone.utc)
                else:
                    rec_time_aware = rec_time.astimezone(timezone.utc)
                stamps.append(rec_time_aware)
                if rec_time_aware >= ninety_days_ago:
                    hist_prices_90d.append(norm_p)
            # The newest moment the store was seen at this reading's price (an unchanged re-read extends the row).
            confirmed = getattr(h, "confirmed_until", None)
            seen = confirmed or rec_time
            if seen:
                seen = seen.replace(tzinfo=timezone.utc) if seen.tzinfo is None else seen.astimezone(timezone.utc)
                if newest_seen is None or seen > newest_seen:
                    newest_seen = seen

    # Evidence rule (also used by discount_authenticity): a "lowest ever" claim needs at least 3 earlier readings spread over 7+ days.
    # With a single reading the current price would trivially be its own all-time low, so no such claim is made.
    history_readings = len(hist_prices_all)
    history_days = round((now - min(stamps)).total_seconds() / 86400, 1) if stamps else 0.0
    enough_history = history_readings >= 3 and history_days >= 7

    # "Lowest" claims compare the current price with EARLIER readings only (never with itself).
    earlier_all = list(hist_prices_all)
    earlier_90d = list(hist_prices_90d)

    # Include current price in the historical spectrum
    hist_prices_all.append(norm_current)
    hist_prices_90d.append(norm_current)
    verified_scrapes += 1
    provenance_weights.append(1.0)

    min_all = min(hist_prices_all)
    min_90d = min(hist_prices_90d)
    max_90d = max(hist_prices_90d)

    # A low needs a price that has actually moved (a flat history makes every price its own "lowest"), and a current reading that is fresh.
    fresh = newest_seen is not None and (now - newest_seen) < timedelta(hours=48)
    moved = (max_90d - min_90d) > max(0.01 * min_90d, 0.5)
    low_ok = enough_history and fresh and moved
    is_all_time_low = bool(low_ok and earlier_all and norm_current <= min(earlier_all) + 0.01 and (max(earlier_all + [norm_current]) - min(earlier_all + [norm_current])) > max(0.01 * min_all, 0.5))
    is_lowest_90d = bool(low_ok and earlier_90d and norm_current <= min(earlier_90d) + 0.01)

    # Compute genuine discount percentage only if authentic original_price was scraped
    discount_pct = 0.0
    if original_price and original_price > current_price and original_price <= (current_price * 10):
        discount_pct = round(((original_price - current_price) / original_price) * 100.0, 1)

    # Calculate 90-day price percentile (0% = lowest price, 100% = highest price)
    if enough_history and len(hist_prices_90d) > 1 and max_90d > min_90d:
        percentile_90d = round(((norm_current - min_90d) / (max_90d - min_90d)) * 100.0, 1)
    else:
        percentile_90d = None   # unknown, not a made-up 50%

    # Authentic Deal Rating: a verdict needs real history (3+ readings over 7+ days, CLAUDE.md "Evidence rule for verdicts"). The discount against the page's own
    # crossed-out price is a claim by the store, not evidence, so on its own it never makes a "STEAL".
    if not enough_history:
        deal_rating = "NOT_ENOUGH_HISTORY"
    elif (discount_pct >= 30.0 and low_ok) or (is_all_time_low and discount_pct >= 20.0):      # the store's own crossed-out price alone is never a STEAL
        deal_rating = "STEAL"
    elif is_all_time_low or is_lowest_90d or discount_pct >= 15.0:
        deal_rating = "GREAT_DEAL"
    elif discount_pct >= 5.0 or (percentile_90d is not None and percentile_90d <= 35.0):
        deal_rating = "GOOD_PRICE"
    else:
        deal_rating = "FAIR_PRICE"

    # Compute Historical Low Confidence Score (0 - 100%)
    # Factors: Sample depth (>= 10 scrapes = 100% volume score) * Provenance quality average
    volume_factor = min(1.0, verified_scrapes / 10.0)
    provenance_factor = sum(provenance_weights) / len(provenance_weights) if provenance_weights else 1.0
    confidence_pct = round((volume_factor * 0.5 + provenance_factor * 0.5) * 100)

    if not enough_history:
        confidence_label = f"Not enough history yet ({verified_scrapes} reading{'' if verified_scrapes == 1 else 's'} at this store)"
    elif confidence_pct >= 90:
        confidence_label = f"Verified ({verified_scrapes} readings at this store)"
    elif confidence_pct >= 70:
        confidence_label = f"High Confidence ({verified_scrapes} Scrapes)"
    elif confidence_pct >= 50:
        confidence_label = f"Moderate Confidence ({verified_scrapes} Scrapes)"
    else:
        confidence_label = f"Initial Sample ({verified_scrapes} Scrapes)"

    return {
        "current_price": current_price,
        "target_currency_price": norm_current if converted else None,
        "metrics_currency": target_currency,
        "is_lowest_in_90_days": is_lowest_90d,
        "is_all_time_low": is_all_time_low,
        "has_enough_history": enough_history,
        "history_readings": history_readings,
        "history_days": history_days,
        "percentile_90_days": percentile_90d,
        "discount_percent": discount_pct,
        "historical_low_90d": min_90d,
        "historical_high_90d": max_90d,
        "deal_rating": deal_rating,
        "verified_scrape_count": verified_scrapes,
        "confidence_score": confidence_pct,
        "confidence_label": confidence_label
    }
