"""
Price movement analytics from a product's own recorded history: how fast the price is moving, how volatile it is, and whether today's price is
unusual for it.

Every figure appears only when the history can support it (`reason` explains each missing one); nothing is estimated from too little data and
no "confidence" number is made up. Pure functions, no I/O: callers pass readings already converted to one currency.
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Sequence, Tuple

Reading = Tuple[datetime, float]

MIN_READINGS_VOLATILITY = 5
MIN_READINGS_ANOMALY = 8
MIN_DAYS_ANOMALY = 3.0


def _utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def _trend(change_pct: float) -> str:
    if change_pct <= -25:
        return "FLASH_DROP"
    if change_pct <= -10:
        return "RAPID_DROP"
    if change_pct <= -2:
        return "DECLINING"
    if change_pct >= 5:
        return "RISING"
    return "STABLE"


def analyze_price_movement(history: Sequence[Reading], current_price: Optional[float], now: Optional[datetime] = None) -> Dict[str, Any]:
    now = _utc(now or datetime.now(timezone.utc))
    readings = sorted(((_utc(t), float(p)) for t, p in history if p and p > 0), key=lambda r: r[0])
    result: Dict[str, Any] = {
        "readings": len(readings),
        "span_days": round((readings[-1][0] - readings[0][0]).total_seconds() / 86400, 2) if len(readings) > 1 else 0.0,
        "lowest": min((p for _, p in readings), default=None),
        "highest": max((p for _, p in readings), default=None),
        "change_24h": None, "trend": None, "volatility": None, "unusually_low": None, "z_score": None,
        "reasons": {},
    }
    if not readings or not current_price or current_price <= 0:
        result["reasons"]["all"] = "No price readings yet."
        return result

    # 24-hour change: needs a real reading from about a day ago (the latest one at or before now - 24h, no older than 7 days)
    cutoff = now - timedelta(hours=24)
    older = [r for r in readings if r[0] <= cutoff and r[0] >= now - timedelta(days=7)]
    if older:
        then_at, then_price = older[-1]
        change = current_price - then_price
        pct = change / then_price * 100
        result["change_24h"] = {"amount": round(change, 2), "percent": round(pct, 2), "from_price": round(then_price, 2),
                                "hours_between": round((now - then_at).total_seconds() / 3600, 1)}
        result["trend"] = _trend(pct)
    else:
        result["reasons"]["change_24h"] = "Needs a reading from about 24 hours ago (up to 7 days old)."

    prices = [p for _, p in readings]
    mean = sum(prices) / len(prices)
    if len(prices) >= MIN_READINGS_VOLATILITY and mean > 0:
        std = math.sqrt(sum((p - mean) ** 2 for p in prices) / (len(prices) - 1))
        result["volatility"] = round(std / mean, 4)       # coefficient of variation: 0.02 = prices usually move about 2%
    else:
        result["reasons"]["volatility"] = f"Needs at least {MIN_READINGS_VOLATILITY} verified readings (has {len(prices)}; readings the store's own page did not confirm are not counted)."

    if len(prices) >= MIN_READINGS_ANOMALY and result["span_days"] >= MIN_DAYS_ANOMALY:
        prior = prices[:-1] if abs(prices[-1] - current_price) < 0.005 else prices           # judge today's price against the earlier ones
        pm = sum(prior) / len(prior)
        ps = math.sqrt(sum((p - pm) ** 2 for p in prior) / (len(prior) - 1)) if len(prior) > 1 else 0.0
        z = (current_price - pm) / max(ps, 0.01 * pm)        # spread floored at 1% of the mean, so a flat history still scores a big move
        result["z_score"] = round(z, 2)
        result["unusually_low"] = z <= -3.0
    else:
        result["reasons"]["unusually_low"] = f"Needs at least {MIN_READINGS_ANOMALY} readings over {MIN_DAYS_ANOMALY:.0f}+ days (has {len(prices)} over {result['span_days']} days)."
    return result
