"""
discount_authenticity.py — Fake Discount & Coupon Stacking Verification Radar.

Strictly Zero Mock Data:
Analyzes genuine 90-day recorded price histories against retailer-advertised "Was" / original prices:
1. Detects artificially inflated list prices ("Was $120, Now $60!" when it was never sold above $70).
2. Calculates current markdown depth relative to the product's authentic 90-day average promotion.
3. Evaluates store coupon stacking, price-match eligibility, and manufacturer rebate advisories.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
from app.services.currency import convert_currency
from app.services.price_sanity import trusted_histories


def analyze_discount_authenticity(
    current_price: float,
    original_price: Optional[float],
    currency: str,
    price_histories: List[Any],
    store_name: str = "Store",
    pdp_url: str = "",
    target_currency: str = "USD"
) -> Dict[str, Any]:
    """
    Computes authentic discount provenance and verifies if advertised promotions are genuine or inflated.
    """
    norm_current = convert_currency(current_price, currency, target_currency)
    if norm_current is None:
        # No exchange rate for the pair: judge the discount in the listing's own currency (the result's `currency` says so) instead of
        # comparing a native amount with converted history or guessing a rate.
        target_currency = (currency or "USD").upper().strip()
        norm_current = float(current_price)
        norm_original = float(original_price) if original_price else None
    else:
        norm_original = convert_currency(original_price, currency, target_currency) if original_price else None

    # Parse real historical data points
    now = datetime.now(timezone.utc)
    cutoff_90d = now - timedelta(days=90)

    valid_hist_prices = []
    stamps = []
    for h in trusted_histories(price_histories):
        p = getattr(h, "price", None)
        curr = getattr(h, "currency", currency)
        rec_time = getattr(h, "recorded_at", None)

        try:
            p_val = float(p) if p is not None else 0.0
        except (ValueError, TypeError):
            continue

        if p_val > 0:
            norm_p = convert_currency(p_val, curr, target_currency)
            if norm_p is None:
                continue    # a reading in a currency with no rate cannot be compared with the current price
            # Outlier sanity filter
            if norm_current > 0 and (norm_p < 0.1 * norm_current or norm_p > 10.0 * norm_current):
                continue
            
            if rec_time:
                if rec_time.tzinfo is None:
                    rec_time_aware = rec_time.replace(tzinfo=timezone.utc)
                else:
                    rec_time_aware = rec_time.astimezone(timezone.utc)
                if rec_time_aware >= cutoff_90d:
                    valid_hist_prices.append(norm_p)
                    stamps.append(rec_time_aware)
            else:
                valid_hist_prices.append(norm_p)

    # Evidence rule: a verdict about the list price or the "all-time" low needs real history, not a few readings taken within hours.
    history_readings = len(valid_hist_prices)
    history_days = round((max(stamps) - min(stamps)).total_seconds() / 86400, 1) if len(stamps) > 1 else 0.0
    enough_history = history_readings >= 3 and history_days >= 7

    valid_hist_prices.append(norm_current)

    hist_min = min(valid_hist_prices)
    hist_max = max(valid_hist_prices)
    hist_avg = sum(valid_hist_prices) / len(valid_hist_prices)

    # Calculate advertised discount
    advertised_discount_pct = 0.0
    is_fake_discount = False
    inflation_gap = 0.0

    if norm_original and norm_original > norm_current:
        advertised_discount_pct = round(((norm_original - norm_current) / norm_original) * 100.0, 1)
        
        # Fake discount detection:
        # If the advertised "Was" price is > 15% higher than the maximum historical price ever recorded in 90 days,
        # the retailer artificially jacked up the list price to make the discount look bigger.
        if enough_history and norm_original > (hist_max * 1.15):
            is_fake_discount = True
            inflation_gap = round(norm_original - hist_max, 2)

    # Authentic discount relative to real historical average selling price
    authentic_discount_vs_avg = round(((hist_avg - norm_current) / hist_avg) * 100.0, 1) if hist_avg > norm_current else 0.0

    # Coupon stacking and store policy advice (Static consumer tips — verify at checkout)
    stacking_tips = []
    domain_lower = pdp_url.lower()

    if "bestbuy.com" in domain_lower:
        stacking_tips.append("Best Buy Price Match Guarantee: Eligible for 1-click price match against Amazon & Target. (General saving tip, verify at checkout)")
        stacking_tips.append("My Best Buy Plus/Total members often have additional 10% coupon codes at checkout. (General saving tip, verify at checkout)")
    elif "target.com" in domain_lower:
        stacking_tips.append("Target Circle: Check Target App for 5% Circle Card discount or 10-20% category bonus. (General saving tip, verify at checkout)")
        stacking_tips.append("Target 14-day price match window is active after purchase. (General saving tip, verify at checkout)")
    elif "walmart.com" in domain_lower:
        stacking_tips.append("Walmart Cash / Capital One Walmart Card provides 5% cashback on store purchases. (General saving tip, verify at checkout)")
    elif "newegg.com" in domain_lower:
        stacking_tips.append("Newegg Combo Up discounts & Mail-in Rebates (MIR) stack with promo code coupons. (General saving tip, verify at checkout)")
    elif "nike.com" in domain_lower:
        stacking_tips.append("Nike Member promo codes (e.g. 20% off sale styles) frequently stack on sale prices. (General saving tip, verify at checkout)")
    else:
        stacking_tips.append("Check retailer homepage banner or coupon extensions for extra 5-10% promo codes. (General saving tip, verify at checkout)")


    # Status verdict
    if not enough_history:
        verdict = "INSUFFICIENT_HISTORY"
        verdict_label = "Not Enough History Yet"
        badge_color = "slate"
        claim = f"The store advertises {advertised_discount_pct}% off its list price, which cannot be checked yet. " if advertised_discount_pct else ""
        explanation = (
            f"{claim}Only {history_readings} earlier price {'reading' if history_readings == 1 else 'readings'} over {history_days:.0f} {'day' if round(history_days) == 1 else 'days'} are on record; PriceHound needs at least 3 readings "
            f"spread over 7 days before it will call a discount real, inflated or an all-time low."
        )
    elif is_fake_discount:
        verdict = "INFLATED_WAS_PRICE"
        verdict_label = "Inflated List Price Detected"
        badge_color = "red"
        explanation = (
            f"Retailer advertised a {advertised_discount_pct}% discount from {target_currency} {norm_original:.2f}, "
            f"but this item was never recorded above {target_currency} {hist_max:.2f} in the {history_days:.0f} days it has been tracked. "
            f"True savings vs historical average is {authentic_discount_vs_avg}%."
        )
    elif advertised_discount_pct >= 20.0 and authentic_discount_vs_avg >= 15.0:
        verdict = "GENUINE_DEAL"
        verdict_label = "Verified Genuine Discount"
        badge_color = "emerald"
        explanation = (
            f"Verified authentic discount. Current price ({target_currency} {norm_current:.2f}) is "
            f"{authentic_discount_vs_avg}% below its 90-day average selling price ({target_currency} {hist_avg:.2f})."
        )
    elif norm_current <= hist_min + 0.01:
        verdict = "ALL_TIME_LOW"
        verdict_label = "Verified All-Time Low"
        badge_color = "emerald"
        explanation = "Current price matches or beats the lowest recorded price in tracking history."
    else:
        verdict = "MODEST_PROMOTION"
        verdict_label = "Standard Market Price"
        badge_color = "blue"
        explanation = f"Price is within normal historical trading variance for {store_name}."

    return {
        "current_price": norm_current,
        "advertised_original_price": norm_original,
        "advertised_discount_pct": advertised_discount_pct,
        "is_fake_discount": is_fake_discount,
        "inflation_gap": inflation_gap,
        "historical_avg_price": round(hist_avg, 2),
        "historical_min_price": round(hist_min, 2),
        "historical_max_price": round(hist_max, 2),
        "authentic_discount_vs_avg": authentic_discount_vs_avg,
        "verdict": verdict,
        "verdict_label": verdict_label,
        "badge_color": badge_color,
        "explanation": explanation,
        "stacking_tips": stacking_tips,
        "currency": target_currency,
        "data_points_analyzed": len(valid_hist_prices),
        "history_days": history_days,
        "enough_history": enough_history,
    }
