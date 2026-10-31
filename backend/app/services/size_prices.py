"""Per-size prices that a product page states in its own data (a sneaker costs $94 at US 4.5 and $150 at US 9.5 on the same page).

Read from what the page already carries, never guessed or computed:
  * Flight Club style `__NEXT_DATA__` -> productTemplate.newSizes (lowest new price per size, in cents) and productTemplate.offers (schema.org offers with a `size`),
  * schema.org `Product.offers` lists whose offers name a size (`size`, or a name like "US 9.5").
The result maps the normalised size (`variant_pin.norm_size`) to {"price", "currency", "available", "label"}. An empty dict means the page states no per-size prices.
"""
import json
import re
from typing import Any, Dict, Optional

from app.services.variant_pin import norm_size

_NEXT_RE = re.compile(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_LD_RE = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)


def _num(v: Any) -> Optional[float]:
    try:
        f = float(str(v).replace(",", ""))
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _put(out: Dict[str, dict], size: Any, price: Optional[float], currency: Optional[str], available: bool) -> None:
    key = norm_size(str(size)) if size not in (None, "") else None
    if not key or price is None:
        return
    prev = out.get(key)
    if prev and prev["available"] and (not available or prev["price"] <= price):
        return          # keep the cheapest available entry for a size
    out[key] = {"price": price, "currency": currency, "available": available, "label": str(size)[:16]}


def _from_offers(offers: Any, out: Dict[str, dict]) -> None:
    if isinstance(offers, dict):
        offers = offers.get("offers") if isinstance(offers.get("offers"), list) else [offers]
    if not isinstance(offers, list):
        return
    for o in offers:
        if not isinstance(o, dict):
            continue
        size = o.get("size")
        if size is None and isinstance(o.get("itemOffered"), dict):
            size = o["itemOffered"].get("size")
        if size is None:
            m = re.search(r"(?:size|us|uk|eu)\s*([0-9]{1,2}(?:\.5)?)", str(o.get("name") or o.get("sku") or ""), re.I)
            size = m.group(1) if m else None
        avail = "instock" in str(o.get("availability") or "").replace(" ", "").lower() or o.get("availability") is None
        _put(out, size, _num(o.get("price")), o.get("priceCurrency"), avail)


def read_size_prices(html: str) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    if not html or ("sizes" not in html.lower() and '"size"' not in html and "size" not in html.lower()):
        return out
    try:
        m = _NEXT_RE.search(html)
        if m:
            pt = ((json.loads(m.group(1)).get("props") or {}).get("pageProps") or {}).get("productTemplate") or {}
            _from_offers(pt.get("offers"), out)
            for row in pt.get("newSizes") or []:
                price = ((row.get("lowestPriceOption") or {}).get("price") or {}).get("value")
                avail = bool((row.get("lowestPriceOption") or {}).get("isAvailable"))
                cents = _num(price)
                _put(out, (row.get("size") or {}).get("display"), cents / 100 if cents else None, "USD", avail)
    except Exception:
        pass
    try:
        for block in _LD_RE.findall(html):
            data = json.loads(block)
            for node in data if isinstance(data, list) else [data]:
                if isinstance(node, dict) and "Product" in str(node.get("@type")):
                    _from_offers(node.get("offers"), out)
    except Exception:
        pass
    return out if len(out) >= 2 else {}      # a single "size" is not a size table
