"""
crawl_remaining_stores.py — Advanced autonomous crawler for remaining unverified stores.
Uses:
1. WooCommerce Store API (/wp-json/wc/store/v1/products)
2. Product Sitemaps (/sitemap_products_1.xml, /product-sitemap.xml, /sitemap.xml)
3. 1-Hop Category & Shop discovery (crawling /shop, /collections, /catalog)
4. ScraperCascade live extraction & ProductIngestionService
"""
import os
import sys
import time
import re
import random
import asyncio
import logging
import urllib.parse
from typing import Optional, Dict, Any, List
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select
from app.core.database import async_session_factory
from app.services.product_ingestion import ProductIngestionService
from app.models.store import Store
from app.models.scrape_attempt import ScrapeAttempt
from app.models.enums import StoreStatus, DataSource
from app.scraper.cascade import ScraperCascade

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pricehound.crawler_v2")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

async def discover_deep_pdp(domain: str, session: AsyncSession) -> Optional[str]:
    clean_d = domain.lower().split("/")[0].replace("www.", "")
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    # 1. WooCommerce REST API
    try:
        r = await session.get(f"https://{clean_d}/wp-json/wc/store/v1/products?per_page=3", headers=headers, timeout=5)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list) and len(data) > 0 and data[0].get("permalink"):
                return data[0]["permalink"]
    except Exception:
        pass

    # 2. Product Sitemaps
    sitemap_paths = [
        f"https://{clean_d}/sitemap_products_1.xml",
        f"https://{clean_d}/product-sitemap.xml",
        f"https://{clean_d}/sitemap-products.xml",
        f"https://www.{clean_d}/sitemap_products_1.xml",
        f"https://www.{clean_d}/product-sitemap.xml",
    ]
    for sm_url in sitemap_paths:
        try:
            r = await session.get(sm_url, headers=headers, timeout=5)
            if r.status_code == 200 and "<loc>" in r.text:
                locs = re.findall(r'<loc>(https?://[^<]+)</loc>', r.text)
                prod_locs = [
                    u for u in locs
                    if not u.endswith('.xml') and not any(skip in u.lower() for skip in ['/category', '/tag', '/page', '/author', '/cart'])
                ]
                if prod_locs:
                    return prod_locs[0]
        except Exception:
            pass

    # 3. Homepage + 1-Hop Category Crawl
    for prefix in [f"https://www.{clean_d}", f"https://{clean_d}"]:
        try:
            r = await session.get(prefix, headers=headers, timeout=6, allow_redirects=True)
            if r.status_code == 200 and r.text:
                soup = BeautifulSoup(r.text, "lxml")
                # Direct product links
                for a in soup.select("a[href]"):
                    href = a.get("href", "").strip()
                    full = urllib.parse.urljoin(prefix, href)
                    p = urllib.parse.urlparse(full)
                    if clean_d in p.netloc:
                        path = p.path.lower()
                        if any(pat in path for pat in ["/product/", "/products/", "/item/", "/p/", "/ip/", "/dp/"]):
                            if not any(skip in path for skip in ["/search", "/cart", "/login", "/account", "/category", "/collections", "/help"]):
                                parts = [x for x in path.split("/") if x]
                                if len(parts) >= 2:
                                    return full

                # 1-Hop to shop/category
                cat_links = []
                for a in soup.select("a[href]"):
                    href = a.get("href", "").strip()
                    full = urllib.parse.urljoin(prefix, href)
                    p = urllib.parse.urlparse(full)
                    if clean_d in p.netloc:
                        path = p.path.lower()
                        if any(pat in path for pat in ["/shop", "/collections", "/catalog", "/category", "/all"]):
                            if not any(skip in path for skip in ["/cart", "/login", "/account"]):
                                cat_links.append(full)
                
                if cat_links:
                    cat_url = cat_links[0]
                    r_cat = await session.get(cat_url, headers=headers, timeout=6)
                    if r_cat.status_code == 200 and r_cat.text:
                        soup_cat = BeautifulSoup(r_cat.text, "lxml")
                        for a in soup_cat.select("a[href]"):
                            href = a.get("href", "").strip()
                            full = urllib.parse.urljoin(cat_url, href)
                            p = urllib.parse.urlparse(full)
                            if clean_d in p.netloc:
                                path = p.path.lower()
                                if any(pat in path for pat in ["/product/", "/products/", "/item/", "/p/", "/ip/"]) or len([x for x in path.split('/') if x]) >= 2:
                                    if not any(skip in path for skip in ["/search", "/cart", "/login", "/account", "/help", "/category", "/collections", "/shop"]):
                                        return full
        except Exception:
            pass

    return None

async def crawl_store(store: Dict[str, Any], cascade: ScraperCascade, sem: asyncio.Semaphore) -> bool:
    domain = store["domain"]
    name = store["name"]
    async with sem:
        t0 = time.time()
        try:
            async with AsyncSession(impersonate="chrome124") as s:
                pdp_url = await discover_deep_pdp(domain, s)
            
            if not pdp_url:
                return False

            # Scrape PDP via cascade
            scraped = await cascade.scrape_pdp(pdp_url)
            duration_ms = int((time.time() - t0) * 1000)

            if scraped and scraped.price and scraped.price > 0 and scraped.title:
                # Ingest into DB
                async with async_session_factory() as db:
                    p, sp = await ProductIngestionService.ingest_scraped_product(
                        db=db,
                        scraped_data=scraped,
                        store_domain=domain,
                        source_url=pdp_url,
                        data_source=DataSource.SCRAPED_LIVE
                    )
                    # Mark store supported
                    st = (await db.execute(select(Store).where(Store.domain == domain))).scalar_one_or_none()
                    if st:
                        st.status = StoreStatus.SUPPORTED
                        st.verified_product_count = (st.verified_product_count or 0) + 1
                    
                    # Record successful scrape attempt
                    attempt = ScrapeAttempt(
                        store_id=st.id if st else None,
                        store_product_id=sp.id if sp else None,
                        url=pdp_url,
                        success=True,
                        layer_used=scraped.layer_used or "L2_CURL_CFFI",
                        extracted_price=scraped.price,
                        duration_ms=duration_ms,
                    )
                    db.add(attempt)
                    await db.commit()

                logger.info(f"VERIFIED: {name} ({domain}) -> {scraped.title[:35]} @ ${scraped.price:.2f}")
                return True
        except Exception as e:
            logger.debug(f"Failed {domain}: {e}")
        return False

async def main():
    logger.info("Starting Advanced Discovery on Remaining Unverified Stores...")
    async with async_session_factory() as db:
        res = await db.execute(select(Store).where(Store.status == StoreStatus.UNVERIFIED))
        unverified = [{"id": s.id, "name": s.name, "domain": s.domain} for s in res.scalars().all()]
    
    logger.info(f"Found {len(unverified)} unverified stores to scan.")
    cascade = ScraperCascade()
    sem = asyncio.Semaphore(12)
    
    tasks = [crawl_store(st, cascade, sem) for st in unverified]
    results = await asyncio.gather(*tasks)
    success_count = sum(1 for r in results if r)
    logger.info(f"DONE: Successfully scraped and verified {success_count} additional stores!")

if __name__ == '__main__':
    asyncio.run(main())
