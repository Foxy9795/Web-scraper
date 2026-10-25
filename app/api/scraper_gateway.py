"""
Enterprise Scraper Gateway API (administrator only)
Provides competitor-grade endpoints for:
1. POST /api/v1/scraper/extract (Single URL full extraction in JSON or Markdown)
2. POST /api/v1/scraper/batch (Concurrent multi-URL crawling with bounded workers)
3. POST /api/v1/scraper/test (Diagnostic playground trace)
4. GET /api/v1/scraper/proxies (Active proxy pool status & health)
5. POST /api/v1/scraper/proxies (Dynamic proxy registration)

Every route requires an administrator: these endpoints make outbound requests on the server's behalf
and can reconfigure the shared proxy pool, so they must never be reachable anonymously.
"""

import time
import asyncio
import logging
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException
from app.api.auth import require_admin_user
from app.scraper.cascade import ScraperCascade
from app.scraper.content_normalizer import content_normalizer
from app.scraper.proxy_rotator import proxy_manager
from app.services.currency import convert_currency
from app.services.image_resolver import is_safe_url_host_async

logger = logging.getLogger("pricehound.api.scraper_gateway")
router = APIRouter(prefix="/scraper", tags=["Enterprise Scraper Gateway"], dependencies=[Depends(require_admin_user)])

MAX_BATCH_URLS = 50
_ALLOWED_PROXY_SCHEMES = {"http", "https", "socks5", "socks5h", "socks4"}


class ExtractRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    target_currency: str = Field("USD", max_length=10)
    include_markdown: bool = True
    include_specs: bool = True
    include_gallery: bool = True


class BatchScrapeRequest(BaseModel):
    urls: List[str] = Field(..., max_length=MAX_BATCH_URLS)
    concurrency: int = 5
    target_currency: str = Field("USD", max_length=10)


class TestScrapeRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    target_currency: str = Field("USD", max_length=10)


class RegisterProxyRequest(BaseModel):
    proxy_url: str = Field(..., max_length=512)
    country: str = Field("US", max_length=8)


async def _require_public_http_url(url: str) -> str:
    clean = (url or "").strip()
    if not clean.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")
    if not await is_safe_url_host_async(clean):
        raise HTTPException(status_code=400, detail="URL must point to a public host (private/internal addresses are blocked)")
    return clean


def _convert(amount: Optional[float], from_currency: Optional[str], to_currency: str) -> Optional[float]:
    """Converts a scraped amount into the caller's target currency (None stays None, and so does an amount with no exchange rate to it)."""
    if amount is None:
        return None
    source = (from_currency or to_currency or "USD").upper()
    target = (to_currency or "USD").upper()
    if source == target:
        return amount
    try:
        converted = convert_currency(amount, source, target)
    except Exception:
        return None
    return None if converted is None else round(converted, 2)


@router.post("/extract")
async def extract_product_content(req: ExtractRequest):
    """
    Extracts high-fidelity structured e-commerce data from any product URL.
    Returns normalized technical specifications, clean Markdown descriptions,
    multi-image galleries, and authentic pricing.
    """
    url = await _require_public_http_url(req.url)
    cascade = ScraperCascade()
    start_time = time.time()
    result, layer_used = await cascade.scrape(url)
    duration_ms = round((time.time() - start_time) * 1000, 2)

    if not result:
        raise HTTPException(status_code=422, detail="Unable to extract product data from URL")

    html_content = cascade._last_html or ""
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
        "url": url,
        "store": result.store_domain or urlparse(url).netloc,
        "title": result.title,
        "price": result.price,
        "original_price": result.original_price,
        "currency": result.currency,
        "target_currency": req.target_currency,
        "converted_price": _convert(result.price, result.currency, req.target_currency),
        "converted_original_price": _convert(result.original_price, result.currency, req.target_currency),
        "in_stock": result.in_stock,
        "rating": result.rating,
        "reviews_count": result.review_count,
        "specs": normalized["specs"] if req.include_specs else {},
        "images": normalized["images"] if req.include_gallery else [result.image_url],
        "markdown": normalized["markdown"] if req.include_markdown else None,
        "provenance": {
            "resolution_layer": result.resolution_layer or layer_used or "CASCADE",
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
    if len(req.urls) > MAX_BATCH_URLS:
        raise HTTPException(status_code=400, detail=f"Maximum {MAX_BATCH_URLS} URLs allowed per batch request")

    concurrency = max(1, min(req.concurrency, 10))
    sem = asyncio.Semaphore(concurrency)

    async def _scrape_single(raw_url: str) -> Dict[str, Any]:
        async with sem:
            t0 = time.time()
            try:
                url = await _require_public_http_url(raw_url)
                res, _layer = await ScraperCascade().scrape(url)
                ms = round((time.time() - t0) * 1000, 2)
                if res:
                    return {
                        "url": url,
                        "status": "success",
                        "store": res.store_domain or urlparse(url).netloc,
                        "title": res.title,
                        "price": res.price,
                        "original_price": res.original_price,
                        "currency": res.currency,
                        "converted_price": _convert(res.price, res.currency, req.target_currency),
                        "target_currency": req.target_currency,
                        "in_stock": res.in_stock,
                        "duration_ms": ms
                    }
                return {
                    "url": raw_url,
                    "status": "failed",
                    "error": "No price or product data detected",
                    "duration_ms": ms
                }
            except HTTPException as exc:
                return {"url": raw_url, "status": "error", "error": exc.detail, "duration_ms": round((time.time() - t0) * 1000, 2)}
            except Exception as exc:
                logger.warning(f"[Gateway batch] {raw_url[:120]} failed: {type(exc).__name__}: {exc}")
                return {
                    "url": raw_url,
                    "status": "error",
                    "error": "Scrape failed unexpectedly",
                    "duration_ms": round((time.time() - t0) * 1000, 2)
                }

    start_batch = time.time()
    results = await asyncio.gather(*[_scrape_single(u) for u in req.urls])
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
    Executes a step-by-step trace of the cascade against a public URL.
    """
    url = await _require_public_http_url(req.url)
    cascade = ScraperCascade()
    t0 = time.time()
    res, layer_used = await cascade.scrape(url)
    total_ms = round((time.time() - t0) * 1000, 2)

    return {
        "url": url,
        "timestamp": time.time(),
        "total_latency_ms": total_ms,
        "result_found": bool(res),
        "scraped_data": {
            "title": res.title,
            "price": res.price,
            "original_price": res.original_price,
            "currency": res.currency,
            "converted_price": _convert(res.price, res.currency, req.target_currency),
            "in_stock": res.in_stock,
            "store_name": res.store_domain or urlparse(url).netloc
        } if res else None,
        "diagnostic_trace": {
            "proxy_configured": bool(proxy_manager.get_proxy(url)),
            "resolution_layer": (res.resolution_layer if res else None) or layer_used or "CASCADE_COMPLETED",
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
    parsed = urlparse(req.proxy_url.strip())
    if parsed.scheme.lower() not in _ALLOWED_PROXY_SCHEMES or not parsed.hostname:
        raise HTTPException(
            status_code=400,
            detail="Proxy URL must look like scheme://[user:pass@]host:port (http, https, socks4, socks5)"
        )
    added = proxy_manager.add_proxy(req.proxy_url, country=req.country)
    if not added:
        raise HTTPException(status_code=400, detail="Proxy URL is invalid or already registered")
    # Never echo credentials back: only the host part is returned.
    return {"status": "registered", "proxy_host": f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname, "country": req.country}


@router.delete("/proxies")
async def clear_dynamic_proxies():
    """
    Clears all dynamically registered proxies and resets to system defaults.
    """
    proxy_manager.clear_pool()
    return {"status": "pool_reset", "current_pool_size": proxy_manager.pool_size}
