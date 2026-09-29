"""
Enterprise Scraper Gateway API
Provides competitor-grade endpoints for:
1. POST /api/v1/scraper/extract (Single URL full extraction in JSON or Markdown)
2. POST /api/v1/scraper/batch (Concurrent multi-URL crawling with bounded workers)
3. POST /api/v1/scraper/test (Diagnostic playground trace)
4. GET /api/v1/scraper/proxies (Active proxy pool status & health)
5. POST /api/v1/scraper/proxies (Dynamic proxy registration)
"""

import time
import asyncio
import logging
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, HttpUrl
from fastapi import APIRouter, HTTPException, BackgroundTasks
from app.scraper.cascade import ScraperCascade
from app.scraper.content_normalizer import content_normalizer
from app.scraper.proxy_rotator import proxy_manager
from app.scraper.diagnostic_logger import diagnostic_collector

logger = logging.getLogger("pricehound.api.scraper_gateway")
router = APIRouter(prefix="/scraper", tags=["Enterprise Scraper Gateway"])


class ExtractRequest(BaseModel):
    url: str
    target_currency: str = "USD"
    include_markdown: bool = True
    include_specs: bool = True
    include_gallery: bool = True


class BatchScrapeRequest(BaseModel):
    urls: List[str]
    concurrency: int = 5
    target_currency: str = "USD"


class TestScrapeRequest(BaseModel):
    url: str
    target_currency: str = "USD"


class RegisterProxyRequest(BaseModel):
    proxy_url: str
    country: str = "US"


@router.post("/extract")
async def extract_product_content(req: ExtractRequest):
    """
    Extracts high-fidelity structured e-commerce data from any product URL.
    Returns normalized technical specifications, clean Markdown descriptions,
    multi-image galleries, and authentic pricing.
    """
    cascade = ScraperCascade()
    start_time = time.time()
    result = await cascade.scrape(req.url, target_currency=req.target_currency)
    duration_ms = round((time.time() - start_time) * 1000, 2)

    if not result:
        raise HTTPException(status_code=422, detail="Unable to extract product data from URL")

    html_content = getattr(cascade, "_last_html", "") or ""
    normalized = content_normalizer.normalize_html_content(
        html=html_content,
        title=result.title or "Product",
        price=result.price,
        currency=result.currency or req.target_currency,
        in_stock=result.in_stock,
        primary_image=result.image_url
    )

    return {
        "status": "success",
        "url": req.url,
        "store": result.store_domain or "Store",
        "title": result.title,
        "price": result.price,
        "original_price": result.original_price,
        "currency": result.currency,
        "in_stock": result.in_stock,
        "rating": result.rating,
        "reviews_count": result.review_count,
        "specs": normalized["specs"] if req.include_specs else {},
        "images": normalized["images"] if req.include_gallery else [result.image_url],
        "markdown": normalized["markdown"] if req.include_markdown else None,
        "provenance": {
            "resolution_layer": result.resolution_layer or "CASCADE",
            "winning_selector": result.winning_selector or "DOM",
            "duration_ms": duration_ms
        }
    }


@router.post("/batch")
async def batch_scrape_urls(req: BatchScrapeRequest):
    """
    High-throughput batch scraping API.
    Processes up to 50 URLs concurrently with per-domain rate limiting and pacer delays.
    """
    if len(req.urls) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 URLs allowed per batch request")

    concurrency = max(1, min(req.concurrency, 10))
    sem = asyncio.Semaphore(concurrency)
    cascade = ScraperCascade()

    async def _scrape_single(url: str) -> Dict[str, Any]:
        async with sem:
            t0 = time.time()
            try:
                res = await cascade.scrape(url, target_currency=req.target_currency)
                ms = round((time.time() - t0) * 1000, 2)
                if res:
                    return {
                        "url": url,
                        "status": "success",
                        "store": res.store_domain or "Store",
                        "title": res.title,
                        "price": res.price,
                        "original_price": res.original_price,
                        "currency": res.currency,
                        "in_stock": res.in_stock,
                        "duration_ms": ms
                    }
                else:
                    return {
                        "url": url,
                        "status": "failed",
                        "error": "No price or product data detected",
                        "duration_ms": ms
                    }
            except Exception as exc:
                ms = round((time.time() - t0) * 1000, 2)
                return {
                    "url": url,
                    "status": "error",
                    "error": str(exc),
                    "duration_ms": ms
                }

    start_batch = time.time()
    tasks = [_scrape_single(u) for u in req.urls]
    results = await asyncio.gather(*tasks)
    total_duration_ms = round((time.time() - start_batch) * 1000, 2)

    successful = [r for r in results if r["status"] == "success"]

    return {
        "total_requested": len(req.urls),
        "successful_count": len(successful),
        "failed_count": len(req.urls) - len(successful),
        "total_duration_ms": total_duration_ms,
        "concurrency": concurrency,
        "results": results
    }


@router.post("/test")
async def test_scraper_diagnostics(req: TestScrapeRequest):
    """
    Interactive diagnostic playground.
    Executes a step-by-step trace of the 5-layer cascade against any URL.
    """
    cascade = ScraperCascade()
    t0 = time.time()
    res = await cascade.scrape(req.url, target_currency=req.target_currency)
    total_ms = round((time.time() - t0) * 1000, 2)

    return {
        "url": req.url,
        "timestamp": time.time(),
        "total_latency_ms": total_ms,
        "result_found": bool(res),
        "scraped_data": {
            "title": res.title if res else None,
            "price": res.price if res else None,
            "original_price": res.original_price if res else None,
            "currency": res.currency if res else None,
            "in_stock": res.in_stock if res else False,
            "store_name": res.store_domain if res else "Unknown"
        } if res else None,
        "diagnostic_trace": {
            "proxy_used": proxy_manager.get_proxy(req.url) or "DIRECT_CONNECTION",
            "resolution_layer": res.resolution_layer if res else "CASCADE_COMPLETED",
            "winning_selector": res.winning_selector if res else None
        }
    }


@router.get("/proxies")
async def get_proxy_gateway_status():
    """
    Returns active proxy pool status, active providers, and quarantine telemetry.
    """
    return proxy_manager.get_pool_status()


@router.post("/proxies")
async def register_proxy(req: RegisterProxyRequest):
    """
    Registers a new custom or commercial proxy into the active gateway pool.
    """
    added = proxy_manager.add_proxy(req.proxy_url, country=req.country)
    if not added:
        raise HTTPException(status_code=400, detail="Proxy URL is invalid or already registered")
    return {"status": "registered", "proxy_url": req.proxy_url, "country": req.country}


@router.delete("/proxies")
async def clear_dynamic_proxies():
    """
    Clears all dynamically registered proxies and resets to system defaults.
    """
    proxy_manager.clear_pool()
    return {"status": "pool_reset", "current_pool_size": proxy_manager.pool_size}
