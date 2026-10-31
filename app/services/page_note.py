"""
What PriceHound can honestly say about one tracked page for the extension's small note and popup.

Only facts: the stored price in its own currency, when and from where it was read, and how many readings exist. A "lowest in 90 days" figure is given only
when there are at least MIN_READINGS readings, in the listing's own currency, that span at least MIN_SPAN_DAYS days (CLAUDE.md "Evidence rule for verdicts").
No verdict words, no ratings and no confidence labels: those need data this tool does not have yet. Amounts are never converted.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from app.services.price_sanity import trusted_histories

MIN_READINGS = 3
MIN_SPAN_DAYS = 7
WINDOW_DAYS = 90


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def history_summary(currency: str, histories: Optional[Iterable[Any]], now: Optional[datetime] = None) -> dict:
    """{readings, first_seen_at, low_90d: {price, currency} | None} from readings quoted in `currency` only."""
    now = now or datetime.now(timezone.utc)
    cur = (currency or "USD").upper().strip()
    rows = []
    # Same currency first: the outlier filter compares prices with their median, which is meaningless across currencies.
    same = [h for h in (histories or []) if str(getattr(h, "currency", cur) or cur).upper().strip() == cur]
    for h in trusted_histories(same):
        price, stamp = getattr(h, "price", None), _utc(getattr(h, "recorded_at", None))
        h_cur = str(getattr(h, "currency", cur) or cur).upper().strip()
        if price and price > 0 and stamp and h_cur == cur:
            rows.append((stamp, float(price)))
    rows.sort()
    out = {"readings": len(rows), "first_seen_at": rows[0][0].isoformat() if rows else None, "low_90d": None}
    window = [(s, p) for s, p in rows if s >= now - timedelta(days=WINDOW_DAYS)]
    if len(window) >= MIN_READINGS and (window[-1][0] - window[0][0]) >= timedelta(days=MIN_SPAN_DAYS):
        out["low_90d"] = {"price": min(p for _, p in window), "currency": cur}
    return out
