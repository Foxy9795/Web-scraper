"""
The list price (MRP / "was" price) a page states in its markup but that the main extraction path did not carry.

Sources, all machine-readable and about this product's own offer:
  * <meta property="product:original_price:amount"> / og:price:standard_amount
  * schema.org priceSpecification entries typed StrikethroughPrice / ListPrice / MSRP / SRP
A list price is only returned when it is above the selling price (and not absurdly above it); the caller never swaps the two.
"""
import json
import re
from typing import Any, Optional

from bs4 import BeautifulSoup

from app.scraper.price_sanitizer import UniversalPriceSanitizer

_META_KEYS = ("product:original_price:amount", "og:price:standard_amount", "product:price:standard_amount")
_LIST_TYPES = re.compile(r"strikethrough|listprice|msrp|\bsrp\b|regularprice", re.I)


def _walk(node: Any):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def list_price_from_markup(html: str, price: Optional[float], currency: str = "USD") -> Optional[float]:
    if not html or not price or price <= 0:
        return None
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        return None
    candidates = []
    for key in _META_KEYS:
        tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            candidates.append(tag["content"])
    for script in soup.find_all("script", type="application/ld+json"):
        if not script.string:
            continue
        try:
            doc = json.loads(script.string.strip())
        except Exception:
            continue
        for obj in _walk(doc):
            spec_type = str(obj.get("priceType", ""))
            if spec_type and _LIST_TYPES.search(spec_type) and obj.get("price") is not None:
                candidates.append(obj["price"])
    for raw in candidates:
        value = UniversalPriceSanitizer.parse_numeric_price(raw, currency=currency)
        if value and value > price:
            _, orig = UniversalPriceSanitizer.validate_price_mrp_pair(price, value)
            if orig and orig > price:
                return orig
    return None
