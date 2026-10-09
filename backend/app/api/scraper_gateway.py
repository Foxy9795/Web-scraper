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
from app.scraper.enterprise_pdp_matrix import EnterprisePdpMatrixExtractor
from app.scraper.geo_inventory_resolver import GeoInventoryResolver
from app.scraper.semantic_buybox_engine import SemanticBuyBoxGraphEngine
from app.scraper.buybox_marketplace_engine import BuyBoxMarketplaceEngine
from app.scraper.promotion_stacking_engine import PromotionStackingEngine
from app.scraper.cross_store_entity_disambiguator import CrossStoreEntityDisambiguator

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
    """Converts a scraped amount into the caller's target currency (None stays None)."""
    if amount is None:
        return None
    source = (from_currency or to_currency or "USD").upper()
    target = (to_currency or "USD").upper()
    if source == target:
        return amount
    try:
        return round(convert_currency(amount, source, target), 2)
    except Exception:
        return None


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


class MatrixRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    target_currency: str = Field("USD", max_length=10)


class GeoQuoteRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    postal_code: str = Field("75001", max_length=20)


class BuyBoxRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    target_currency: str = Field("USD", max_length=10)


class AutonomaRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    postal_code: Optional[str] = Field("90210", max_length=20)
    target_currency: str = Field("USD", max_length=10)


class ArbitrageRequest(BaseModel):
    urls: List[str] = Field(..., min_length=2, max_length=20)
    target_currency: str = Field("USD", max_length=10)


@router.post("/matrix")
async def extract_product_matrix(req: MatrixRequest):
    """
    Extracts complete multi-variant combination matrix (SKU, Color, Size, Stock, Pricing).
    """
    url = await _require_public_http_url(req.url)
    cascade = ScraperCascade()
    result, layer_used = await cascade.scrape(url)
    html_content = getattr(cascade, "_last_html", "") or ""
    matrix = EnterprisePdpMatrixExtractor.extract_matrix(html_content, url)

    prod_title = matrix.product_title if (matrix and matrix.product_title) else (result.title if result else "Product")
    total_vars = matrix.total_variants if matrix else (1 if result else 0)
    in_stock_vars = matrix.in_stock_variants if matrix else (1 if (result and result.in_stock) else 0)
    min_p = matrix.min_price if matrix else (result.price if result else 0.0)
    max_p = matrix.max_price if matrix else (result.price if result else 0.0)

    return {
        "status": "success",
        "url": url,
        "product_title": prod_title,
        "total_variants": total_vars,
        "in_stock_variants": in_stock_vars,
        "min_price": min_p,
        "max_price": max_p,
        "currency": matrix.currency if matrix else (result.currency if result else req.target_currency),
        "options_summary": matrix.options_summary if matrix else {},
        "variants": [v.model_dump() if hasattr(v, "model_dump") else v.__dict__ for v in (matrix.variants if matrix else [])]
    }


@router.post("/geo-quote")
async def resolve_geo_fulfillment_quote(req: GeoQuoteRequest):
    """
    Resolves hyper-local ZIP-code pricing, store inventory, delivery windows, and pickup options.
    """
    url = await _require_public_http_url(req.url)
    quote = await GeoInventoryResolver.resolve_fulfillment(url=url, postal_code=req.postal_code)
    if not quote:
        raise HTTPException(status_code=422, detail="Unable to resolve geo inventory for specified location")

    return {
        "status": "success",
        "url": url,
        "postal_code": quote.postal_code,
        "store": quote.store_domain,
        "effective_price": quote.effective_price,
        "currency": quote.currency,
        "in_stock_for_delivery": quote.in_stock_for_delivery,
        "in_stock_for_pickup": quote.in_stock_for_pickup,
        "nearest_pickup_store": quote.nearest_pickup_store,
        "fulfillment_options": [f.model_dump() if hasattr(f, "model_dump") else f.__dict__ for f in (quote.fulfillment_options or [])]
    }


@router.post("/buybox")
async def extract_buybox_and_promotions(req: BuyBoxRequest):
    """
    Extracts semantic Buy-Box winner attribution, marketplace competitor distribution,
    and stacked promotional/coupon landed pricing.
    """
    url = await _require_public_http_url(req.url)
    cascade = ScraperCascade()
    result, layer_used = await cascade.scrape(url)
    html_content = getattr(cascade, "_last_html", "") or ""

    semantic_res = SemanticBuyBoxGraphEngine.extract_buybox(html_content, url, req.target_currency)
    marketplace_rep = BuyBoxMarketplaceEngine.extract_buybox_report(html_content, url, req.target_currency)

    base_p = (semantic_res.price if semantic_res and semantic_res.price else None) or (result.price if result else 0.0)
    title = (semantic_res.title if semantic_res and semantic_res.title else None) or (result.title if result else "Product")

    promotions = PromotionStackingEngine.evaluate_promotions(
        html=html_content,
        base_price=base_p,
        shipping_cost=0.0,
        currency=req.target_currency
    )

    return {
        "status": "success",
        "url": url,
        "product_title": title,
        "base_price": base_p,
        "currency": req.target_currency,
        "buybox_winner": {
            "winner_name": marketplace_rep.buybox_winner_name if marketplace_rep else None,
            "ships_from": marketplace_rep.ships_from if marketplace_rep else None,
            "fulfillment_model": marketplace_rep.fulfillment_model if marketplace_rep else "FIRST_PARTY",
            "semantic_confidence": semantic_res.confidence_score if semantic_res else 1.0,
            "cta_label": semantic_res.cta_label if semantic_res else "Add to Cart"
        },
        "marketplace_offers": marketplace_rep.model_dump() if marketplace_rep and hasattr(marketplace_rep, "model_dump") else (marketplace_rep.__dict__ if marketplace_rep else {}),
        "promotion_and_landed_pricing": promotions.model_dump() if promotions and hasattr(promotions, "model_dump") else (promotions.__dict__ if promotions else {})
    }


@router.post("/autonoma")
async def autonoma_full_intelligence(req: AutonomaRequest):
    """
    Full Autonomous PDP Deep-Scan: combines core scrape, variant combinatorics,
    hyper-local fulfillment quotes, and marketplace buybox intelligence into a unified dossier.
    """
    url = await _require_public_http_url(req.url)
    cascade = ScraperCascade()
    result, layer_used = await cascade.scrape(url)
    if not result:
        raise HTTPException(status_code=422, detail="Unable to scrape target product")

    html_content = getattr(cascade, "_last_html", "") or ""
    matrix = EnterprisePdpMatrixExtractor.extract_matrix(html_content, url)
    geo_quote = await GeoInventoryResolver.resolve_fulfillment(url=url, postal_code=req.postal_code or "90210")
    buybox = BuyBoxMarketplaceEngine.extract_buybox_report(html_content, url, req.target_currency)

    return {
        "status": "success",
        "url": url,
        "store": result.store_domain or "Store",
        "pricing": {
            "base_price": result.price,
            "original_price": result.original_price,
            "currency": result.currency or req.target_currency
        },
        "variant_combinatorics": matrix.model_dump() if matrix and hasattr(matrix, "model_dump") else (matrix.__dict__ if matrix else {}),
        "hyper_local_fulfillment": geo_quote.model_dump() if geo_quote and hasattr(geo_quote, "model_dump") else (geo_quote.__dict__ if geo_quote else {}),
        "buybox_and_marketplace": buybox.model_dump() if buybox and hasattr(buybox, "model_dump") else (buybox.__dict__ if buybox else {}),
        "provenance": {
            "resolution_layer": layer_used,
            "in_stock": result.in_stock
        }
    }


@router.post("/arbitrage")
async def detect_cross_store_arbitrage_api(req: ArbitrageRequest):
    """
    Institutional Cross-Store Arbitrage & SKU Disambiguation.
    Compares candidate product URLs, normalizes condition tiers (New vs Refurbished),
    computes true net landed prices, and flags arbitrage spreads.
    """
    validated_urls = []
    for u in req.urls:
        validated_urls.append(await _require_public_http_url(u))

    cascade = ScraperCascade()
    competitor_matrix = []

    for url in validated_urls:
        data, layer_used = await cascade.scrape(url)
        if not data or not data.price:
            continue
        disambiguated = CrossStoreEntityDisambiguator.disambiguate(title=data.title or "")
        shipping = data.shipping_cost if data.shipping_cost is not None else 0.0
        net_landed = round(data.price + shipping, 2)
        store = data.store_domain or urlparse(url).netloc.removeprefix("www.")

        competitor_matrix.append({
            "url": url,
            "store": store,
            "title": data.title,
            "base_price": data.price,
            "shipping_cost": shipping,
            "net_landed_price": net_landed,
            "currency": data.currency or req.target_currency,
            "in_stock": data.in_stock,
            "is_winner": False,
            "disambiguated": disambiguated.model_dump() if hasattr(disambiguated, "model_dump") else disambiguated.__dict__
        })

    if not competitor_matrix:
        raise HTTPException(status_code=422, detail="None of the provided URLs yielded extractable product pricing")

    # Determine winner (lowest net landed price)
    competitor_matrix.sort(key=lambda x: x["net_landed_price"])
    competitor_matrix[0]["is_winner"] = True

    lowest_landed = competitor_matrix[0]["net_landed_price"]
    highest_landed = max(m["net_landed_price"] for m in competitor_matrix)
    absolute_spread = round(highest_landed - lowest_landed, 2)
    best_store = competitor_matrix[0]["store"]

    # Condition consistency check
    conditions = {m["disambiguated"]["condition"] for m in competitor_matrix}
    mismatch_warnings = []
    if len(conditions) > 1:
        condition_consistency = "MIXED_CONDITIONS"
        cond_str = ", ".join(sorted(str(c) for c in conditions))
        mismatch_warnings.append(f"Condition divergence: listings compare different conditions ({cond_str})")
    else:
        condition_consistency = "UNIFORM_CONDITION"

    # Arbitrage grade
    spread_pct = (absolute_spread / highest_landed) if highest_landed > 0 else 0.0
    if absolute_spread >= 50.0 or spread_pct >= 0.15:
        grade = "STRONG_ARBITRAGE"
    elif absolute_spread >= 15.0 or spread_pct >= 0.08:
        grade = "MODERATE_ARBITRAGE"
    elif absolute_spread > 0:
        grade = "MARGINAL_ARBITRAGE"
    else:
        grade = "NO_ARBITRAGE"

    return {
        "status": "success",
        "target_currency": req.target_currency,
        "arbitrage_summary": {
            "comparison_count": len(competitor_matrix),
            "best_store": best_store,
            "lowest_net_landed_price": lowest_landed,
            "highest_net_landed_price": highest_landed,
            "absolute_spread": absolute_spread,
            "arbitrage_grade": grade,
            "condition_consistency": condition_consistency,
            "mismatch_warnings": mismatch_warnings
        },
        "competitor_matrix": competitor_matrix
    }
