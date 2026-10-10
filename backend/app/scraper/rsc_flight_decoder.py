"""
Next.js App Router ("React Server Components") flight data: the `self.__next_f.push([1, "..."])` chunks a modern storefront streams into its page.

The chunks are JSON string literals that together form lines `<id>:<json>`; product data sits somewhere inside those trees, next to the carousels and
recommendations of the same page. So the decoder (1) rebuilds the stream properly (JSON-unescaped, chunks joined), (2) parses each line as JSON, (3) collects
every dict that looks like a priced product, and (4) only accepts one whose title matches the page's OWN title (og:title / h1 / <title>). Without a page title
it accepts a candidate only when the stream holds exactly one distinct product, never "the first one". Stock is taken only from an explicit availability field.

Whole-number prices are taken as major units; keys such as `centAmount` (minor units) are never read.
"""
import json
import re
from typing import Any, Dict, Iterator, List, Optional

from app.scraper.base_parser import ScrapedData

_PUSH_RE = re.compile(r'self\.__next_f\.push\(\s*\[\s*1\s*,\s*("(?:[^"\\]|\\.)*")\s*\]\s*\)', re.S)
_LINE_RE = re.compile(r"^[0-9a-f]+:(.*)$", re.I)
_TITLE_KEYS = ("title", "productTitle", "name", "productName", "displayName")
_PRICE_KEYS = ("price", "currentPrice", "salePrice", "offerPrice", "priceValue", "finalPrice")
_LIST_PRICE_KEYS = ("originalPrice", "listPrice", "compareAtPrice", "regularPrice", "wasPrice", "msrp")
_ID_KEYS = ("sku", "id", "productId", "itemId", "gtin", "mpn")
_IMAGE_KEYS = ("image", "imageUrl", "primaryImage", "thumbnail")
_STOCK_BOOL_KEYS = ("inStock", "isInStock", "available", "isAvailable")
_STOP = {"the", "a", "an", "and", "of", "for", "with", "in", "by", "to", "on"}


def flight_text(html: str) -> str:
    """The reassembled flight stream (empty when the page has none)."""
    if not html or "__next_f" not in html:
        return ""
    parts = []
    for match in _PUSH_RE.finditer(html):
        try:
            parts.append(json.loads(match.group(1)))
        except ValueError:
            continue
    return "".join(parts)


def _trees(text: str) -> Iterator[Any]:
    for line in text.split("\n"):
        match = _LINE_RE.match(line)
        if not match:
            continue
        payload = match.group(1).strip()
        if not payload or payload[0] not in "[{":
            continue
        try:
            yield json.loads(payload)
        except ValueError:
            continue


def _walk(node: Any) -> Iterator[Dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _number(raw: Any) -> Optional[float]:
    if isinstance(raw, dict):                                   # {"value": 29.9, "currency": "USD"}
        raw = raw.get("value", raw.get("amount"))
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        return round(float(raw), 2) if raw > 0 else None
    if isinstance(raw, str):
        if ":" in raw or re.search(r"[A-Za-z]{4,}", raw):
            return None   # a flight REFERENCE ("$7:props:children:1:0:...:price", "$undefined") or prose, not an amount: digits stripped out of it read as 710
        cleaned = re.sub(r"[^0-9.]", "", raw.replace(",", ""))
        try:
            value = float(cleaned)
        except ValueError:
            return None
        return round(value, 2) if value > 0 else None
    return None


def _first(node: Dict[str, Any], keys) -> Any:
    for key in keys:
        if key in node and node[key] not in (None, "", [], {}):
            return node[key]
    return None


def _currency_of(node: Dict[str, Any]) -> Optional[str]:
    for key in ("priceCurrency", "currencyCode", "currency"):
        value = node.get(key)
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z]{3}", value):
            return value.upper()
    price = _first(node, _PRICE_KEYS)
    if isinstance(price, dict):
        value = price.get("currency") or price.get("currencyCode")
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z]{3}", value):
            return value.upper()
    return None


def _stock_of(node: Dict[str, Any]) -> Optional[bool]:
    for key in _STOCK_BOOL_KEYS:
        if isinstance(node.get(key), bool):
            return node[key]
    availability = str(node.get("availability") or "").lower()
    if availability:
        if any(w in availability for w in ("outofstock", "out_of_stock", "soldout", "unavailable")):
            return False
        if "instock" in availability or "in_stock" in availability:
            return True
    return None


def product_candidates(html: str) -> List[Dict[str, Any]]:
    """Every priced product-like dict in the flight stream, each with a `score` (how many product fields it carries)."""
    text = flight_text(html)
    if not text:
        return []
    found: List[Dict[str, Any]] = []
    for tree in _trees(text):
        for node in _walk(tree):
            title = _first(node, _TITLE_KEYS)
            price = _number(_first(node, _PRICE_KEYS))
            if not (isinstance(title, str) and len(title.strip()) >= 4 and price):
                continue
            image = _first(node, _IMAGE_KEYS)
            if isinstance(image, dict):
                image = image.get("url") or image.get("src")
            candidate = {
                "title": title.strip(),
                "price": price,
                "original_price": _number(_first(node, _LIST_PRICE_KEYS)),
                "currency": _currency_of(node),
                "in_stock": _stock_of(node),
                "sku": next((str(node[k]) for k in _ID_KEYS if isinstance(node.get(k), (str, int)) and node.get(k) not in ("", None)), None),
                "image": image if isinstance(image, str) else None,
            }
            candidate["score"] = sum(1 for k in ("original_price", "currency", "in_stock", "sku", "image") if candidate[k] not in (None, ""))
            found.append(candidate)
    return found


def _tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in _STOP and (len(t) > 1 or t.isdigit())}


def _title_match(candidate_title: str, page_title: str) -> float:
    a, b = _tokens(candidate_title), _tokens(page_title)
    if not a or not b:
        return 0.0
    if {t for t in a if any(c.isdigit() for c in t)} - b:
        return 0.0                                          # a model number ("2", "A7", "13") that the page title lacks: a different product
    return len(a & b) / len(a)


def decode_product(html: str, page_title: str = "", url: str = "", domain: str = "", default_currency: Optional[str] = None) -> Optional[ScrapedData]:
    """The page's own product from the flight stream, or None."""
    candidates = product_candidates(html)
    if not candidates:
        return None
    if page_title:
        scored = [(c, _title_match(c["title"], page_title)) for c in candidates]
        scored = [(c, m) for c, m in scored if m >= 0.6]
        if not scored:
            return None
        best = max(scored, key=lambda cm: (cm[1], cm[0]["score"]))[0]
    else:
        if len({c["title"].lower() for c in candidates}) != 1:
            return None                                     # several different products and nothing to tell which is this page's: do not guess
        best = max(candidates, key=lambda c: c["score"])
    currency = best["currency"] or default_currency or "USD"
    data = ScrapedData(
        title=best["title"], price=best["price"], original_price=best["original_price"], currency=currency, image_url=best["image"],
        sku=best["sku"], url=url, store_domain=domain, resolution_layer="L3_EMBEDDED_RSC",
    )
    if best["in_stock"] is not None:
        data.in_stock = best["in_stock"]
        data.in_stock_known = True
    return data
