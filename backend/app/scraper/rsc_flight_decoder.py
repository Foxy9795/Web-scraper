"""
Next.js App Router ("React Server Components") flight data: the `self.__next_f.push([1, "..."])` chunks a modern storefront streams into its page.

The chunks are JSON string literals that together form lines `<id>:<json>`; product data sits somewhere inside those trees, next to the carousels and
recommendations of the same page. So the decoder (1) rebuilds the stream properly (JSON-unescaped, chunks joined), (2) parses each line as JSON, (3) collects
every dict that looks like a priced product, and (4) only accepts one whose title matches the page's OWN title (og:title / h1 / <title>). Without a page title
it accepts a candidate only when the stream holds exactly one distinct product, never "the first one". Stock is taken only from an explicit availability field.

Whole-number prices are taken as major units; keys such as `centAmount` (minor units) are never read.
"""
import json
import math
import re
import unicodedata
from typing import Any, Dict, Iterator, List, Optional

from moneyed import CURRENCIES

from app.scraper.base_parser import ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.stock_signals import structured_stock

_PUSH_RE = re.compile(r'self\.__next_f\.push\(\s*\[\s*1\s*,\s*("(?:[^"\\]|\\.)*")\s*\]\s*\)', re.S)
_LINE_RE = re.compile(r"^[0-9a-f]+:(.*)$", re.I)
_TITLE_KEYS = ("title", "productTitle", "name", "productName", "displayName")
_PRICE_KEYS = ("price", "currentPrice", "salePrice", "offerPrice", "priceValue", "finalPrice")
_LIST_PRICE_KEYS = ("originalPrice", "listPrice", "compareAtPrice", "regularPrice", "wasPrice", "msrp")
_ID_KEYS = ("sku", "id", "productId", "itemId", "gtin", "mpn")
_IMAGE_KEYS = ("image", "imageUrl", "primaryImage", "thumbnail")
# Permit a single formatted amount, with optional currency affixes and grouped digits.
# Flight references, ranges, and prose must never reach the general price parser.
_CURRENCY_MARK = r"(?:[A-Z]{1,3}\$|[A-Z]{3}|[$₹€£¥₩₫₽])"
_AMOUNT_RE = re.compile(
    rf"(?P<prefix>{_CURRENCY_MARK})?\s*(?P<number>[0-9]+(?:[., \u00a0\u202f][0-9]+)*)"
    rf"\s*(?P<suffix>{_CURRENCY_MARK})?", re.I,
)
_MARK_CODES = {"€": "EUR", "₹": "INR", "₫": "VND", "₽": "RUB", "US$": "USD",
               "CA$": "CAD", "C$": "CAD", "A$": "AUD", "AU$": "AUD", "NZ$": "NZD",
               "S$": "SGD", "HK$": "HKD", "R$": "BRL", "NT$": "TWD"}
_SYMBOL_CODES = {"$": {"USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN", "ARS", "CLP", "COP", "TWD",
                        "BBD", "BMD", "BSD", "BZD", "BND", "FJD", "GYD", "JMD", "KYD", "LRD", "NAD", "SBD", "SRD", "TTD", "XCD", "UYU"},
                 "¥": {"JPY", "CNY"}, "£": {"GBP", "GIP", "FKP", "SHP", "EGP"}, "₩": {"KRW", "KPW"}}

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


def _number(raw: Any, currency: str = "USD") -> Optional[float]:
    if isinstance(raw, dict):
        currency = raw.get("currency") or raw.get("currencyCode") or currency
        raw = raw.get("value", raw.get("amount"))
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return round(float(raw), 2) if 0 < raw <= 1e308 else None
    if not isinstance(raw, str) or len(raw) > 80 or not _AMOUNT_RE.fullmatch(raw.strip()):
        return None
    parsed = UniversalPriceSanitizer.parse_numeric_price(raw, currency=currency if isinstance(currency, str) else "USD")
    return round(parsed, 2) if parsed is not None and math.isfinite(parsed) and parsed > 0 else None


def _first(node: Dict[str, Any], keys) -> Any:
    for key in keys:
        if key in node and node[key] not in (None, "", [], {}):
            return node[key]
    return None


def _currency_fields(node):
    return [node[key] for key in ("priceCurrency", "currencyCode", "currency") if node.get(key)]


def _read_money(raw, declarations, fallback):
    codes = list(declarations)
    if isinstance(raw, dict):
        codes.extend(_currency_fields(raw))
        raw = raw.get("value", raw.get("amount"))
    ambiguous = []
    if isinstance(raw, str):
        match = _AMOUNT_RE.fullmatch(raw.strip()) if len(raw) <= 80 else None
        if not match:
            return None, None
        for mark in (match["prefix"], match["suffix"]):
            if mark in _SYMBOL_CODES:
                ambiguous.append(mark)
            elif mark:
                codes.append(_MARK_CODES.get(mark.upper(), mark.upper()))
        raw = match["number"]
    codes = {str(code).upper() for code in codes}
    if len(codes) > 1 or codes.difference(CURRENCIES):
        return None, None
    currency = next(iter(codes), None)
    for symbol in ambiguous:
        choices = _SYMBOL_CODES[symbol]
        if currency and currency not in choices:
            return None, None
        if not currency:
            if fallback in choices:
                currency = fallback
            elif symbol == "£":
                currency = "GBP"
            else:
                return None, None
    return _number(raw, currency or fallback), currency


def _stock_of(node: Dict[str, Any]) -> Optional[bool]:
    for key in _STOCK_BOOL_KEYS:
        if isinstance(node.get(key), bool):
            return node[key]
    if isinstance(node.get("outOfStock"), bool):
        return not node["outOfStock"]
    return structured_stock(node.get("availability"))


def product_candidates(html: str, default_currency: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every priced product-like dict in the flight stream, each with a `score` (how many product fields it carries)."""
    text = flight_text(html)
    if not text:
        return []
    found: List[Dict[str, Any]] = []
    for tree in _trees(text):
        for node in _walk(tree):
            title = _first(node, _TITLE_KEYS)
            if not isinstance(title, str) or len(title.strip()) < 4:
                continue
            raw_price = _first(node, _PRICE_KEYS)
            pricing = node.get("pricing")
            price_fields = pricing if raw_price is None and isinstance(pricing, dict) else node
            if _first(price_fields, _PRICE_KEYS) is None:
                offers = node.get("offers")
                if isinstance(offers, list) and len(offers) == 1:
                    offers = offers[0]
                if not isinstance(offers, dict) or offers.get("@type", "Offer") != "Offer":
                    continue
                if "itemOffered" in offers:
                    continue  # this offer declares its own product identity
                price_fields = offers
            declarations = _currency_fields(node)
            if price_fields is not node:
                declarations.extend(_currency_fields(price_fields))
            price, currency = _read_money(_first(price_fields, _PRICE_KEYS), declarations, default_currency or "USD")
            list_fields = node
            if _first(node, _LIST_PRICE_KEYS) is None and isinstance(pricing, dict):
                list_fields = pricing
            raw_list_price = _first(list_fields, _LIST_PRICE_KEYS)
            offer_currency = currency or default_currency or "USD"
            original_price, _ = _read_money(raw_list_price, [offer_currency, *_currency_fields(list_fields)], offer_currency)
            if not price:
                continue
            image = _first(node, _IMAGE_KEYS)
            if isinstance(image, dict):
                image = image.get("url") or image.get("src")
            elif image is None and isinstance(node.get("images"), list) and node["images"]:
                first_img = node["images"][0]
                image = (first_img.get("url") or first_img.get("src")) if isinstance(first_img, dict) else first_img
            stock = _stock_of(price_fields)
            if stock is None and price_fields is not node:
                stock = _stock_of(node)
            inventory = node.get("inventory")
            if stock is None and isinstance(inventory, dict):
                stock = _stock_of(inventory)
            candidate = {
                "title": title.strip(),
                "price": price,
                "original_price": original_price,
                "currency": currency,
                "in_stock": stock,
                "sku": next((str(node[k]) for k in _ID_KEYS if isinstance(node.get(k), (str, int)) and node.get(k) not in ("", None)), None),
                "image": image if isinstance(image, str) else None,
            }
            candidate["score"] = sum(1 for k in ("original_price", "currency", "in_stock", "sku", "image") if candidate[k] not in (None, ""))
            found.append(candidate)
    return found


def _tokens(text: str) -> set:
    folded = unicodedata.normalize("NFKC", text or "").casefold()
    return {t for t in re.findall(r"[^\W_]+", folded) if t not in _STOP and (len(t) > 1 or t.isdigit() or not t.isascii())}


def _title_match(candidate_title: str, page_title: str) -> float:
    a, b = _tokens(candidate_title), _tokens(page_title)
    if not a or not b:
        return 0.0
    if {t for t in a if any(c.isdigit() for c in t)} - b:
        return 0.0                                          # a model number ("2", "A7", "13") that the page title lacks: a different product
    return len(a & b) / len(a)


def decode_product(html: str, page_title: str = "", url: str = "", domain: str = "", default_currency: Optional[str] = None) -> Optional[ScrapedData]:
    """The page's own product from the flight stream, or None."""
    candidates = product_candidates(html, default_currency)
    if not candidates:
        return None
    if page_title:
        scored = [(c, _title_match(c["title"], page_title)) for c in candidates]
        scored = [(c, m) for c, m in scored if m >= 0.6]
        if not scored:
            return None
        top_match = max(match for _, match in scored)
        candidates = [candidate for candidate, match in scored if match == top_match]
    else:
        if len({c["title"].lower() for c in candidates}) != 1:
            return None                                     # several different products and nothing to tell which is this page's: do not guess
    # Duplicate renderings can add fields, but conflicting offers need a variant selection.
    if url and any(len({c[k] for c in candidates if c[k] is not None}) > 1 for k in ("sku", "price", "currency", "in_stock")):
        url_lower = url.lower()
        sku_matched = [c for c in candidates if c.get("sku") and str(c["sku"]).lower() in url_lower]
        if sku_matched:
            candidates = sku_matched
    for key in ("sku", "price", "currency", "in_stock"):
        if len({c[key] for c in candidates if c[key] is not None}) > 1:
            return None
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
