"""
Reads the products out of a store's own search-results PAGE (any platform), without a per-store recipe.

Three sources, best first; the same product from two of them is one result:
  1. schema.org JSON-LD (ItemList / Product with an Offer): the store's own statement of name, address, price, currency, picture, availability.
  2. JSON the page ships for its scripts (`__NEXT_DATA__`, `application/json` blocks): objects that carry a name, an address and a price.
  3. Result CARDS in the markup: a link to a product plus the price and picture that sit INSIDE THE SAME CARD. A card is the biggest ancestor of the link that
     holds only ONE distinct product link; an ancestor with two or more is a list, and reading a title or price out of a list gives every product the first
     one's data (the bug that made Amazon search return the same phone dozens of times).

Nothing is guessed: a price comes from the card or the structured data or the item has none; an address must be on the store's own site and look like a product.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from typing import Any, Dict, Iterable, List, Optional

from bs4 import BeautifulSoup

from app.scraper.base_parser import parse_numeric_price
from app.scraper.rating_text import card_rating, parse_count
from app.services.currency import infer_currency_from_domain_or_text

_PRICE_RE = re.compile(
    r"((?:US\$|CA\$|AU\$|NZ\$|HK\$|S\$|R\$|[$€£¥₹₩₫₺₽]|USD|EUR|GBP|INR|CAD|AUD|NZD|JPY|CHF|SEK|NOK|DKK|PLN|CZK|HUF|BRL|MXN|AED|SAR|SGD|ZAR|RON|Rs\.?)\s?\d[\d.,\xa0\u202f]{0,12}\d"
    r"|\d[ \d.,\xa0\u202f]{0,12}\d\s?(?:€|zł|kr|₹|Kč|Ft|lei|TL|₽|EUR|USD|GBP|PLN|CZK|SEK|NOK|DKK|RON))",
    re.I,
)
_GLUED_CENTS_RE = re.compile(r"\d{1,3}[   ]\d{2}\s?(?:€|zł|kr|₹|Kč|Ft|lei|TL|₽|EUR|USD|GBP|PLN|CZK|SEK|NOK|DKK|RON)?$", re.I)
_OLD_PRICE_HINT = re.compile(r"\b(old|was|compare|regular|strike|before|list|rrp|msrp|original|crossed|savings?|save)\b", re.I)
_PRODUCT_PATH = re.compile(r"/(?:products?|p|dp|gp/product|item|items|ip|pd|prod|product-detail|goods|sku)/[^/?#]+", re.I)
_NOT_PRODUCT_PATH = re.compile(
    r"^/(?:cart|basket|checkout|account|login|signin|register|wishlist|compare|search|blog|pages?|help|support|stores?|store-locator|contact|about|"
    r"category|categories|collections?|brands?|deals?|sale|offers?|new|gift-?cards?|sitemap|faq|returns|shipping|privacy|terms|customer-service|my-account|orders?)(?:/|$)",
    re.I,
)
_STOP_LINK_TEXT = re.compile(r"^(?:quick ?view|add to (?:cart|bag|basket)|buy now|wishlist|compare|read more|view (?:all|more)|see (?:all|more)|shop now|details|more)$", re.I)


def _canon(url: str) -> str:
    p = urllib.parse.urlparse(url)
    return f"{(p.netloc or '').lower().removeprefix('www.')}{p.path.rstrip('/')}"


def _same_site(host: str, domain: str) -> bool:
    strip = lambda h: (h or "").lower().removeprefix("www.")  # noqa: E731
    return strip(host) == strip(domain) or strip(host).endswith("." + strip(domain))


def looks_like_product_address(url: str, domain: str) -> bool:
    """On the store's own site and shaped like a product page rather than a menu, list, account or policy page."""
    try:
        p = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if p.scheme not in ("http", "https") or not _same_site(p.netloc, domain):
        return False
    path = p.path or "/"
    segs = [s for s in path.split("/") if s]
    if not segs or _NOT_PRODUCT_PATH.match(path) and not _PRODUCT_PATH.search(path):
        return False
    if _PRODUCT_PATH.search(path):
        return True
    last = segs[-1]
    if re.search(r"\.(?:html?|aspx?|php)$", last, re.I) and len(segs) >= 1 and (last.count("-") >= 2 or re.search(r"\d{4,}", last)):
        return True
    if len(segs) >= 2 and (last.count("-") >= 3 or re.search(r"\d{5,}", last)):
        return True
    return bool(len(segs) == 1 and last.count("-") >= 3)


def _price_from_text(text: str, domain: str) -> Optional[tuple]:
    m = _PRICE_RE.search(text or "")
    if not m:
        return None
    if _GLUED_CENTS_RE.search(m.group(0)):
        return None      # "16 98": dollars and cents drawn apart; a parser would read 1698. Unknown beats a guess
    price = parse_numeric_price(m.group(0))
    if not price or price <= 0:
        return None
    return price, infer_currency_from_domain_or_text(domain, m.group(0)) or "USD"


def _first_image(node, base: str) -> Optional[str]:
    img = node.select_one("img")
    if img is None:
        return None
    for attr in ("src", "data-src", "data-original", "data-lazy-src", "data-srcset", "srcset"):
        v = (img.get(attr) or "").strip()
        if not v or v.startswith("data:"):
            continue
        v = v.split(",")[0].split(" ")[0] if attr.endswith("srcset") else v
        if v:
            return urllib.parse.urljoin(base, v)
    return None


# ── 1. JSON-LD ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _offer_of(node: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    offers = node.get("offers")
    if isinstance(offers, list):
        offers = next((o for o in offers if isinstance(o, dict)), None)
    return offers if isinstance(offers, dict) else None


def _walk(obj: Any, depth: int = 0) -> Iterable[Dict[str, Any]]:
    if depth > 8:
        return
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            if isinstance(v, (dict, list)):
                yield from _walk(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:400]:
            yield from _walk(v, depth + 1)


def _jsonld_items(soup: BeautifulSoup, page_url: str, domain: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for tag in soup.find_all("script", type=re.compile(r"ld\+json", re.I)):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except ValueError:
            continue
        for node in _walk(data):
            kinds = node.get("@type")
            kinds = kinds if isinstance(kinds, list) else [kinds]
            if "Product" not in kinds:
                continue
            name = str(node.get("name") or "").strip()
            url = node.get("url") or (node.get("@id") if str(node.get("@id", "")).startswith("http") else "")
            offer = _offer_of(node) or {}
            price = parse_numeric_price(str(offer.get("price"))) if offer.get("price") and len(str(offer.get("price"))) <= 30 else None     # a range's lowPrice is a "from" price, not the price
            if not name or not url:
                continue
            url = urllib.parse.urljoin(page_url, str(url)).split("#")[0]
            if not looks_like_product_address(url, domain):
                continue
            image = node.get("image")
            image = image[0] if isinstance(image, list) and image else image
            image = image.get("url") if isinstance(image, dict) else image
            agg = node.get("aggregateRating") if isinstance(node.get("aggregateRating"), dict) else {}
            rating = None
            try:
                rv = float(str(agg.get("ratingValue")).replace(",", ".")) if agg.get("ratingValue") is not None else None
                rating = rv if rv and 0 < rv <= 5 else None
            except ValueError:
                rating = None
            rcount = parse_count(str(agg.get("reviewCount") or agg.get("ratingCount") or "")) if rating else None
            avail = str(offer.get("availability") or "")
            stock = False if re.search(r"OutOfStock|SoldOut|Discontinued", avail, re.I) else (True if re.search(r"InStock|LimitedAvailability|OnlineOnly", avail, re.I) else None)
            out.append({
                "title": name, "price": price if price and price > 0 else None,
                "currency": (str(offer.get("priceCurrency") or "").upper() or (infer_currency_from_domain_or_text(domain, "") or "USD")) if price else None,
                "url": url, "image_url": urllib.parse.urljoin(page_url, str(image)) if image else None, "in_stock": stock,
                "rating": rating, "review_count": rcount,
            })
    return out


# ── 2. JSON shipped for the page's scripts ───────────────────────────────────────────────────────────────────────────────────────────────────
_NAME_KEYS = ("name", "title", "productName", "product_name", "displayName")
_URL_KEYS = ("url", "link", "href", "permalink", "canonicalUrl", "productUrl", "product_url", "pdpUrl")
_PRICE_KEYS = ("price", "salePrice", "sale_price", "currentPrice", "current_price", "finalPrice", "sellingPrice", "priceValue")
_IMAGE_KEYS = ("image", "imageUrl", "image_url", "img", "thumbnail", "thumbnailUrl", "primaryImage", "mainImage", "src")


def _number(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    if isinstance(v, str):
        if len(v) > 40:
            return None
        p = parse_numeric_price(v)
        return p if p and p > 0 else None
    if isinstance(v, dict):
        for k in ("value", "amount", "current", "now", "sale", "regular", "min", "price"):
            if k in v:
                n = _number(v[k])
                if n:
                    return n
    return None


def _first_str(d: Dict[str, Any], keys: Iterable[str]) -> Optional[str]:
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
        if isinstance(v, dict):
            for kk in ("url", "src", "href"):
                if isinstance(v.get(kk), str) and v[kk].strip():
                    return v[kk].strip()
        if isinstance(v, list) and v:
            first = v[0]
            if isinstance(first, str) and first.strip():
                return first.strip()
            if isinstance(first, dict):
                for kk in ("url", "src", "href"):
                    if isinstance(first.get(kk), str) and first[kk].strip():
                        return first[kk].strip()
    return None


def _embedded_items(soup: BeautifulSoup, page_url: str, domain: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    blocks = soup.find_all("script", type=re.compile(r"^application/json$", re.I)) + soup.find_all("script", id="__NEXT_DATA__")
    for tag in blocks[:12]:
        raw = tag.string or tag.get_text() or ""
        if len(raw) < 200 or len(raw) > 4_000_000:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for node in _walk(data):
            name = _first_str(node, _NAME_KEYS)
            link = _first_str(node, _URL_KEYS)
            if not name or not link or len(name) < 5:
                continue
            price = None
            for k in _PRICE_KEYS:
                if k in node:
                    price = _number(node[k])
                    if price:
                        break
            if price is None and isinstance(node.get("prices"), (dict, list)):
                price = _number(node["prices"] if isinstance(node["prices"], dict) else (node["prices"][0] if node["prices"] else None))
            if price is None:
                continue
            url = urllib.parse.urljoin(page_url, link).split("#")[0]
            if not looks_like_product_address(url, domain):
                continue
            cur = node.get("currency") or node.get("priceCurrency") or node.get("currencyCode")
            image = _first_str(node, _IMAGE_KEYS)
            out.append({
                "title": name, "price": price, "currency": (str(cur).upper() if isinstance(cur, str) and re.match(r"^[A-Za-z]{3}$", cur) else (infer_currency_from_domain_or_text(domain, "") or "USD")),
                "url": url, "image_url": urllib.parse.urljoin(page_url, image) if image else None, "in_stock": None,
            })
    return out


# ── 3. cards in the markup ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _too_big(node) -> bool:
    """A real result card is small; an ancestor with hundreds of elements is the page or a whole list."""
    return len(node.find_all(True, limit=200)) >= 200


def _card_items(soup: BeautifulSoup, page_url: str, domain: str) -> List[Dict[str, Any]]:
    deadline = time.monotonic() + 3.0         # a safety net: one odd page must never hold the server
    anchors = []
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urllib.parse.urljoin(page_url, href).split("#")[0]
        if looks_like_product_address(url, domain):
            anchors.append((a, url))
    distinct_by_node: Dict[int, set] = {}

    def links_in(node) -> set:
        key = id(node)
        if key not in distinct_by_node:
            found = set()
            for a2 in node.select("a[href]"):
                u2 = urllib.parse.urljoin(page_url, (a2.get("href") or "").strip()).split("#")[0]
                if looks_like_product_address(u2, domain):
                    found.add(_canon(u2))
            distinct_by_node[key] = found
        return distinct_by_node[key]

    out: List[Dict[str, Any]] = []
    for a, url in anchors[:500]:
        if time.monotonic() > deadline:
            break
        mine = _canon(url)
        card = a
        for _ in range(7):
            parent = card.parent
            if parent is None or parent.name in ("body", "html", "[document]") or _too_big(parent):
                break
            if len(links_in(parent) - {mine}) >= 1:
                break                           # the parent holds another product too: it is a list, not this product's card
            card = parent
        text = card.get_text(" ", strip=True)
        price_el = None
        for el in card.select('[class*="price" i], [itemprop="price"], [data-price]'):
            if el.select_one('[class*="price" i], [itemprop="price"], [data-price]') is not None:
                continue                         # a wrapper that holds both the old and the new price: read the innermost ones
            cls = " ".join(el.get("class") or [])
            if _OLD_PRICE_HINT.search(cls) or el.find_parent(["del", "s", "strike"]) is not None or el.name in ("del", "s", "strike"):
                continue
            price_el = el
            break
        found = _price_from_text(price_el.get_text(" ", strip=True) if price_el is not None else "", domain)
        if found is None:
            # no price element: the card's own text counts only when it holds exactly one amount (two would be "was" and "now", and which is which is a guess)
            amounts = [m.group(0) for m in _PRICE_RE.finditer(text[:1500])]
            if len(amounts) == 1:
                found = _price_from_text(amounts[0], domain)
        title = a.get_text(" ", strip=True)
        if len(title) < 6 or _STOP_LINK_TEXT.match(title):
            img = a.find("img") or card.find("img")
            title = (a.get("title") or (img.get("alt") if img is not None else "") or "").strip()
            if len(title) < 6:
                head = card.find(["h1", "h2", "h3", "h4", "h5"])
                title = head.get_text(" ", strip=True) if head is not None else title
        if len(title) < 6 or _STOP_LINK_TEXT.match(title):
            continue
        low = text.lower()
        stock = False if re.search(r"out of stock|sold out|unavailable|agotado|épuisé|ausverkauft|esaurito", low) else None
        rating, rcount = card_rating(card)
        out.append({
            "title": title[:240], "price": found[0] if found else None, "currency": found[1] if found else None, "url": url,
            "image_url": _first_image(card, page_url), "in_stock": stock, "rating": rating, "review_count": rcount,
        })
    return out


def parse_search_page(html: str, page_url: str, domain: str, query: str, max_items: int = 24) -> List[Dict[str, Any]]:
    """Products on a search-results page that name what was asked for (at least two thirds of the words), best data first, at most `max_items`."""
    if not html or len(html) < 500:
        return []
    soup = BeautifulSoup(html, "lxml")
    tokens = re.findall(r"\w+", (query or "").casefold())
    need = max(1, len(tokens) if len(tokens) <= 2 else -(-len(tokens) * 2 // 3))
    merged: Dict[str, Dict[str, Any]] = {}
    for source in (_jsonld_items, _embedded_items, _card_items):
        try:
            found = source(soup, page_url, domain)
        except Exception:
            continue
        for it in found:
            title = str(it.get("title") or "")
            low = title.casefold()
            if sum(1 for t in tokens if (t in low if len(t) >= 4 else re.search(rf"(?<!\w){re.escape(t)}(?!\w)", low))) < need:
                continue
            key = _canon(it["url"])
            have = merged.get(key)
            if have is None:
                it["store_pos"] = len(merged) + 1        # the store's own result order, kept for ranking
                merged[key] = it
            else:
                for field in ("price", "currency", "image_url", "in_stock", "rating", "review_count"):
                    if have.get(field) is None and it.get(field) is not None:
                        have[field] = it[field]
        if len(merged) >= max_items * 2:
            break
    items = list(merged.values())
    items.sort(key=lambda i: (i.get("price") is None, i.get("image_url") is None))      # a result with a price and a picture first
    return items[:max_items]
