"""
Product data from the page's own embedded state or its own API responses, tied to the product by the id in the URL.

JavaScript storefronts ship their data as JSON (Next.js __NEXT_DATA__, Nuxt / Redux state, application/json blocks) or fetch it from their own API
after load (the browser layer keeps those same-site JSON responses as <script type="application/x-pricehound-network">). Related products,
recommendations and recently-viewed items carry prices in the same blobs, so a price is accepted ONLY from an object that

  * carries the URL's own product id (a 5+ digit number or an alphanumeric code from the last path segments), and
  * has a name-like field and a single price-like field in that same object (or one level of nesting under it).

Anything ambiguous (two different prices for the id, no name, no currency evidence) returns None.
"""
import json
import re
from typing import Any, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

_SCRIPT_RE = re.compile(r"<script([^>]*)>(.*?)</script>", re.S | re.I)
_NAME_KEYS = ("name", "productName", "product_name", "title", "displayName", "display_name")
_PRICE_KEYS = ("finalPrice", "final_price", "salePrice", "sale_price", "sellingPrice", "selling_price", "offerPrice", "offer_price",
               "currentPrice", "current_price", "specialPrice", "special_price", "discountedPrice", "price",
               "basePrice", "base_price", "unitPrice", "unit_price", "regularPrice", "regular_price")
_CURRENCY_KEYS = ("currency", "currencyCode", "currency_code", "priceCurrency")
_MAX_NODES = 60_000


def url_ids(url: str) -> List[str]:
    """Identifiers in the URL's last two path segments (and an id= / pid= / sku= query value)."""
    parsed = urlparse(url or "")
    tail = "/".join([s for s in (parsed.path or "").split("/") if s][-2:])
    ids = set(re.findall(r"\d{5,}", tail))
    ids |= {m.lower() for m in re.findall(r"\b[A-Za-z]{1,4}\d{4,}[A-Za-z0-9]*\b", tail)}
    ids |= {m.lower() for m in re.findall(r"\b[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+\b", tail) if any(c.isdigit() for c in m)}
    for key, value in re.findall(r"(?:^|&)(id|pid|sku|productid|product_id|itemid)=([A-Za-z0-9-]{4,})", (parsed.query or "").lower()):
        ids.add(value.lower())
    return [i for i in ids if len(i) >= 5]


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if isinstance(value, str):
        cleaned = re.sub(r"[^\d.,]", "", value)
        if not cleaned:
            return None
        if cleaned.count(",") and cleaned.count("."):
            cleaned = cleaned.replace(",", "") if cleaned.rfind(".") > cleaned.rfind(",") else cleaned.replace(".", "").replace(",", ".")
        elif cleaned.count(",") == 1 and len(cleaned.split(",")[1]) == 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
        try:
            n = float(cleaned)
        except ValueError:
            return None
        return n if n > 0 else None
    if isinstance(value, dict):
        for key in ("value", "amount", "price"):
            if key in value:
                return _number(value[key])
    return None


def _json_blobs(html: str) -> Iterable[Any]:
    decoder = json.JSONDecoder()
    for attrs, body in _SCRIPT_RE.findall(html[:12_000_000]):
        a = attrs.lower()
        if "ld+json" in a:
            continue   # JSON-LD has its own extractor
        text = body.strip()
        if not text:
            continue
        text_clean = re.sub(r':\s*undefined\b', ': null', text)
        if "json" in a or "__next_data__" in a or "x-pricehound-network" in a:
            try:
                yield json.loads(text_clean)
                continue
            except Exception:
                pass
        # Script assignment: window.__STATE__ = {...}; / window.__NUXT__ = {...}
        for m in re.finditer(r"=\s*(\{)", text_clean):
            start_brace = m.start(1)
            try:
                obj, _ = decoder.raw_decode(text_clean[start_brace:])
                yield obj
                break
            except Exception:
                continue


def _walk(node: Any, out: list, depth: int = 0) -> None:
    if len(out) > _MAX_NODES or depth > 40:
        return
    if isinstance(node, dict):
        out.append(node)
        for value in node.values():
            if isinstance(value, str) and (value.startswith("{") or value.startswith("[")) and any(k in value for k in ("price", "Price", "amount", "offer")):
                try:
                    sub = json.loads(value)
                    _walk(sub, out, depth + 1)
                except Exception:
                    pass
            _walk(value, out, depth + 1)
    elif isinstance(node, list):
        for value in node[:500]:
            _walk(value, out, depth + 1)


def _carries_id(node: dict, ids: List[str]) -> bool:
    for key, value in node.items():
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            text = str(value).lower()
            if any(i == text or (len(i) >= 6 and i in text and len(text) <= 120) for i in ids):
                return True
    return False


def _price_of(node: dict) -> Optional[float]:
    for key in _PRICE_KEYS:
        if key in node:
            n = _number(node[key])
            if n:
                return n
    for key in ("prices", "price", "priceInfo", "pricing", "priceRange", "price_range"):
        sub = node.get(key)
        if isinstance(sub, dict):
            for k2 in _PRICE_KEYS + ("value", "amount"):
                if k2 in sub:
                    n = _number(sub[k2])
                    if n:
                        return n
    return None


def _currency_of(node: dict) -> Optional[str]:
    for container in (node, node.get("prices") if isinstance(node.get("prices"), dict) else {}, node.get("price") if isinstance(node.get("price"), dict) else {}):
        for key in _CURRENCY_KEYS:
            value = container.get(key) if isinstance(container, dict) else None
            if isinstance(value, dict):
                value = value.get("code") or value.get("isoCode")
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z]{3}", value.strip()):
                return value.strip().upper()
    return None


def product_by_url_id(html: str, url: str) -> Optional[Tuple[str, float, Optional[str]]]:
    """(name, price, currency or None) for the object that carries the URL's own id, or None when absent or ambiguous."""
    ids = url_ids(url)
    if not ids or not html:
        return None
    found = {}
    for blob in _json_blobs(html):
        nodes: list = []
        _walk(blob, nodes)
        for node in nodes:
            if not _carries_id(node, ids):
                continue
            name = next((str(node[k]).strip() for k in _NAME_KEYS if isinstance(node.get(k), str) and len(str(node[k]).strip()) >= 3), None)
            price = _price_of(node)
            if name and price:
                found.setdefault(round(price, 2), (name, price, _currency_of(node)))
    if len(found) != 1:
        return None   # nothing, or the id carries several different prices (variants, member price): no single answer
    return next(iter(found.values()))
