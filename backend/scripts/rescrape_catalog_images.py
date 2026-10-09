import asyncio
import logging
import json
import re
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from urllib.parse import urlparse
import httpx
from curl_cffi.requests import AsyncSession
from sqlalchemy import select
from app.core.database import async_session_factory
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.scraper.cascade import scraper_cascade
from app.services.image_resolver import is_valid_product_image_url, upgrade_cdn_image_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pricehound.rescrape_images")


async def verify_image_accessible(url: str) -> bool:
    """Verifies that an image URL actually resolves to a valid image byte stream."""
    if not url or not is_valid_product_image_url(url):
        return False
    clean_url = upgrade_cdn_image_url(url)
    origin = urlparse(clean_url)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Referer": f"{origin.scheme}://{origin.netloc}/",
        "Accept": "image/webp,image/avif,image/apng,image/*,*/*;q=0.8",
        "Range": "bytes=0-1000"
    }

    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True, verify=False) as client:
            r = await client.get(clean_url, headers=headers)
            if r.status_code in (200, 206):
                ctype = r.headers.get("content-type", "").lower()
                clen = int(r.headers.get("content-length", len(r.content)))
                if "gif" in ctype and clen < 1500:
                    return False
                return True
            if r.status_code in (403, 502, 503):
                # Fallback to curl_cffi for TLS / Cloudflare / Akamai protected CDNs
                async with AsyncSession(impersonate="chrome120") as cs:
                    cr = await cs.get(clean_url, headers=headers, timeout=6.0, verify=False)
                    if cr.status_code in (200, 206):
                        ctype = cr.headers.get("content-type", "").lower()
                        clen = len(cr.content)
                        if "gif" in ctype and clen < 1500:
                            return False
                        return True
    except Exception:
        pass
    return False


async def try_shopify_fast_image(sp_url: str) -> list[str]:
    """Extracts authentic images from Shopify /products/{handle}.json API."""
    try:
        parsed = urlparse(sp_url)
        m = re.search(r"/products/([a-zA-Z0-9_-]+)", parsed.path)
        if not m:
            return []
        handle = m.group(1)
        api_url = f"{parsed.scheme}://{parsed.netloc}/products/{handle}.json"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json"
        }
        async with httpx.AsyncClient(timeout=6.0, follow_redirects=True, verify=False) as client:
            r = await client.get(api_url, headers=headers)
            if r.status_code == 200:
                data = r.json().get("product", {})
                images = [im.get("src") for im in data.get("images", []) if im.get("src")]
                valid = [upgrade_cdn_image_url(im) for im in images if is_valid_product_image_url(im)]
                return valid
    except Exception:
        pass
    return []


async def rescrape_all():
    async with async_session_factory() as session:
        prods = (await session.execute(select(Product))).scalars().all()
        sps = (await session.execute(select(StoreProduct))).scalars().all()
        sp_map = {sp.product_id: sp for sp in sps}

        logger.info(f"Loaded {len(prods)} products for image verification...")
        
        # Identify broken products
        broken_prods = []
        sem = asyncio.Semaphore(25)

        async def check_prod(p):
            async with sem:
                is_ok = await verify_image_accessible(p.image_url)
                if not is_ok:
                    broken_prods.append(p)

        await asyncio.gather(*(check_prod(p) for p in prods))
        logger.info(f"Identified {len(broken_prods)} products needing authentic image scraping...")

        # Process broken products concurrently with a worker semaphore
        worker_sem = asyncio.Semaphore(8)
        repaired_count = 0

        async def repair_single(p):
            nonlocal repaired_count
            sp = sp_map.get(p.id)
            if not sp or not sp.url:
                return

            sp_url = sp.url
            new_image = None
            new_candidates = []

            async with worker_sem:
                # 1. Shopify API fast path
                if "/products/" in sp_url:
                    candidates = await try_shopify_fast_image(sp_url)
                    for cand in candidates:
                        if await verify_image_accessible(cand):
                            new_image = cand
                            new_candidates = candidates
                            break

                # 2. If existing image had _master, try stripping it
                if not new_image and p.image_url and "_master" in p.image_url:
                    stripped = p.image_url.replace("_master.", ".")
                    if await verify_image_accessible(stripped):
                        new_image = stripped
                        new_candidates = [stripped]

                # 3. Live Cascade Scraper
                if not new_image:
                    try:
                        scraped, layer = await asyncio.wait_for(scraper_cascade.scrape(sp_url), timeout=25.0)
                        if scraped and scraped.image_url:
                            up = upgrade_cdn_image_url(scraped.image_url)
                            if await verify_image_accessible(up):
                                new_image = up
                                new_candidates = scraped.image_candidates or [up]
                        if not new_image and scraped and scraped.image_candidates:
                            for cand in scraped.image_candidates:
                                up = upgrade_cdn_image_url(cand)
                                if await verify_image_accessible(up):
                                    new_image = up
                                    new_candidates = scraped.image_candidates
                                    break
                    except Exception as e:
                        logger.debug(f"Cascade scrape error for #{p.id} ({sp_url}): {e}")

                # 4. If image found, update DB
                if new_image:
                    p.image_url = new_image
                    p.images = json.dumps(new_candidates if new_candidates else [new_image])
                    sp.image_url = new_image
                    repaired_count += 1
                    logger.info(f"[REPAIRED #{p.id}] '{p.title[:35]}' -> {new_image[:70]}")
                else:
                    logger.warning(f"[STILL BROKEN #{p.id}] '{p.title[:35]}' at {sp_url}")

        await asyncio.gather(*(repair_single(p) for p in broken_prods))

        await session.commit()
        logger.info(f"Successfully repaired {repaired_count} / {len(broken_prods)} broken product images!")


if __name__ == "__main__":
    asyncio.run(rescrape_all())
