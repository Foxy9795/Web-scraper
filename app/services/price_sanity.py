"""
price_sanity.py — shared guard rails against bad price readings.

A scrape that suddenly reports a price 85% lower (or 6x higher) than the last known value is far more
likely to be a parsing mistake (cents/dollars confusion, an accessory price, a financing "per month"
figure) than a real market move. Left unchecked such a reading would:

  * overwrite the listing's current price,
  * fire "price drop!" alerts to users,
  * become the permanent "all-time low" in every historical-low badge.

The rules here are intentionally tiny and dependency free so the scheduler, the on-demand ingest/rescrape
endpoints and the deal-metric calculators all share exactly one definition.
"""

from typing import Any, Iterable, List, Optional

from app.models.enums import DataSource

ANOMALY_LOW_RATIO = 0.15    # new < 15% of the previous price
ANOMALY_HIGH_RATIO = 6.0    # new > 6x the previous price
CONFIRMATION_TOLERANCE = 0.05  # two flagged readings within 5% of each other are "the new price"


MEDIAN_LOW_RATIO = 0.5      # against the median of the recent trusted readings (3+ of them): below half or above 2.5x is held for confirmation
MEDIAN_HIGH_RATIO = 2.5
MIN_READINGS_FOR_MEDIAN = 3


def reference_price(recent_trusted_prices: Optional[Iterable[float]]) -> Optional[float]:
    """Median of the recent trusted readings, None with fewer than MIN_READINGS_FOR_MEDIAN. One bad accepted reading cannot move a median."""
    prices = sorted(float(p) for p in (recent_trusted_prices or []) if p and p > 0)
    if len(prices) < MIN_READINGS_FOR_MEDIAN:
        return None
    mid = len(prices) // 2
    return prices[mid] if len(prices) % 2 else (prices[mid - 1] + prices[mid]) / 2


def is_price_anomalous(old_price: Optional[float], new_price: Optional[float], recent_trusted_prices: Optional[Iterable[float]] = None) -> bool:
    """True when `new_price` is implausibly far from `old_price` (both must be positive numbers), or, given the listing's recent trusted readings,
    from their median. The median catches a bad reading that was accepted earlier and became the "last price" (GBP 139.99 after 880.99)."""
    if not new_price or new_price <= 0:
        return False
    if old_price and old_price > 0:
        ratio = new_price / old_price
        if ratio < ANOMALY_LOW_RATIO or ratio > ANOMALY_HIGH_RATIO:
            return True
    ref = reference_price(recent_trusted_prices)
    if ref:
        ratio = new_price / ref
        return ratio < MEDIAN_LOW_RATIO or ratio > MEDIAN_HIGH_RATIO
    return False


async def recent_trusted_prices(session: Any, store_product_id: int, limit: int = 12) -> List[float]:
    """The listing's latest trusted (not flagged) prices, newest first."""
    from sqlalchemy import select
    from app.models.price_history import PriceHistory
    rows = (await session.execute(
        select(PriceHistory.price)
        .where(PriceHistory.store_product_id == store_product_id, PriceHistory.data_source != DataSource.FLAGGED_ANOMALY)
        .order_by(PriceHistory.recorded_at.desc())
        .limit(limit)
    )).scalars().all()
    return [float(p) for p in rows if p]


def is_flagged_history(entry: Any) -> bool:
    """True for a PriceHistory row (or compatible object) that was recorded as FLAGGED_ANOMALY."""
    source = getattr(entry, "data_source", None)
    return source == DataSource.FLAGGED_ANOMALY or str(getattr(source, "value", source)).lower() == "flagged_anomaly"


def trusted_histories(histories: Optional[Iterable[Any]]) -> List[Any]:
    """Price-history rows that may be used for lows/highs/forecasts (flagged anomalies are excluded)."""
    unflagged = [h for h in (histories or []) if not is_flagged_history(h)]
    if len(unflagged) < 3:
        return unflagged
    valid = [h for h in unflagged if getattr(h, "price", None) and getattr(h, "price") > 0]
    if len(valid) < 3:
        return unflagged
    sorted_prices = sorted(float(getattr(h, "price")) for h in valid)
    mid = len(sorted_prices) // 2
    med = sorted_prices[mid] if len(sorted_prices) % 2 else (sorted_prices[mid - 1] + sorted_prices[mid]) / 2.0
    if med <= 0:
        return unflagged
    return [h for h in unflagged if getattr(h, "price", None) and (0.2 * med <= float(getattr(h, "price")) <= 3.5 * med)]


def is_confirmed_by_previous_reading(previous: Optional[Any], new_price: Optional[float], earlier: Optional[Any] = None) -> bool:
    """
    A suspicious price is accepted as the new level once the *previous* reading was also flagged and
    sits within CONFIRMATION_TOLERANCE of it (two consecutive consistent scrapes = real change). When `earlier` is given (a jump away from the
    listing's median needs more proof) the reading before that must be flagged and consistent too: three consistent readings in a row.
    """
    if previous is None or not new_price or new_price <= 0 or not is_flagged_history(previous):
        return False
    prev_price = getattr(previous, "price", None)
    if not prev_price or prev_price <= 0:
        return False
    if abs(new_price - prev_price) / prev_price > CONFIRMATION_TOLERANCE:
        return False
    if earlier is not None:
        return is_confirmed_by_previous_reading(earlier, prev_price)
    return True
