"""
Reads an Amazon search page one RESULT CARD at a time.

The older reader found every `/dp/<ASIN>` link and climbed six parents to "its card". On a page where those parents are shared (carousels, widgets) the climb lands on a
container holding many products, so the first title, price and picture of that container were given to every ASIN in it: the same product appeared dozens of times under
different addresses, and most had no picture. A real result card is `div[data-component-type="s-search-result"][data-asin]`; everything is read from inside that one card.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from bs4 import BeautifulSoup

from app.scraper.rating_text import card_rating
from app.scraper.base_parser import parse_numeric_price
from app.services.image_resolver import upgrade_cdn_image_url

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")
_SRCSET_URL = re.compile(r"(https?://\S+?)(?:\s+[\d.]+[wx])?(?:,|$)")


def card_image_url(card) -> Optional[str]:
    """The card's product picture. Amazon lazy-loads: `src` can be a placeholder (a data: address or a blank gif), the real address then sits in
    `data-src`, in `srcset`, or in the first key of the JSON `data-a-dynamic-image`."""
    img = card.select_one("img.s-image") or card.select_one("img[src*='media-amazon'], img[data-src*='media-amazon']") or card.select_one("img")
    if img is None:
        return None
    candidates: List[str] = [img.get("src") or "", img.get("data-src") or ""]
    srcset = img.get("srcset") or img.get("data-srcset") or ""
    if srcset:
        found = _SRCSET_URL.findall(srcset.strip())
        if found:
            candidates.append(found[-1])        # the largest size listed last
    dyn = img.get("data-a-dynamic-image") or ""
    m = re.search(r'"(https?://[^"]+)"', dyn)
    if m:
        candidates.append(m.group(1))
    for c in candidates:
        c = (c or "").strip()
        if c.startswith("//"):
            c = "https:" + c
        if c.startswith("http") and "sprite" not in c and "transparent-pixel" not in c and "grey-pixel" not in c:
            return upgrade_cdn_image_url(c)
    return None


def parse_amazon_search_cards(html_or_soup: Any, domain: str, currency_for: Callable[[str, str], str]) -> List[Dict[str, Any]]:
    """The priced result cards of an Amazon search page, each read only from inside its own card. Empty list when the page has no such cards."""
    soup = html_or_soup if isinstance(html_or_soup, BeautifulSoup) else BeautifulSoup(html_or_soup, "lxml")
    items: List[Dict[str, Any]] = []
    seen: set = set()
    for card in soup.select('div[data-component-type="s-search-result"][data-asin]'):
        asin = (card.get("data-asin") or "").strip().upper()
        if not ASIN_RE.match(asin) or asin in seen:
            continue
        h2 = card.select_one("h2")
        title = ""
        if h2 is not None:
            title = (h2.get("aria-label") or "").strip() or h2.get_text(" ", strip=True)
        if not title:
            img = card.select_one("img.s-image")
            title = (img.get("alt") or "").strip() if img is not None else ""
        price_el = card.select_one("span.a-price:not(.a-text-price) span.a-offscreen") or card.select_one("span.a-price span.a-offscreen")
        if not title or len(title) < 5 or price_el is None:
            continue
        p_text = price_el.get_text(strip=True)
        price = parse_numeric_price(p_text)
        if not price or price <= 0:
            continue
        orig_el = card.select_one("span.a-price.a-text-price span.a-offscreen")
        orig = parse_numeric_price(orig_el.get_text(strip=True)) if orig_el is not None else None
        if orig is not None and orig < price:
            orig = price
        text = card.get_text(" ", strip=True).lower()
        in_stock = not ("currently unavailable" in text or "temporarily out of stock" in text or "out of stock" in text)
        rating_el = card.select_one("span.a-icon-alt")
        rating = None
        if rating_el is not None:
            m = re.search(r"([\d.]+)\s+out of", rating_el.get_text(strip=True))
            if m:
                try:
                    rating = float(m.group(1))
                except ValueError:
                    rating = None
        _, review_count = card_rating(card)
        seen.add(asin)
        store_display = "Amazon US" if domain == "amazon.com" else ("Amazon India" if domain == "amazon.in" else f"Amazon ({domain})")
        items.append({
            "title": title, "price": price, "original_price": orig, "currency": currency_for(domain, p_text),
            "url": f"https://www.{domain}/dp/{asin}", "image_url": card_image_url(card), "store_name": store_display, "domain": domain,
            "sku": asin, "rating": rating, "review_count": review_count, "in_stock": in_stock,
        })
    return items
