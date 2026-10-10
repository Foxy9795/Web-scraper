"""
scrape_cadence.py — how often should THIS listing be re-scraped?

Pure functions (no DB, no clock) so the policy is unit-testable. The scheduler loads the inputs and calls
`required_interval_seconds`.

    base           store tier: A 1 h, B 6 h, C 24 h (unknown tier -> B)
    x 0.5          volatile listing: >= 3 price changes in the last 14 days
    x 0.5          within 10 % of (or already below) an active alert's target price in the listing's currency
    x 2            stable listing: >= 5 observations over >= 14 days and no change at all in the last 30 days
    x 2^failures   consecutive failed scrapes (most recent first), so a dead listing stops costing a request every cycle
                   - a TRANSIENT failure (timeout, network, empty body, unclassified) retries from 1 h (1 h, 2 h, 4 h ...), never later than the plain rule
                   - a WALL failure (CAPTCHA, WAF challenge, login gate) keeps the plain backoff and waits at least 12 h: asking a wall again soon only makes it stricter;
                     the listing is handed to the browser extension (GET /extension/due lists every listing whose last attempt failed)
    jitter         +-10 % (spreads load); floor 15 minutes; ceiling 7 days

Floors/ceilings are applied last. A listing at the failure ceiling is still probed once a week so it can recover.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, Optional, Sequence, Tuple

TIER_BASE_SECONDS = {"a": 3600, "b": 21600, "c": 86400}
DEFAULT_BASE_SECONDS = 21600
FLOOR_SECONDS = 900
CEILING_SECONDS = 7 * 86400
VOLATILE_CHANGES_14D = 3
STABLE_MIN_OBSERVATIONS = 5
TARGET_PROXIMITY = 0.10
PRICE_EPSILON = 0.005
TRANSIENT_RETRY_SECONDS = 3600
WALL_MIN_SECONDS = 12 * 3600
WALL_CATEGORIES = frozenset({"CAPTCHA_TRIGGERED", "WAF_CHALLENGE_BLOCKED", "LOGIN_WALL_GATED"})
TRANSIENT_CATEGORIES = frozenset({"TIMEOUT", "DNS_OR_NETWORK_ERROR", "EMPTY_RESPONSE_BODY", "UNKNOWN"})


def failure_kind(error_category: Optional[str]) -> Optional[str]:
    """'wall' | 'transient' | None (an ordinary failure: the page was read but no price came out)."""
    category = (error_category or "").upper()
    if category in WALL_CATEGORIES:
        return "wall"
    if category in TRANSIENT_CATEGORIES:
        return "transient"
    return None


def tier_base_seconds(tier: object) -> int:
    t = getattr(tier, "value", tier)
    t = str(t or "").lower()
    if "tier_a" in t or t == "a":
        return TIER_BASE_SECONDS["a"]
    if "tier_c" in t or t == "c":
        return TIER_BASE_SECONDS["c"]
    if "tier_b" in t or t == "b":
        return TIER_BASE_SECONDS["b"]
    return DEFAULT_BASE_SECONDS


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def count_price_changes(history: Sequence[Tuple[datetime, float]], since: datetime) -> int:
    """Number of times the price moved between consecutive observations at or after `since` (history oldest->newest)."""
    pts = sorted(((_aware(t), p) for t, p in history if p and p > 0), key=lambda x: x[0])
    changes = 0
    prev: Optional[float] = None
    for t, p in pts:
        if prev is not None and t >= since and abs(p - prev) > max(PRICE_EPSILON, prev * 0.005):
            changes += 1
        prev = p
    return changes


def classify_volatility(history: Sequence[Tuple[datetime, float]], now: datetime) -> str:
    """'volatile' | 'stable' | 'normal'."""
    if count_price_changes(history, now - timedelta(days=14)) >= VOLATILE_CHANGES_14D:
        return "volatile"
    pts = [(_aware(t), p) for t, p in history if p and p > 0]
    if len(pts) >= STABLE_MIN_OBSERVATIONS:
        oldest = min(t for t, _ in pts)
        if (now - oldest) >= timedelta(days=14) and count_price_changes(history, now - timedelta(days=30)) == 0:
            return "stable"
    return "normal"


def near_alert_target(current_price: Optional[float], currency: Optional[str], alerts: Iterable[Tuple[float, str]]) -> bool:
    """True when the price is already at/below an alert target or within TARGET_PROXIMITY above it (same currency only)."""
    if not current_price or current_price <= 0:
        return False
    cur = (currency or "USD").upper()
    for target, tcur in alerts:
        if not target or target <= 0 or (tcur or "USD").upper() != cur:
            continue
        if current_price <= target * (1 + TARGET_PROXIMITY):
            return True
    return False


def required_interval_seconds(
    *,
    tier: object,
    history: Sequence[Tuple[datetime, float]],
    now: datetime,
    current_price: Optional[float] = None,
    currency: Optional[str] = None,
    alert_targets: Iterable[Tuple[float, str]] = (),
    consecutive_failures: int = 0,
    failure_kind: Optional[str] = None,
    rng: Callable[[], float] = random.random,
) -> int:
    seconds = float(tier_base_seconds(tier))
    vol = classify_volatility(history, now)
    if vol == "volatile":
        seconds *= 0.5
    elif vol == "stable":
        seconds *= 2.0
    if near_alert_target(current_price, currency, alert_targets):
        seconds *= 0.5
    if consecutive_failures > 0:
        plain = seconds * 2 ** min(consecutive_failures, 8)
        if failure_kind == "transient":
            seconds = min(plain, TRANSIENT_RETRY_SECONDS * 2 ** min(consecutive_failures - 1, 8))
        elif failure_kind == "wall":
            seconds = max(plain, WALL_MIN_SECONDS)
        else:
            seconds = plain
    seconds *= 0.9 + 0.2 * rng()
    return int(max(FLOOR_SECONDS, min(CEILING_SECONDS, seconds)))


def consecutive_failures(attempt_successes_newest_first: Sequence[bool]) -> int:
    n = 0
    for ok in attempt_successes_newest_first:
        if ok:
            break
        n += 1
    return n


def due(last_scraped_at: Optional[datetime], interval_seconds: int, now: datetime) -> bool:
    return last_scraped_at is None or (now - _aware(last_scraped_at)).total_seconds() >= interval_seconds
