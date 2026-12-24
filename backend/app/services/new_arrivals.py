"""
New arrivals feed: products that were just published on stores' own catalogs and that the user is not tracking yet.

Everything shown is read from the store itself:
  * the newest products come from the store's public Shopify product list (`/products.json`), with the store's own `published_at`;
  * the price, currency, list price and stock of each shown item come from `PlatformApis.try_resolve` (the store's own `/products/<handle>.js`
    plus the session's `cart.js` currency), the same verified path a tracked listing uses. If that cannot give a price the item is not shown.
Nothing is modelled, randomised or replayed: an item appears once, with the date the store published it.

The pool is refreshed in small round-robin batches (a few stores per call) and cached, so a page view costs at most a handful of requests.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.browser_identity import CHROME_TARGET
from app.scraper.platform_apis import PlatformApis

logger = logging.getLogger("pricehound.new_arrivals")

# Stores whose public product list was confirmed open (2026-10-15 probe). Display name = registry name where known, else the host.
SHOPIFY_STORES: Tuple[str, ...] = (
    "afew-store.com", "beachcamera.com", "colourpop.com", "cotopaxi.com", "ecoflow.com", "epomaker.com", "fellowproducts.com",
    "focuscamera.com", "fye.com", "gear.blizzard.com", "glossier.com", "gymshark.com", "hyperx.com", "jackery.com", "jbhifi.com.au",
    "keychron.com", "kef.com", "mwave.com.au", "nzxt.com", "noblechairs.com", "orbitkey.com", "fentybeauty.com", "morphe.com",
    "brooklinen.com", "casper.com", "audeze.com", "gloriousgaming.com", "hyperice.com", "jlab.com", "indigo.ca",
    "boat-lifestyle.com", "boultaudio.com", "gonoise.com", "mivi.in", "crossbeats.com", "beminimalist.co", "foxtale.in",
    "mamaearth.in", "dotandkey.com", "hometown.in", "jockey.in", "libertyshoesonline.com", "khadims.com", "campusshoes.com",
    "daburshop.com", "biotique.com", "hammeronline.in", "kurlon.com", "duroflexworld.com", "beardo.in", "bombayshavingcompany.com",
)

MAX_AGE_DAYS = 21          # "new" means published within the last three weeks
BATCH_STORES = 8           # stores refreshed per call
STORE_TTL_SECONDS = 900    # a store's list is re-read at most every 15 minutes
LIST_TIMEOUT = 12.0
CONCURRENCY = 4

_pool: Dict[str, Dict[str, Any]] = {}      # host -> {"at": monotonic, "items": [raw products]}
_resolved: Dict[str, Dict[str, Any]] = {}  # product url -> verified item (or {} when the store would not state a price)
_cursor = 0
_lock = asyncio.Lock()


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_store_list(host: str, payload: Dict[str, Any], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Newest products from a `/products.json` payload: only items with a title, handle and a publish date inside MAX_AGE_DAYS, newest first."""
    now = now or datetime.now(timezone.utc)
    out: List[Dict[str, Any]] = []
    for p in (payload or {}).get("products") or []:
        handle, title = p.get("handle"), (p.get("title") or "").strip()
        published = _parse_dt(p.get("published_at"))
        if not handle or not title or published is None:
            continue
        age_days = (now - published).total_seconds() / 86400
        if age_days < 0 or age_days > MAX_AGE_DAYS:
            continue
        images = p.get("images") or []
        raw_img = images[0].get("src") if images and isinstance(images[0], dict) else None
        product_url = f"https://{host}/products/{handle}"
        from app.services.image_resolver import normalize_product_image_url, is_valid_product_image_url
        clean_img = normalize_product_image_url(raw_img, product_url)
        if clean_img and not is_valid_product_image_url(clean_img):
            clean_img = None
        out.append({
            "title": title,
            "url": product_url,
            "image_url": clean_img,
            "published_at": published.isoformat(),
            "store_domain": host.removeprefix("www."),
        })
    out.sort(key=lambda r: r["published_at"], reverse=True)
    return out


async def _read_store(session, host: str) -> List[Dict[str, Any]]:
    try:
        resp = await session.get(f"https://{host}/products.json?limit=60", timeout=LIST_TIMEOUT, allow_redirects=True,
                                 headers={"Accept": "application/json"})
        if resp.status_code != 200 or not resp.text.lstrip().startswith("{"):
            return []
        return parse_store_list(host, resp.json())
    except Exception as exc:
        logger.debug("new arrivals: %s unreadable (%s)", host, type(exc).__name__)
        return []


async def _refresh_batch() -> None:
    """Re-read the next few stores whose cached list is stale."""
    global _cursor
    now = time.monotonic()
    chosen: List[str] = []
    for _ in range(len(SHOPIFY_STORES)):
        host = SHOPIFY_STORES[_cursor % len(SHOPIFY_STORES)]
        _cursor += 1
        entry = _pool.get(host)
        if entry is None or now - entry["at"] > STORE_TTL_SECONDS:
            chosen.append(host)
        if len(chosen) >= BATCH_STORES:
            break
    if not chosen:
        return
    sem = asyncio.Semaphore(CONCURRENCY)
    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        async def one(host: str) -> None:
            async with sem:
                _pool[host] = {"at": time.monotonic(), "items": await _read_store(session, host)}
        await asyncio.gather(*(one(h) for h in chosen))


async def _verify(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Price/currency/stock from the store's own product endpoint. None when it will not state a price."""
    url = raw["url"]
    if url in _resolved:
        return _resolved[url] or None
    data = await PlatformApis.try_resolve(url)
    if not data or not data.price or data.price <= 0 or not data.currency:
        _resolved[url] = {}
        return None
    item = {
        **raw,
        "price": data.price,
        "original_price": data.original_price if data.original_price and data.original_price > data.price else None,
        "currency": data.currency,
        "in_stock": data.in_stock if data.in_stock_known else None,
        "title": data.title or raw["title"],
        "image_url": data.image_url or raw["image_url"],
    }
    _resolved[url] = item
    return item


def _norm(url: str) -> str:
    p = urlparse(url)
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/').lower()}"


def pick_diverse(candidates: List[Dict[str, Any]], count: int, per_store: int = 2) -> List[Dict[str, Any]]:
    """Newest first, but at most `per_store` items from one store so a single busy store does not fill the feed."""
    taken: Dict[str, int] = {}
    out: List[Dict[str, Any]] = []
    for item in candidates:
        host = item["store_domain"]
        if taken.get(host, 0) >= per_store:
            continue
        taken[host] = taken.get(host, 0) + 1
        out.append(item)
        if len(out) >= count:
            break
    return out


async def new_arrivals(tracked_urls: Set[str], seen: Set[str], limit: int = 6) -> List[Dict[str, Any]]:
    """Up to `limit` verified new products, newest first, skipping tracked listings and anything in `seen` (urls the caller already has)."""
    async with _lock:
        await _refresh_batch()
    skip = {_norm(u) for u in tracked_urls} | {_norm(u) for u in seen}
    candidates = sorted(
        (item for entry in _pool.values() for item in entry["items"] if _norm(item["url"]) not in skip),
        key=lambda r: r["published_at"], reverse=True,
    )
    sem = asyncio.Semaphore(CONCURRENCY)

    async def verify(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        async with sem:
            return await _verify(raw)

    verified = [v for v in await asyncio.gather(*(verify(r) for r in pick_diverse(candidates, limit * 2))) if v]
    return pick_diverse(verified, limit)
