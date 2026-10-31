"""Fills the image proxy's cache with the pictures the catalog and the product pages ask for first, so they appear at once instead of after a cold download.

Runs once shortly after the server starts, then every few hours: the first picture of every tracked product at the card size and at the page size. It is the same
download the browser would trigger anyway (one request per picture, paced), never anything the person did not already have on screen.
"""
import asyncio
import hashlib
import logging
import os
from typing import List

from sqlalchemy import select

logger = logging.getLogger("pricehound.image_warmup")

CARD_WIDTH = 640
PAGE_WIDTH = 1400
GAP_SECONDS = 0.4
_PIXEL_CHECKED: set = set()      # (product id, first pictures, main picture) already judged by the pixel rule


async def warm_once() -> int:
    from app.api import image_proxy as ip
    from app.core.database import AsyncSessionLocal
    from app.models.product import Product
    from app.services.image_resolver import clean_gallery, is_valid_product_image_url, is_safe_url_host_async, upgrade_cdn_image_url

    async with AsyncSessionLocal() as db:
        products = (await db.execute(select(Product))).scalars().all()
        # the front picture first, judged by the pixels (a back-of-box / specs card has no colour and dense text): once per product and gallery, committed here
        from app.services.image_front_pick import ensure_front_first
        moved = 0
        for p in products:
            try:
                key = (p.id, tuple((p.images_list or [])[:4]), p.image_url)
                if key in _PIXEL_CHECKED:
                    continue
                if await ensure_front_first(p):
                    moved += 1
                _PIXEL_CHECKED.add((p.id, tuple((p.images_list or [])[:4]), p.image_url))
            except Exception:
                logger.debug("front-picture check skipped for product %s", getattr(p, "id", "?"), exc_info=True)
        if moved:
            await db.commit()
            logger.info("Front picture moved first for %d product(s)", moved)
        jobs: List[tuple] = []
        for p in products:
            try:
                pics = clean_gallery(list(p.images_list or [])) or ([p.image_url] if p.image_url else [])
            except Exception:
                pics = [p.image_url] if p.image_url else []
            if pics:
                jobs.append((pics[0], CARD_WIDTH))
                jobs.append((pics[0], PAGE_WIDTH))
    done = 0
    for url, width in jobs:
        try:
            clean = upgrade_cdn_image_url(url.strip())
            if not is_valid_product_image_url(clean) or not await is_safe_url_host_async(clean):
                continue
            key = f"{clean}__trans_False__v_gen6_v10__w_{width}"      # the same key the browser's request makes (v=gen6_v10)
            path = os.path.join(ip._CACHE_DIR, f"{hashlib.sha256(key.encode('utf-8')).hexdigest()}.cache")
            if key in ip._PROCESSED_IMAGE_CACHE or await asyncio.to_thread(ip._read_disk_cache, path):
                continue
            raw, ctype = await ip._fetch_image(clean)
            data, out = await asyncio.to_thread(ip._shrink_to, raw, ctype, width)
            ip._remember(key, data, out)
            await asyncio.to_thread(ip._write_disk_cache, path, data, out)
            done += 1
            await asyncio.sleep(GAP_SECONDS)
        except Exception:
            logger.debug("could not warm %s", url, exc_info=True)
    if done:
        logger.info("Warmed %d product picture(s) in the image cache", done)
    return done


FEED_WIDTH = 360          # what the New arrivals card asks for (FeedImage: w=360, no background removal)
_FEED_SEEN: set = set()


async def warm_feed_urls(urls: List[str]) -> int:
    """Fills the proxy cache for the pictures of the New arrivals just served, so the next view (and the cards still loading) get them from the cache.
    One paced download per picture, each picture once per server run; only what the page already asked for."""
    from app.api import image_proxy as ip
    from app.services.image_resolver import is_valid_product_image_url, is_safe_url_host_async, upgrade_cdn_image_url
    done = 0
    for url in urls:
        if not url or url in _FEED_SEEN:
            continue
        if len(_FEED_SEEN) > 5000:
            _FEED_SEEN.clear()      # bounded: a picture is simply tried again later
        _FEED_SEEN.add(url)
        try:
            clean = upgrade_cdn_image_url(url.strip())
            if not is_valid_product_image_url(clean) or not await is_safe_url_host_async(clean):
                continue
            key = f"{clean}__trans_False__v_gen6_v10__w_{FEED_WIDTH}"
            path = os.path.join(ip._CACHE_DIR, f"{hashlib.sha256(key.encode('utf-8')).hexdigest()}.cache")
            if key in ip._PROCESSED_IMAGE_CACHE or await asyncio.to_thread(ip._read_disk_cache, path):
                continue
            raw, ctype = await ip._fetch_image(clean)
            data, out = await asyncio.to_thread(ip._shrink_to, raw, ctype, FEED_WIDTH)
            ip._remember(key, data, out)
            await asyncio.to_thread(ip._write_disk_cache, path, data, out)
            done += 1
            await asyncio.sleep(GAP_SECONDS)
        except Exception:
            _FEED_SEEN.discard(url)      # a transient failure is retried on a later view
            logger.debug("could not warm feed picture %s", url, exc_info=True)
    return done
