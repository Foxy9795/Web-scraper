"""Pure rules for 'the price dropped' alerts (the scheduler calls these; no database, no network)."""
from __future__ import annotations

from typing import Optional

PERCENT_DROP = "PERCENT_DROP"    # alert_type: tell me when the price falls by at least threshold_value percent
MIN_PERCENT, MAX_PERCENT = 1.0, 90.0


def drop_threshold(alert_type: Optional[str], threshold_value: Optional[float], global_min_pct: float) -> float:
    """The percent a drop must reach for this alert: the alert's own number for a PERCENT_DROP alert, else the global setting."""
    if (alert_type or "").upper() == PERCENT_DROP and threshold_value:
        return min(max(float(threshold_value), MIN_PERCENT), MAX_PERCENT)
    return global_min_pct


def hits_drop(old_price: Optional[float], new_price: Optional[float], threshold_pct: float) -> bool:
    """True when both prices are known, the price fell, and it fell by at least threshold_pct percent. Same currency is the caller's job."""
    if not old_price or not new_price or old_price <= 0 or new_price <= 0 or old_price <= new_price:
        return False
    return (old_price - new_price) / old_price * 100.0 >= threshold_pct
