"""
offer_details.py — everything besides the price that decides what a listing really costs and what you would get.

Extracted only when the page states it (never defaulted):

  condition               new | used | refurbished          JSON-LD itemCondition, or a title that says so
  seller_name/seller_type seller; first_party | marketplace  JSON-LD offers.seller, or the buy-box "Sold by" line
  shipping_cost           0.0 = free                         JSON-LD shippingDetails, or "Free shipping" / "Shipping: $5.99" near the buy box
  free_shipping_threshold "free on orders over $35"
  price_valid_until       ISO date                           JSON-LD priceValidUntil
  coupon_*                text / code / % / amount           "Save $5 with coupon", "Extra 10% off with code SAVE10"
  unit_price_text         "$0.25 / ounce"
  subscription_price      "Subscribe & Save $X"
  availability_detail     preorder | backorder | limited | out_of_stock | in_stock | discontinued

Coupons are promotions, not part of the listed price: `coupon_price()` shows what the price WOULD be if the coupon applies.
`landed_price()` is price + shipping when the shipping cost is known in the same currency.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from bs4 import BeautifulSoup

from app.scraper.price_sanitizer import UniversalPriceSanitizer, strip_related_containers

# (field, SQL type) for the store_products migration and for copy_offer_details
OFFER_DETAIL_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("condition", "VARCHAR(16)"),
    ("condition_grade", "VARCHAR(24)"),
    ("seller_name", "VARCHAR(120)"),
    ("seller_type", "VARCHAR(16)"),
    ("shipping_cost", "FLOAT"),
    ("shipping_note", "VARCHAR(120)"),
    ("free_shipping_threshold", "FLOAT"),
    ("price_valid_until", "VARCHAR(32)"),
    ("coupon_text", "VARCHAR(200)"),
    ("coupon_code", "VARCHAR(32)"),
    ("coupon_discount_pct", "FLOAT"),
    ("coupon_discount_amount", "FLOAT"),
    ("unit_price_text", "VARCHAR(60)"),
    ("subscription_price", "FLOAT"),
    ("availability_detail", "VARCHAR(24)"),
    ("other_offer_price", "FLOAT"),
    ("return_days", "INTEGER"),
    ("return_policy_text", "VARCHAR(200)"),
    ("delivery_min_days", "INTEGER"),
    ("delivery_max_days", "INTEGER"),
)
OFFER_DETAIL_FIELDS = tuple(name for name, _ in OFFER_DETAIL_COLUMNS)

_MAX_SHIPPING = 500.0
_LOW_VALUE_CURRENCIES = {"INR", "JPY", "KRW", "IDR", "VND", "CLP", "HUF", "PKR", "BDT", "LKR", "NGN", "KES", "COP", "CRC", "TWD", "RUB", "PHP", "THB", "ARS"}


def _max_shipping(currency: str) -> float:
    """A shipping fee above this is read as a mistake, not a fee. Scaled up for currencies whose unit is worth a cent or less (INR 3,401 is normal freight)."""
    return 100000.0 if (currency or "").upper() in _LOW_VALUE_CURRENCIES else _MAX_SHIPPING


_SYMBOL_CURRENCIES = {"₹": {"INR"}, "£": {"GBP"}, "€": {"EUR"}, "$": {"USD", "CAD", "AUD", "NZD", "SGD", "MXN", "HKD"}}
_CODE_CURRENCIES = (("USD", "USD"), ("GBP", "GBP"), ("EUR", "EUR"), ("INR", "INR"), ("RS", "INR"))


def money_matches_currency(token: str, currency: str) -> bool:
    """False when the amount's own marker (₹ £ € $ or a code) names a different currency than the page's. No marker -> cannot tell -> True."""
    cur = (currency or "USD").upper()
    t = token.strip()
    for sym, allowed in _SYMBOL_CURRENCIES.items():
        if sym in t:
            return cur in allowed
    up = t.upper()
    for code, mapped in _CODE_CURRENCIES:
        if up.startswith(code):
            return cur == mapped
    return True


def _num(value: Any, currency: str = "USD") -> Optional[float]:
    if isinstance(value, str) and not money_matches_currency(value, currency):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0:
        return 0.0
    if isinstance(value, str) and re.fullmatch(r"\s*[$£€₹]?\s*0+(?:[.,]0+)?\s*", value):
        return 0.0
    v = UniversalPriceSanitizer.parse_numeric_price(value if isinstance(value, str) else str(value), currency=currency) if value is not None else None
    return float(v) if v is not None and v >= 0 else None


# ── JSON-LD ───────────────────────────────────────────────────────────────────────────────────────
def condition_from_text(text: Optional[str]) -> Optional[str]:
    t = (text or "").lower()
    if not t:
        return None
    if re.search(r"refurbish|renewed|\brestored\b|reconditioned|certified\s+pre-?owned", t):
        return "refurbished"
    if "usedcondition" in t or "damagedcondition" in t or re.search(r"\bused\b|pre-?owned|open[\s-]?box|\bsecond[\s-]?hand\b|like\s+new\b", t):
        return "used"
    if "newcondition" in t or re.search(r"\bbrand\s+new\b|\bnew\s+condition\b", t):
        return "new"
    return None


_GRADE_RE = re.compile(r"(?:used|pre-?owned|refurbished|renewed|condition|open[\s-]?box)\s*[:\-–(]?\s*(like\s+new|as\s+new|excellent|very\s+good|good|acceptable|fair|fully\s+functional)\b", re.I)
_BUY_USED_RE = re.compile(r"\bbuy\s+used\b|\bused\s*:\s*(?:like\s+new|very\s+good|good|acceptable)\b", re.I)


_TITLE_USED_RE = re.compile(
    r"^\s*(?:used|pre-?owned|refurbished|renewed)\b|[\(\[]\s*~?\s*(?:used|pre-?owned|refurbished|renewed|open[\s-]?box)\b|\b(?:refurbished|renewed|certified\s+pre-?owned)\b|\s-\s*(?:used|pre-?owned)\b",
    re.I)


def condition_from_title(text: Optional[str]) -> Optional[str]:
    """A product TITLE's condition: only an explicit marker counts ("Refurbished ...", "(Used)", "[~Refurbished: As new]"). "Brand new", "feels like new"
    and "open box deals" in running text say nothing, and a title that says it is new is new."""
    t = (text or "").strip()
    if not t or re.search(r"\bbrand[\s-]+new\b|\bnew\s+condition\b|\bsealed\b", t, re.I):
        return None
    if not _TITLE_USED_RE.search(t):
        return None
    return "refurbished" if re.search(r"refurbish|renewed|certified", t, re.I) else "used"


def condition_grade_from_text(text: Optional[str]) -> Optional[str]:
    """How used an item is, in the store's own words ("very good", "acceptable", "excellent"...). None when the page gives no grade."""
    m = _GRADE_RE.search(text or "")
    return re.sub(r"\s+", " ", m.group(1).lower()) if m else None


def availability_detail_from(value: Any) -> Optional[str]:
    a = str(value or "").lower()
    if not a:
        return None
    if "preorder" in a or "presale" in a:
        return "preorder"
    if "comingsoon" in a:
        return "coming_soon"
    if "backorder" in a:
        return "backorder"
    if "limited" in a:
        return "limited"
    if "outofstock" in a or "soldout" in a:
        return "out_of_stock"
    if "discontinued" in a:
        return "discontinued"
    if "instock" in a or "onlineonly" in a or "instoreonly" in a:
        return "in_stock"
    return None


def seller_type_for(seller_name: Optional[str], domain: str) -> Optional[str]:
    """first_party when the seller is the store itself (name shares its brand label), marketplace otherwise; None if no seller."""
    if not seller_name or not seller_name.strip():
        return None
    label = re.sub(r"[^a-z0-9]", "", (domain or "").lower().removeprefix("www.").split(".")[0])
    name = re.sub(r"[^a-z0-9]", "", seller_name.lower())
    if label and (label in name or name in label):
        return "first_party"
    return "marketplace"


def _shipping_from_jsonld(offer: Dict[str, Any], currency: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    details = offer.get("shippingDetails")
    items = details if isinstance(details, list) else [details] if isinstance(details, dict) else []
    rates = []
    for d in items:
        if not isinstance(d, dict):
            continue
        rate = d.get("shippingRate")
        rate = rate[0] if isinstance(rate, list) and rate else rate
        if isinstance(rate, dict):
            cur = str(rate.get("currency") or currency).upper()
            val = _num(rate.get("value"), cur)
            if val is not None and val <= _max_shipping(currency) and cur == currency.upper():
                rates.append(val)
        thr = d.get("freeShippingThreshold") if isinstance(d.get("freeShippingThreshold"), dict) else None
        if thr:
            tv = _num(thr.get("value"), currency)
            if tv:
                out["free_shipping_threshold"] = tv
    if rates:
        out["shipping_cost"] = min(rates)          # the cheapest stated destination rate
        out["shipping_note"] = "stated in the product's structured data"
    return out


def _days(node: Any) -> Optional[tuple]:
    """(min, max) whole days of a schema.org QuantitativeValue whose unit is days; None for another unit or no numbers."""
    if not isinstance(node, dict):
        return None
    unit = str(node.get("unitCode") or "").upper()
    if unit not in ("DAY", "D", "DAYS"):
        return None
    lo, hi = node.get("minValue"), node.get("maxValue")
    if lo is None and hi is None:
        lo = hi = node.get("value")
    try:
        lo_i = int(float(lo)) if lo is not None else int(float(hi))
        hi_i = int(float(hi)) if hi is not None else lo_i
    except (TypeError, ValueError):
        return None
    return (lo_i, hi_i) if 0 <= lo_i <= hi_i <= 365 else None


def _policy_from_jsonld(offer: Dict[str, Any]) -> Dict[str, Any]:
    """Return window / fees and the stated handling + transit time, exactly as the product's structured data gives them. Nothing is inferred."""
    out: Dict[str, Any] = {}
    pol = offer.get("hasMerchantReturnPolicy")
    pol = pol[0] if isinstance(pol, list) and pol else pol
    if isinstance(pol, dict):
        category = str(pol.get("returnPolicyCategory") or "")
        fees = str(pol.get("returnFees") or "")
        try:
            days = int(float(pol.get("merchantReturnDays"))) if pol.get("merchantReturnDays") is not None else None
        except (TypeError, ValueError):
            days = None
        if "NotPermitted" in category:
            out["return_policy_text"] = "Returns not accepted"
        elif days and 0 < days <= 730:
            out["return_days"] = days
            out["return_policy_text"] = f"Returns accepted within {days} days" + (", free" if "FreeReturn" in fees else ", return fee applies" if ("Customer" in fees or "ReturnShippingFees" in fees) else "")
        elif "FiniteReturnWindow" in category:
            out["return_policy_text"] = "Returns accepted within a limited window"
    details = offer.get("shippingDetails")
    items = details if isinstance(details, list) else [details] if isinstance(details, dict) else []
    windows = []
    for d in items:
        dt = d.get("deliveryTime") if isinstance(d, dict) else None
        if not isinstance(dt, dict):
            continue
        handling, transit = _days(dt.get("handlingTime")), _days(dt.get("transitTime"))
        if handling or transit:
            windows.append(((handling or (0, 0))[0] + (transit or (0, 0))[0], (handling or (0, 0))[1] + (transit or (0, 0))[1]))
    if windows:
        out["delivery_min_days"] = min(w[0] for w in windows)
        out["delivery_max_days"] = max(w[1] for w in windows)
    return out


def details_from_jsonld_offer(offer: Dict[str, Any], currency: str, domain: str) -> Dict[str, Any]:
    """Fields stated by one schema.org Offer. Missing keys stay missing (unknown)."""
    out: Dict[str, Any] = {}
    cond = condition_from_text(str(offer.get("itemCondition", "")))
    if cond:
        out["condition"] = cond
    seller = offer.get("seller")
    name = seller.get("name") if isinstance(seller, dict) else seller if isinstance(seller, str) else None
    if name and isinstance(name, str):
        out["seller_name"] = name.strip()[:120]
        out["seller_type"] = seller_type_for(name, domain)
    valid = offer.get("priceValidUntil")
    if isinstance(valid, str) and re.match(r"\d{4}-\d{2}-\d{2}", valid.strip()):
        out["price_valid_until"] = valid.strip()[:32]
    avail = availability_detail_from(offer.get("availability"))
    if avail:
        out["availability_detail"] = avail
    out.update(_shipping_from_jsonld(offer, currency))
    out.update(_policy_from_jsonld(offer))
    return out


# ── visible page text ─────────────────────────────────────────────────────────────────────────────
_MONEY = r"(?:[$£€₹]|USD|GBP|EUR|INR|Rs\.?)\s?\d[\d,]*(?:\.\d{1,2})?"
_RETURN_WINDOW_RE = re.compile(
    r"(?:returnable|returns?|refund(?:able)?|replacement)\b[^.]{0,60}?(?:within|up to|in|for)\s+(?:the\s+)?(?:next\s+)?(\d{1,3})\s*(?:-|\s)?days?|(\d{1,3})[-\s]days?\s+(?:free\s+)?(?:returns?|refund|replacement|money[-\s]back)", re.I)
_FREE_SHIP_RE = re.compile(r"\bfree\s+(?:standard\s+|express\s+)?(?:shipping|delivery)\b(?!\s+(?:on|over|above|for|when|with|if|to|at|via|from|\*|&|and|returns?|orders?|members?))", re.I)
_FREE_SHIP_THRESHOLD_RE = re.compile(rf"\bfree\s+(?:shipping|delivery)\s+(?:on\s+(?:all\s+)?orders?\s+)?(?:over|above|of|from|\$?\s*)\s*({_MONEY})", re.I)
_SHIP_COST_RE = re.compile(rf"(?:\bshipping|\bdelivery)\s*(?:cost|fee|charge)?\s*[:\-]?\s*({_MONEY})|({_MONEY})\s*(?:\+\s*)?(?:shipping|delivery)\b", re.I)
_COUPON_RE = re.compile(r"(?:\bsave\b.{0,40}?(?:with|using)\s+(?:a\s+)?coupon|\bclip\b[^.]{0,20}?coupon|\bcoupon\b[^.]{0,30}?\bsave\b|extra\s+\d+%\s+off|\buse\s+code\b|\bwith\s+code\b|\bpromo\s+code\b|\bapply\s+(?:the\s+)?coupon)", re.I)
_CODE_RE = re.compile(r"\b(?i:use|with|promo|apply|enter)\s+(?i:the\s+)?(?i:promo\s+|coupon\s+)?(?i:code)\s*:?\s*[\"“']?([A-Z0-9]{4,15})\b")
_CONDITIONAL_RE = re.compile(r"\b(?:above|over|min(?:imum)?|on\s+orders?|orders?\s+(?:of|above|over)|first\s+order|new\s+customers?|members?|subscribers?|sign[\s-]?up|select(?:ed)?\s+(?:items|products)|spend|when\s+you|if\s+you)\b", re.I)
_PCT_RE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*%\s*off|\bsave\s+(\d{1,2}(?:\.\d)?)\s*%", re.I)
_AMT_RE = re.compile(rf"\b(?:save|take|get)\s+({_MONEY})", re.I)
_UNIT_PRICE_RE = re.compile(rf"\(?\s*({_MONEY}\s*/\s*(?:fl\.?\s*oz|oz|ounce|count|ct|lb|pound|g|gram|kg|ml|l|liter|each|ea|sheet|serving)(?![A-Za-z]))\s*\)?", re.I)
_SUBSCRIBE_RE = re.compile(rf"subscribe\s*(?:&|and)\s*save[^$£€₹]{{0,60}}({_MONEY})", re.I)
_SOLD_BY_RE = re.compile(r"\bsold\s+by\s*:?\s*([A-Za-z0-9][A-Za-z0-9 &.'\-]{1,58}?)(?=\s+(?:and|ships|fulfilled)\b|[.,|\n]|$)", re.I)
_BUYBOX_SELECTORS = (
    "#merchant-info", "#tabular-buybox", "#buybox", "#desktop_buybox", "#mir-layout-DELIVERY_BLOCK", "#deliveryBlockMessage", "[data-feature-name='merchantInfo']", "[data-testid='buybox']", ".buybox", ".buy-box",
    ".product-info-main", ".product-details", ".pdp-main", ".product__info-container", "#product-info", ".product-info", ".product__info",
)


def _buybox_text(soup: BeautifulSoup, limit: int = 12000) -> str:
    parts, seen = [], set()
    for sel in _BUYBOX_SELECTORS:
        for el in soup.select(sel)[:3]:
            text = el.get_text(" ", strip=True)
            if text and text not in seen:
                seen.add(text)
                parts.append(text)
    # No specific buy-box container found: say nothing. Falling back to <main>/<body> is where site-wide banners
    # ("Free shipping over £40", member offers) live, and those are not this item's shipping or coupon.
    return " ".join(parts)[:limit]


def details_from_html(html: str, currency: str = "USD", domain: str = "", title: Optional[str] = None) -> Dict[str, Any]:
    """Fields stated in the visible product area (related-product / carousel / footer blocks removed). Missing keys stay missing."""
    out: Dict[str, Any] = {}
    if not html:
        return out
    try:
        soup = strip_related_containers(BeautifulSoup(html, "lxml"))
    except Exception:
        return out
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = _buybox_text(soup)

    h1 = soup.find("h1")
    cond = condition_from_title(title) or (condition_from_title(h1.get_text(" ", strip=True)) if h1 else None)
    if not cond and _BUY_USED_RE.search(text):
        cond = "used"          # the buy box itself sells a used copy ("Buy Used : ...", "Used: Very Good")
    if cond and cond != "new":
        out["condition"] = cond
        grade = condition_grade_from_text(text) or condition_grade_from_text(title)
        if grade:
            out["condition_grade"] = grade

    m = _SOLD_BY_RE.search(text)
    if m:
        name = m.group(1).strip(" .")
        if 1 < len(name) <= 60:
            out["seller_name"] = name
            out["seller_type"] = seller_type_for(name, domain)

    threshold = _FREE_SHIP_THRESHOLD_RE.search(text)
    if threshold:
        v = _num(threshold.group(1), currency)
        if v:
            out["free_shipping_threshold"] = v
    if _FREE_SHIP_RE.search(text) and not threshold:
        out["shipping_cost"] = 0.0
        out["shipping_note"] = "page says free shipping"
    else:
        m = _SHIP_COST_RE.search(text)
        if m:
            v = _num(m.group(1) or m.group(2), currency)
            if v is not None and v <= _max_shipping(currency):
                out["shipping_cost"] = v
                out["shipping_note"] = text[max(0, m.start() - 10): m.end() + 10][:120]

    rw = _RETURN_WINDOW_RE.search(text)
    if rw:
        days = int(rw.group(1) or rw.group(2))
        if 1 <= days <= 365:
            out["return_days"] = days
            out["return_policy_text"] = f"Returns accepted within {days} days"

    if _COUPON_RE.search(text):
        c = _COUPON_RE.search(text)
        snippet = text[c.start(): c.end() + 80].strip()
        out["coupon_text"] = re.sub(r"\s+", " ", snippet)[:200]
        code = _CODE_RE.search(snippet)
        if code:
            out["coupon_code"] = code.group(1)
        pct = _PCT_RE.search(snippet)
        amt = _AMT_RE.search(snippet)
        if _CONDITIONAL_RE.search(snippet):
            pct = amt = None            # "5% off above ₹5K", "first order only": whether it applies to THIS cart is unknown
        if pct:
            out["coupon_discount_pct"] = float(pct.group(1) or pct.group(2))
        elif amt:
            v = _num(amt.group(1), currency)
            if v:
                out["coupon_discount_amount"] = v

    u = _UNIT_PRICE_RE.search(text)
    if u:
        out["unit_price_text"] = re.sub(r"\s+", " ", u.group(1)).strip()[:60]
    s = _SUBSCRIBE_RE.search(text)
    if s:
        v = _num(s.group(1), currency)
        if v:
            out["subscription_price"] = v
    return out


def merge_details(*sources: Dict[str, Any]) -> Dict[str, Any]:
    """First source that states a field wins (pass structured data first, page text second)."""
    merged: Dict[str, Any] = {}
    for src in sources:
        for k, v in (src or {}).items():
            if v is not None and k in OFFER_DETAIL_FIELDS and k not in merged:
                merged[k] = v
    return merged


def apply_to_scraped(data: Any, details: Dict[str, Any]) -> None:
    for k, v in details.items():
        if k in OFFER_DETAIL_FIELDS and getattr(data, k, None) is None:
            setattr(data, k, v)


def copy_to_listing(listing: Any, data: Any) -> None:
    """Persists what the latest scrape stated. A field the page no longer states is cleared (a coupon or shipping promo that ended must not linger)."""
    for k in OFFER_DETAIL_FIELDS:
        setattr(listing, k, getattr(data, k, None))


# ── derived prices ────────────────────────────────────────────────────────────────────────────────
def landed_price(price: Optional[float], shipping_cost: Optional[float]) -> Optional[float]:
    if price is None or shipping_cost is None:
        return None
    return round(float(price) + float(shipping_cost), 2)


def coupon_price(price: Optional[float], pct: Optional[float], amount: Optional[float]) -> Optional[float]:
    """The price IF the coupon applies. None when there is no coupon value to apply."""
    if not price or price <= 0:
        return None
    if pct and 0 < pct < 100:
        return round(price * (1 - pct / 100.0), 2)
    if amount and 0 < amount < price:
        return round(price - amount, 2)
    return None


def is_expired(price_valid_until: Optional[str], now: Optional[datetime] = None) -> bool:
    if not price_valid_until:
        return False
    try:
        day = datetime.fromisoformat(price_valid_until[:10])
    except ValueError:
        return False
    return day.date() < (now or datetime.utcnow()).date()
