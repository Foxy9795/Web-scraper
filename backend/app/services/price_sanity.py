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


def is_price_anomalous(old_price: Optional[float], new_price: Optional[float]) -> bool:
    """True when `new_price` is implausibly far from `old_price` (both must be positive numbers)."""
    if not old_price or not new_price or old_price <= 0 or new_price <= 0:
        return False
    ratio = new_price / old_price
    return ratio < ANOMALY_LOW_RATIO or ratio > ANOMALY_HIGH_RATIO


def is_flagged_history(entry: Any) -> bool:
    """True for a PriceHistory row (or compatible object) that was recorded as FLAGGED_ANOMALY."""
    source = getattr(entry, "data_source", None)
    return source == DataSource.FLAGGED_ANOMALY or str(getattr(source, "value", source)).lower() == "flagged_anomaly"


def trusted_histories(histories: Optional[Iterable[Any]]) -> List[Any]:
    """Price-history rows that may be used for lows/highs/forecasts (flagged anomalies are excluded)."""
    return [h for h in (histories or []) if not is_flagged_history(h)]


def is_confirmed_by_previous_reading(previous: Optional[Any], new_price: Optional[float]) -> bool:
    """
    A suspicious price is accepted as the new level once the *previous* reading was also flagged and
    sits within CONFIRMATION_TOLERANCE of it (two consecutive consistent scrapes = real change).
    """
    if previous is None or not new_price or new_price <= 0 or not is_flagged_history(previous):
        return False
    prev_price = getattr(previous, "price", None)
    if not prev_price or prev_price <= 0:
        return False
    return abs(new_price - prev_price) / prev_price <= CONFIRMATION_TOLERANCE
