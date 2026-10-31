"""Read-only insights computed from data that is already stored (no network, nothing estimated).

Each function answers one question and returns `None` / an `available: False` payload with a reason when the stored data cannot answer it:

  * volume_tiers_of(listing)        quantity-price schedule the store's own page declared (kept in `variants_json`)
  * effective_price_of(listing)     the price IF the store's stated coupon applies; only for a coupon whose terms the page states and that is not conditional
  * review_trend(reviews)           recent vs. older rating from stored, dated reviews; says "not enough" instead of guessing
  * unit_costs(title, price, ...)   cost per TB / per unit / per 100 g|ml from figures the TITLE states

These replace the optimistic defaults of the Antigravity port (`sentiment_drift` answered "stable" with no reviews, `spec_intelligence` rated a spec
"EXCELLENT" from invented thresholds and matched "se" inside any word).
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

from app.scraper import offer_details


# ----------------------------------------------------------------------------- volume tiers
def volume_tiers_of(listing: Any) -> Optional[Dict[str, Any]]:
    """The tier schedule / minimum order / "price shown in cart" a stored page read declared, or None when the stored read declared none."""
    raw = getattr(listing, "variants_json", None)
    if not raw:
        return None
    try:
        snap = json.loads(raw)
    except (TypeError, ValueError):
        return None
    extras = (snap or {}).get("extras") or {}
    tiers = [t for t in (extras.get("volume_tiers") or []) if isinstance(t, dict) and t.get("unit_price") and t.get("min_quantity")]
    moq = extras.get("min_order_quantity")
    hidden = extras.get("price_hidden_until_cart")
    if not tiers and not moq and not hidden:
        return None
    return {
        "tiers": [{"min_quantity": int(t["min_quantity"]), "max_quantity": t.get("max_quantity"), "unit_price": float(t["unit_price"])} for t in tiers],
        "min_order_quantity": moq,
        "price_hidden_until_cart": hidden,
        "read_at": snap.get("checked_at"),
    }


# ----------------------------------------------------------------------------- effective price
def effective_price_of(listing: Any, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """What the listing would cost with the coupon its own page states. None unless: a price is stored, the listing is not known out of stock,
    the coupon's percentage or amount was stated and unconditional (offer_details drops it when the text says "above", "first order", "members"...),
    and the stated validity date has not passed. The coupon may still need a code or a click: `how_to_apply` quotes the page."""
    price = getattr(listing, "current_price", None)
    pct = getattr(listing, "coupon_discount_pct", None)
    amount = getattr(listing, "coupon_discount_amount", None)
    if not price or price <= 0 or not (pct or amount):
        return None
    if getattr(listing, "in_stock", True) is False or getattr(listing, "stock_status", None) == "out_of_stock":
        return None
    if offer_details.is_expired(getattr(listing, "price_valid_until", None), now):
        return None
    effective = offer_details.coupon_price(price, pct, amount)
    if effective is None:
        return None
    return {
        "listed_price": price,
        "effective_price": effective,
        "saving": round(price - effective, 2),
        "coupon_discount_pct": pct,
        "coupon_discount_amount": amount,
        "coupon_code": getattr(listing, "coupon_code", None),
        "how_to_apply": getattr(listing, "coupon_text", None),
        "currency": getattr(listing, "currency", None),
        "valid_until": getattr(listing, "price_valid_until", None),
    }


# ----------------------------------------------------------------------------- review trend
_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d %B %Y", "%B %d, %Y", "%b %d, %Y", "%d %b %Y", "%d-%m-%Y", "%d/%m/%Y", "%B %Y")


def parse_review_date(text: Any) -> Optional[datetime]:
    """A review date as the store printed it; None when it cannot be read (never today's date)."""
    s = str(text or "").strip()
    s = re.sub(r"^reviewed\b.*?\bon\s+", "", s, flags=re.I) if re.match(r"reviewed\b", s, re.I) else re.sub(r"^on\s+", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" .,")
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _mean_var(values: List[float]):
    n = len(values)
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1) if n > 1 else 0.0
    return mean, var


def review_trend(reviews: Iterable[Dict[str, Any]], now: Optional[datetime] = None, recent_days: int = 90, min_each: int = 5) -> Dict[str, Any]:
    """Compares the mean rating of reviews from the last `recent_days` with older dated reviews. A review whose date cannot be read is counted but not used.
    `available` is False (with a reason) unless both windows hold at least `min_each` dated reviews. A change is only named when it is at least 0.4 stars
    AND larger than 1.64 standard errors of the difference; otherwise the answer is "no clear change"."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=recent_days)
    recent: List[float] = []
    older: List[float] = []
    total = undated = 0
    for r in reviews:
        total += 1
        try:
            rating = float(r.get("rating"))
        except (TypeError, ValueError):
            continue
        when = parse_review_date(r.get("review_date") or r.get("date"))
        if when is None:
            undated += 1
        elif when >= cutoff:
            recent.append(rating)
        else:
            older.append(rating)
    base = {"available": False, "reviews_stored": total, "undated": undated, "recent_days": recent_days, "recent_count": len(recent), "older_count": len(older),
            "recent_mean": None, "older_mean": None, "delta": None, "verdict": None, "reason": None}
    if total == 0:
        return {**base, "reason": "No reviews are stored for this product yet."}
    if len(recent) < min_each or len(older) < min_each:
        return {**base, "reason": f"Needs at least {min_each} dated reviews in the last {recent_days} days and {min_each} older ones; stored: {len(recent)} recent, {len(older)} older, {undated} without a readable date."}
    rm, rv = _mean_var(recent)
    om, ov = _mean_var(older)
    delta = rm - om
    se = math.sqrt(rv / len(recent) + ov / len(older))
    clear = abs(delta) >= 0.4 and (se == 0 or abs(delta) > 1.64 * se)
    verdict = "no_clear_change" if not clear else ("lower" if delta < 0 else "higher")
    return {**base, "available": True, "recent_mean": round(rm, 2), "older_mean": round(om, 2), "delta": round(delta, 2), "verdict": verdict,
            "reason": None}


# ----------------------------------------------------------------------------- unit costs from the title
_STORAGE_KIND = re.compile(r"\b(ssd|nvme|hdd|hard (?:disk|drive)|flash drive|usb (?:drive|stick|flash)|pen ?drive|micro ?sd|sd card|memory card|ram|ddr[345])\b", re.I)
_CAPACITY = re.compile(r"(?<![\w.])(\d{1,2}(?:\.\d)?|\d{2,5})\s?(tb|gb)\b", re.I)
_PACK = re.compile(r"(?:\bpack of\s*(\d{1,4})\b|\b(\d{1,4})[\s-]?(?:pack|pk|count|ct|pcs|pieces)\b)", re.I)
_QTY = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s?(kg|g|lbs?|oz|ml|l|fl\.? ?oz)\b", re.I)
_NOT_BY_WEIGHT = re.compile(r"\b(?:gddr\d?x?|graphics card|geforce|radeon|rtx|gtx|rx ?\d{3,4}|gpu)\b", re.I)
_TO_G = {"kg": 1000.0, "g": 1.0, "lb": 453.592, "lbs": 453.592, "oz": 28.3495}
_TO_ML = {"l": 1000.0, "ml": 1.0, "fl oz": 29.5735, "fl.oz": 29.5735, "fl. oz": 29.5735, "floz": 29.5735}


def unit_costs(title: str, price: Optional[float], currency: str = "") -> List[Dict[str, Any]]:
    """Cost per unit for figures the title states; an empty list when it states none (or there is no price). Each entry says which text it was read from."""
    if not title or not price or price <= 0:
        return []
    if _NOT_BY_WEIGHT.search(title):
        return []   # "16G" in a graphics card / phone title is memory, not 16 grams
    out: List[Dict[str, Any]] = []
    storage_kind = _STORAGE_KIND.search(title)
    caps = [(float(m.group(1)), m.group(2).lower(), m.group(0)) for m in _CAPACITY.finditer(title)]
    if storage_kind and caps:
        # the largest stated capacity is the device's; "16GB RAM + 1TB SSD" states two parts, so that title is left alone
        kinds = {("ram" if re.search(r"ram|ddr", k.group(0), re.I) else "storage") for k in _STORAGE_KIND.finditer(title)}
        if len(kinds) == 1 and len({round(c[0] * (1024 if c[1] == "tb" else 1)) for c in caps}) == 1:
            value, unit, text = caps[0]
            tb = value if unit == "tb" else value / 1024.0
            out.append({"kind": "per_tb", "label": "per TB", "value": round(price / tb, 2), "currency": currency, "read_from": text.strip()})
    pack = _PACK.search(title)
    count = int(next(g for g in pack.groups() if g)) if pack else None
    if count and count > 1:
        out.append({"kind": "per_unit", "label": "per unit", "value": round(price / count, 2), "currency": currency, "read_from": pack.group(0).strip()})
    if not count and not storage_kind:
        qtys = list(_QTY.finditer(title))
        if len(qtys) == 1:
            amount, unit = float(qtys[0].group(1)), re.sub(r"\s+", " ", qtys[0].group(2).lower())
            if unit in _TO_G and amount > 0:
                out.append({"kind": "per_100g", "label": "per 100 g", "value": round(price / (amount * _TO_G[unit]) * 100, 2), "currency": currency, "read_from": qtys[0].group(0)})
            elif amount > 0 and unit.replace(" ", "").replace(".", "") in {"ml", "l", "floz"}:
                factor = _TO_ML["fl oz"] if unit.replace(" ", "").replace(".", "") == "floz" else _TO_ML[unit.replace(" ", "")]
                out.append({"kind": "per_100ml", "label": "per 100 ml", "value": round(price / (amount * factor) * 100, 2), "currency": currency, "read_from": qtys[0].group(0)})
    return out
