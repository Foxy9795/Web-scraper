"""New arrivals from stores that have no open Shopify / WooCommerce catalog.

About 660 of the 850 registered stores answer neither `/products.json` nor the WooCommerce store API. For those the sweep reads the store's OWN
"new arrivals" page, the same public page a shopper opens from the menu, and keeps what the shared page parser (`search_page_parser`) finds on it:
JSON-LD products, shipped JSON, and result cards. Gentle by design: at most 3 stores per sweep tick, at most 3 paths per store, one store a day (a week
when nothing was found or a wall answered), at least `HOST_GAP_SECONDS` between two requests to one host, robots.txt respected, every address through the
SSRF guard, and a challenge page is skipped and remembered, never worked around.

A listing page does not state a publish date, so `published_at` stays None (the page says "new to our sweep"); a price or stock is saved only when the
page shows it, and an unknown stays unknown.
"""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from app.scraper.browser_identity import CHROME_TARGET
from app.scraper.cascade_helpers import is_challenge_page
from app.scraper.search_page_parser import _canon, _card_items, _embedded_items, _jsonld_items
from app.services.arrivals_categories import classify

logger = logging.getLogger("pricehound.service.arrivals_pages")

NEW_PATHS = (
    "/new-arrivals",
    "/new-in",
    "/new",
    "/whats-new",
    "/collections/new-arrivals",
    "/collections/new",
    "/products?sort=newest",
    "/c/new",
)
MAX_PATHS_PER_STORE = 3                 # listing pages tried per store (the home page read to find the store's own menu link is one more request)
HOME_LINKS = 2                          # menu links followed from the home page before the guessed paths
_NEW_WORDS = re.compile(r"\b(new[\s-]*arrivals?|new[\s-]*in|what'?s[\s-]*new|just[\s-]*in|new|latest|nouveaut\w*|neuheiten|novit\w*|novedades|nuevo)\b", re.I)
_NOT_NEW = re.compile(r"/(account|cart|login|blog|news|gift|help|contact|pages?/|policies)", re.I)
MIN_PRODUCTS = 4                         # a page that gives fewer is not a product listing worth keeping
MAX_ITEMS_PER_PAGE = 24
STORES_PER_TICK = 4
PAGE_RECHECK_SECONDS = 24 * 3600          # a store whose page worked is read again after a day
EMPTY_RECHECK_SECONDS = 7 * 24 * 3600     # nothing found, or a wall: look again after a week
READER_VERSION = 2                        # 2 = home-page menu links first; a store that found nothing under an older reader is read again at once


def home_links(html: str, base_url: str, host: str) -> List[str]:
    """The store's own menu links named like 'New' / 'New arrivals' (same site only, no account / blog / help pages), best first, at most HOME_LINKS."""
    if not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    domain = host.removeprefix("www.")
    found: List[str] = []
    for a in soup.select("a[href]"):
        text = a.get_text(" ", strip=True)
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")) or len(text) > 40 or not _NEW_WORDS.search(text):
            continue
        url = urljoin(base_url, href).split("#")[0]
        u = urlparse(url)
        if u.scheme not in ("http", "https") or (u.hostname or "").removeprefix("www.") != domain or u.path in ("", "/") or _NOT_NEW.search(u.path):
            continue
        if url not in found:
            found.append(url)
    found.sort(key=lambda u: (0 if re.search(r"new[-_]?arrival|new[-_]?in|whats?[-_]?new|just[-_]?in", u, re.I) else 1))
    return found[:HOME_LINKS]


def parse_listing_page(html: str, page_url: str, host: str) -> List[Dict[str, Any]]:
    """Products on one listing page as saved New-arrivals items (only those with a price and a picture-less item is still kept)."""
    if not html or len(html) < 500:
        return []
    soup = BeautifulSoup(html, "lxml")
    domain = host.removeprefix("www.")
    merged: Dict[str, Dict[str, Any]] = {}
    for source in (_jsonld_items, _embedded_items, _card_items):
        try:
            found = source(soup, page_url, domain)
        except Exception:
            continue
        for it in found:
            url = str(it.get("url") or "")
            if not url or not it.get("title") or it.get("price") is None or it.get("currency") is None:
                continue                      # no price shown, no item: an unknown price is never filled in
            if (urlparse(url).hostname or "").removeprefix("www.") != domain and not (urlparse(url).hostname or "").endswith("." + domain):
                continue                      # another site's product is not this store's arrival
            key = _canon(url)
            have = merged.get(key)
            if have is None:
                merged[key] = it
            else:
                for field in ("price", "currency", "image_url", "in_stock", "rating", "review_count"):
                    if have.get(field) is None and it.get(field) is not None:
                        have[field] = it[field]
        if len(merged) >= MAX_ITEMS_PER_PAGE * 2:
            break
    out: List[Dict[str, Any]] = []
    for it in list(merged.values())[:MAX_ITEMS_PER_PAGE]:
        title = str(it["title"]).strip()
        out.append({
            "title": title, "url": it["url"], "store_domain": domain, "image_url": it.get("image_url"), "published_at": None,
            "price": float(it["price"]), "compare_at": None, "currency": str(it["currency"]).upper(),
            "in_stock": it.get("in_stock"), "scarcity": 0.0, "sold_out_share": 0.0, "tagged_scarce": False,
            "category": classify(title, "", []), "product_type": "", "vendor": "", "tags": [],
            "rating": it.get("rating"), "review_count": it.get("review_count"), "source": "new_arrivals_page",
        })
    return out


async def read_page_store(host: str, session: Optional[AsyncSession] = None) -> Dict[str, Any]:
    """One store without a catalog: {"kind": "page"|"walled"|"none", "items": [...], "path": ...}.

    Reads at most MAX_PATHS_PER_STORE of NEW_PATHS (robots.txt permitting) and stops at the first page that gives MIN_PRODUCTS products."""
    from app.services import arrivals_sweep as sweep      # late import: the sweep calls this module

    if session is None:
        async with AsyncSession(impersonate=CHROME_TARGET) as own:
            return await read_page_store(host, own)
    robots = await sweep._robots_text(session, host)
    candidates: List[str] = []
    home = await sweep._get(session, f"https://{host}/")
    if home and not await asyncio.to_thread(is_challenge_page, home, 200):
        candidates += await asyncio.to_thread(home_links, home, f"https://{host}/", host)      # the store's own words for it first
    candidates += [f"https://{host}{p}" for p in NEW_PATHS]
    tried = 0
    seen = set()
    for url in candidates:
        if tried >= MAX_PATHS_PER_STORE:
            break
        key = url.split("?")[0].rstrip("/")
        if key in seen or not sweep.robots_allows(robots, urlparse(url).path):
            continue
        seen.add(key)
        tried += 1
        html = await sweep._get(session, url)
        if not html:
            continue
        if await asyncio.to_thread(is_challenge_page, html, 200):
            return {"kind": "walled", "items": []}
        items = await asyncio.to_thread(parse_listing_page, html, url, host)
        if len(items) >= MIN_PRODUCTS:
            return {"kind": "page", "items": items, "path": urlparse(url).path or "/"}
    return {"kind": "none", "items": []}


def due(info: Dict[str, Any], now_ts: float) -> bool:
    """Is this store (as the sweep last saw it) one to read for a listing page now?"""
    kind = info.get("kind")
    if kind not in ("none", "page", "walled"):
        return False                      # a Shopify / WooCommerce store has its catalog: nothing to do here
    checked = info.get("pages_checked", 0)
    if info.get("pages_kind") == "none" and info.get("pages_v") != READER_VERSION:
        return True
    if info.get("pages_kind") in (None, "page"):
        wait = PAGE_RECHECK_SECONDS if info.get("pages_kind") == "page" else 0
    else:
        wait = EMPTY_RECHECK_SECONDS
    return now_ts - checked >= wait


async def read_due_pages(state: Dict[str, Any], hosts: List[str], now_ts: float) -> int:
    """Reads up to STORES_PER_TICK due stores one after the other and saves what they show. Returns how many stores were read."""
    from app.services import arrivals_sweep as sweep

    chosen: List[str] = []
    for host in hosts:
        info = state["stores"].get(host, {})
        if info.get("kind") is None:
            continue                      # not seen by the catalog sweep yet: its kind decides whether a listing page is needed
        if due(info, now_ts):
            chosen.append(host)
        if len(chosen) >= STORES_PER_TICK:
            break
    if not chosen:
        return 0
    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        for host in chosen:
            try:
                res = await read_page_store(host, session)
            except Exception as exc:      # one odd store must not stop the others
                logger.debug("arrivals page read failed for %s: %s", host, type(exc).__name__)
                res = {"kind": "none", "items": []}
            new = sweep.merge_items(state, host, res["items"]) if res["items"] else 0
            info = state["stores"].setdefault(host, {})
            info.update({"kind": "none" if res["kind"] != "page" else "page", "pages_kind": res["kind"], "pages_checked": now_ts, "pages_v": READER_VERSION, "saved": len(res["items"]), "new": new})
            if res["kind"] == "walled":
                info["kind"] = "none"
    return len(chosen)
