"""
corroboration.py — independent price signals on one page, and whether they agree.

A price read from one place can be stale, templated or belong to another variant. Pages usually state the price in more
than one independent place: JSON-LD, OpenGraph/product meta tags, microdata `itemprop="price"`. This module reads the
non-JSON-LD ones and compares them with the chosen price:

  agree     at least one independent signal matches (within 1 %)
  single    no independent signal exists (most client-rendered pages): nothing to compare, not a problem
  conflict  independent signals exist and NONE matches: the reading is suspect

The result is advisory: a conflict never invents a price, it makes the scheduler hold a *changed* price for a second
reading and makes the JSON-LD fast path fall through to the store parser.
"""
from __future__ import annotations

import re
from typing import List, Optional

from bs4 import BeautifulSoup

from app.scraper.price_sanitizer import UniversalPriceSanitizer

AGREE, SINGLE, CONFLICT = "agree", "single", "conflict"
_TOLERANCE = 0.01

_META_PRICE_KEYS = (
    "og:price:amount", "product:price:amount", "product:sale_price:amount", "twitter:data1", "itemprop:price",
)


def _num(value: Optional[str], currency: str = "USD") -> Optional[float]:
    if value is None:
        return None
    v = UniversalPriceSanitizer.parse_numeric_price(str(value).strip(), currency=currency, source_type="meta")
    return float(v) if v and v > 0 else None


def independent_price_signals(html: str, currency: str = "USD") -> List[float]:
    """Prices stated outside JSON-LD: OpenGraph/product meta tags and microdata (`itemprop="price"`)."""
    if not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    found: List[float] = []
    for meta in soup.find_all("meta"):
        key = (meta.get("property") or meta.get("name") or meta.get("itemprop") or "").lower()
        if key in ("og:price:amount", "product:price:amount", "product:sale_price:amount") or (key == "price" and meta.get("itemprop")):
            n = _num(meta.get("content"), currency)
            if n:
                found.append(n)
    for el in soup.select('[itemprop="price"]'):
        if el.name == "meta":
            continue
        n = _num(el.get("content") or el.get("data-price") or el.get_text(" ", strip=True), currency)
        if n:
            found.append(n)
    return found


_Q = r"\\?[\"']?"   # a quote, possibly escaped (JSON embedded in a JSON string: \"price\":7251.51)
_EMBEDDED_PRICE_RE = re.compile(
    _Q + r"(?:price|salePrice|sale_price|sellingPrice|selling_price|finalPrice|final_price|offerPrice|offer_price|discountedPrice|"
    r"specialPrice|special_price|currentPrice|current_price|unitPrice|unit_price|price_value|priceValue|amount)" + _Q
    + r"\s*[:=]\s*(?:\{\s*" + _Q + r"(?:value|amount|price)" + _Q + r"\s*:\s*)?" + _Q + r"(\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)
_SCRIPT_RE = re.compile(r"<script(?![^>]*ld\+json)[^>]*>(.*?)</script>", re.S | re.I)
_WINDOW = 500


def _title_tokens(title: str) -> List[str]:
    return [t for t in re.findall(r"[a-z]{4,}", (title or "").lower()) if t not in {"with", "from", "pack", "free", "size", "colour", "color", "black", "white"}][:8]


def embedded_price_agrees(price: Optional[float], html: str, title: str = "", url: str = "") -> bool:
    """
    The page's own data model (analytics data layer, app state, product JSON in a <script>) states the same price for THIS product: a price key
    within 500 characters of the product's id (from the URL) or of two distinctive words of its title, equal to `price` within 1 %. Positive
    evidence only: other products' prices in the same scripts are ignored, so this can confirm a reading but never contradict one.
    """
    if not price or price <= 0 or not html:
        return False
    path_tail = "/".join((url or "").split("?")[0].rstrip("/").split("/")[-2:])
    ids = set(re.findall(r"\d{5,}", path_tail))
    tokens = _title_tokens(title)
    for script in _SCRIPT_RE.findall(html[:2_000_000]):
        for match in _EMBEDDED_PRICE_RE.finditer(script):
            try:
                value = float(match.group(1).replace(",", ""))
            except ValueError:
                continue
            if not value or abs(value - price) > max(0.01, price * _TOLERANCE):
                continue
            window = script[max(0, match.start() - _WINDOW): match.end() + _WINDOW].lower()
            if any(i in window for i in ids) or sum(1 for t in tokens if t in window) >= 2:
                return True
            # the page's own product-detail state names itself ("pdpPriceData", "productDetail"): that price is this page's product
            near = script[max(0, match.start() - 120): match.start()].lower()
            if re.search(r"pdp|productdetail|product_detail|currentproduct|mainproduct", near):
                return True
    return False


def assess(price: Optional[float], html: str, currency: str = "USD", also_ok: Optional[List[float]] = None, title: str = "", url: str = "") -> str:
    """Compare `price` with the page's independent signals. `also_ok` are prices that legitimately differ (e.g. list price)."""
    if not price or price <= 0:
        return SINGLE
    signals = independent_price_signals(html, currency)
    if not signals:
        return AGREE if (title or url) and embedded_price_agrees(price, html, title, url) else SINGLE
    targets = list(signals)
    if any(abs(price - s) <= max(0.01, s * _TOLERANCE) for s in targets):
        return AGREE
    # A signal equal to the *list* price (og:price shows the undiscounted price on some themes) is explained, not a conflict.
    for s in signals:
        for ok in (also_ok or []):
            if ok and abs(ok - s) <= max(0.01, s * _TOLERANCE):
                return SINGLE
    return CONFLICT
