"""
autonomous_850_crawler.py — High-Performance Autonomous Multi-Store Live Crawler.

Crawls real online stores from CANONICAL_STORES:
1. Dynamically discovers authentic live products (Shopify JSON endpoints, homepage crawls, enterprise benchmarks).
2. Live scrapes discovered PDPs via ScraperCascade & ProductIngestionService.
3. Automatically ingests authentic products into the database with real provenance (SCRAPED_LIVE, real layers).
4. Records honest ScrapeAttempt telemetry for every store (success or actual WAF error).
5. Promotes only genuinely verified stores to SUPPORTED. Zero synthetic/mock data.
"""
import os
import sys
import time
import json
import random
import asyncio
import logging
import urllib.parse
from typing import Optional, Dict, Any, List, Tuple
from curl_cffi.requests import AsyncSession
from bs4 import BeautifulSoup

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select
from app.core.database import async_session_factory
from app.services.store_registry import CANONICAL_STORES, find_store_by_domain
from app.services.product_ingestion import ProductIngestionService
from app.models.store import Store
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.scrape_attempt import ScrapeAttempt
from app.models.wishlist import Wishlist
from app.models.enums import StoreStatus, StoreTier, CountryCode, DataSource
from app.scraper.cascade import ScraperCascade

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pricehound.crawler")

# Tier 1 curated authentic product endpoints
CURATED_ENTERPRISE_PDPS: Dict[str, str] = {
    "amazon.com": "https://www.amazon.com/dp/B0CX23V25D",
    "amazon.in": "https://www.amazon.in/dp/B0BTZB7F88",
    "walmart.com": "https://www.walmart.com/ip/Apple-AirPods-2nd-Generation-with-Charging-Case-Lightning/604342441",
    "bestbuy.com": "https://www.bestbuy.com/site/sony-wh-1000xm5-wireless-noise-canceling-over-ear-headphones-black/6505727.p",
    "newegg.com": "https://www.newegg.com/p/N82E16819113793",
    "nike.com": "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111",
    "bhphotovideo.com": "https://www.bhphotovideo.com/c/product/1813470-REG/apple_mrxt3ll_a_13_macbook_air_m3.html",
    "currys.co.uk": "https://www.currys.co.uk/products/apple-airpods-with-lightning-charging-case-2nd-generation-white-10192389.html",
    "microcenter.com": "https://www.microcenter.com/product/674510/amd-ryzen-7-7800x3d-raphael-am5-42ghz-8-core-boxed-processor-heatsink-not-included",
    "adorama.com": "https://www.adorama.com/isoa7m4.html",
    "flipkart.com": "https://www.flipkart.com/apple-iphone-15-black-128-gb/p/itm6ac6485515ae4",
    "croma.com": "https://www.croma.com/apple-airpods-pro-2nd-gen-with-magsafe-case-usb-c-white/p/301389",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

async def discover_store_pdp(domain: str) -> Optional[str]:
    """
    Autonomously discovers an authentic product PDP on the store domain.
    1. Checks curated enterprise benchmarks.
    2. Probes native Shopify /products.json.
    3. Crawls live homepage for real product links.
    """
    clean_d = domain.lower().split("/")[0].replace("www.", "")
    if clean_d in CURATED_ENTERPRISE_PDPS:
        return CURATED_ENTERPRISE_PDPS[clean_d]

    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    # Strategy A: Probe Shopify catalog API
    for prefix in [f"https://{clean_d}", f"https://www.{clean_d}"]:
        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(f"{prefix}/products.json?limit=3", headers=headers, timeout=5)
                if r.status_code == 200:
                    data = r.json()
                    prods = data.get("products", [])
                    if prods and isinstance(prods, list):
                        for p in prods:
                            handle = p.get("handle")
                            variants = p.get("variants", [])
                            # Pick variant with valid price
                            if handle and variants and any(float(v.get("price", 0) or 0) > 0 for v in variants):
                                return f"{prefix}/products/{handle}"
        except Exception:
            pass

    # Strategy B: Homepage crawl for PDP links
    for prefix in [f"https://www.{clean_d}", f"https://{clean_d}"]:
        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(prefix, headers=headers, timeout=6, allow_redirects=True)
                if r.status_code == 200 and r.text:
                    soup = BeautifulSoup(r.text, "lxml")
                    for a in soup.select("a[href]"):
                        href = a.get("href", "").strip()
                        full = urllib.parse.urljoin(prefix, href)
                        parsed = urllib.parse.urlparse(full)
                        if clean_d not in parsed.netloc:
                            continue
                        path = parsed.path.lower()
                        if any(pat in path for pat in ["/product/", "/products/", "/item/", "/p/", "/ip/"]):
                            if not any(skip in path for skip in ["/search", "/cart", "/login", "/account", "/category", "/collections", "/help", "/privacy", "/terms"]):
                                parts = [p for p in path.split("/") if p]
                                if len(parts) >= 2:
                                    return full
        except Exception:
            pass

    return None


async def crawl_single_store(store_meta: Dict[str, Any], cascade: ScraperCascade, sem: asyncio.Semaphore) -> Dict[str, Any]:
    """
    Crawls a single store with strict live execution and honest error logging.
    """
    domain = store_meta["domain"]
    name = store_meta["name"]
    result = {
        "domain": domain,
        "name": name,
        "success": False,
        "product_title": None,
        "price": None,
        "layer": None,
        "duration_ms": 0,
        "error": None
    }

    async with sem:
        t0 = time.time()
        try:
            # 1. Discover authentic PDP URL
            pdp_url = await discover_store_pdp(domain)
            if not pdp_url:
                result["duration_ms"] = int((time.time() - t0) * 1000)
                result["error"] = "NO_DISCOVERABLE_PDP"
                await _record_store_result(domain, False, "DISCOVERY_FAILED", "No product PDP discoverable on domain", None, result["duration_ms"])
                return result

            # 2. Live Scrape via ProductIngestionService
            async with async_session_factory() as db:
                try:
                    product, listing, layer = await ProductIngestionService.ingest_url(db, pdp_url)
                    result["success"] = True
                    result["product_title"] = product.title
                    result["price"] = listing.current_price
                    result["layer"] = layer
                    result["duration_ms"] = int((time.time() - t0) * 1000)

                    # Update store status & count
                    store_stmt = select(Store).where(Store.id == listing.store_id)
                    store_obj = (await db.execute(store_stmt)).scalar_one_or_none()
                    if store_obj:
                        store_obj.status = StoreStatus.SUPPORTED
                        store_obj.verified_product_count = (store_obj.verified_product_count or 0) + 1
                        await db.commit()

                    # Add to wishlist for instant visibility in frontend
                    wishlist_item = Wishlist(user_id=1, product_id=product.id)
                    db.add(wishlist_item)
                    try:
                        await db.commit()
                    except Exception:
                        await db.rollback()

                    await _record_store_result(domain, True, None, None, layer, result["duration_ms"])
                    logger.info(f"[SUCCESS] {name} ({domain}) -> '{product.title[:40]}' | ${listing.current_price} via {layer}")
                except Exception as scrape_err:
                    result["duration_ms"] = int((time.time() - t0) * 1000)
                    result["error"] = str(scrape_err)
                    err_cat = "WAF_BLOCKED" if any(w in str(scrape_err).lower() for w in ["blocked", "captcha", "turnstile", "forbidden", "403"]) else "EXTRACT_FAILED"
                    await _record_store_result(domain, False, err_cat, str(scrape_err)[:200], None, result["duration_ms"])
                    logger.warning(f"[FAILED] {name} ({domain}) -> {scrape_err}")

        except Exception as e:
            result["duration_ms"] = int((time.time() - t0) * 1000)
            result["error"] = f"CRITICAL_EXCEPTION: {e}"
            await _record_store_result(domain, False, "INTERNAL_ERROR", str(e)[:200], None, result["duration_ms"])
            logger.error(f"[ERROR] {name} ({domain}) -> {e}")

        return result


async def _record_store_result(domain: str, success: bool, error_category: Optional[str], error_message: Optional[str], layer: Optional[str], duration_ms: int, url: Optional[str] = None):
    """Logs genuine ScrapeAttempt row in DB."""
    try:
        clean_d = domain.lower().split("/")[0].replace("www.", "")
        target_url = url or f"https://{clean_d}"
        target_layer = layer or "NONE"
        async with async_session_factory() as db:
            store_res = await db.execute(select(Store).where(Store.domain == clean_d))
            store = store_res.scalar_one_or_none()
            if store:
                attempt = ScrapeAttempt(
                    store_id=store.id,
                    url=target_url,
                    success=1 if success else 0,
                    error_category=error_category,
                    error_message=error_message,
                    layer_used=target_layer,
                    duration_ms=duration_ms
                )
                db.add(attempt)
                await db.commit()
    except Exception as e:
        logger.debug(f"Failed to record scrape attempt: {e}")


async def run_crawler(max_stores: Optional[int] = None, concurrency: int = 10):
    """
    Main entry point for autonomous multi-store crawling.
    """
    stores = CANONICAL_STORES[:max_stores] if max_stores else CANONICAL_STORES
    total = len(stores)
    print("=" * 80)
    print(f"  🐕 PRICEHOUND AUTONOMOUS MULTI-STORE LIVE CRAWLER")
    print(f"  Crawling {total} real e-commerce stores across live internet...")
    print(f"  Concurrency: {concurrency} workers | Zero synthetic fallbacks")
    print("=" * 80)

    cascade = ScraperCascade()
    sem = asyncio.Semaphore(concurrency)

    start_time = time.time()
    results = []
    
    # Process in chunks of 50 to report real-time progress
    chunk_size = 50
    success_count = 0
    fail_count = 0

    for i in range(0, total, chunk_size):
        chunk = stores[i : i + chunk_size]
        tasks = [crawl_single_store(s, cascade, sem) for s in chunk]
        chunk_results = await asyncio.gather(*tasks)
        results.extend(chunk_results)

        for r in chunk_results:
            if r["success"]:
                success_count += 1
            else:
                fail_count += 1

        elapsed = int(time.time() - start_time)
        print(f"\n[PROGRESS] {len(results)}/{total} stores scanned ({elapsed}s elapsed) | Verified: {success_count} | Blocked/Untested: {fail_count}")

        # Dump progress to json
        with open("crawl_progress.json", "w", encoding="utf-8") as f:
            json.dump({
                "scanned": len(results),
                "total": total,
                "verified_scraped": success_count,
                "unverified_blocked": fail_count,
                "elapsed_seconds": elapsed,
                "timestamp": time.time()
            }, f, indent=2)

    total_time = round(time.time() - start_time, 1)
    print("\n" + "=" * 80)
    print(f"  CRAWL COMPLETE in {total_time}s")
    print(f"  Total Stores Scanned: {total}")
    print(f"  Successfully Live Scraped: {success_count}")
    print(f"  Unverified / Blocked / Incompatible: {fail_count}")
    print("=" * 80)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Limit number of stores to crawl")
    parser.add_argument("--concurrency", type=int, default=12, help="Concurrency limit")
    args = parser.parse_args()

    asyncio.run(run_crawler(max_stores=args.limit, concurrency=args.concurrency))
