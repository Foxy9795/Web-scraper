import logging
import re
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, HttpUrl
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode
from app.scraper.cascade import ScraperCascade
from app.scraper.dedup import calculate_token_similarity
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.currency import convert_currency
from app.services.store_registry import find_store_by_domain, extract_domain_from_url
from app.services.image_resolver import resolve_best_product_image
from app.services.product_ingestion import ProductIngestionService
from app.api.auth import get_current_user
from app.models.user import User

logger = logging.getLogger("pricehound.api.products")
router = APIRouter(prefix="/products", tags=["Products"])

import asyncio
import threading

# Thread-safe & Async-safe Bounded In-Memory Cache with TTL Eviction
_PRODUCTS_CACHE: Dict[str, Any] = {}
_PRODUCTS_CACHE_MAX_ENTRIES = 500
_PRODUCTS_CACHE_TTL = 30.0  # 30 seconds
_CACHE_LOCK: Optional[asyncio.Lock] = None
_SYNC_CACHE_LOCK = threading.Lock()


def _get_cache_lock() -> asyncio.Lock:
    global _CACHE_LOCK
    if _CACHE_LOCK is None:
        _CACHE_LOCK = asyncio.Lock()
    return _CACHE_LOCK


def invalidate_products_cache():
    global _PRODUCTS_CACHE
    with _SYNC_CACHE_LOCK:
        _PRODUCTS_CACHE.clear()


async def async_invalidate_products_cache():
    async with _get_cache_lock():
        with _SYNC_CACHE_LOCK:
            _PRODUCTS_CACHE.clear()


async def async_get_cached_product_response(key: str) -> Optional[Any]:
    import time
    now = time.time()
    async with _get_cache_lock():
        with _SYNC_CACHE_LOCK:
            if key in _PRODUCTS_CACHE:
                entry = _PRODUCTS_CACHE[key]
                if now - entry["timestamp"] < _PRODUCTS_CACHE_TTL:
                    return entry["data"]
                else:
                    _PRODUCTS_CACHE.pop(key, None)
    return None


async def async_set_cached_product_response(key: str, data: Any):
    import time
    now = time.time()
    async with _get_cache_lock():
        with _SYNC_CACHE_LOCK:
            if len(_PRODUCTS_CACHE) >= _PRODUCTS_CACHE_MAX_ENTRIES:
                expired = [k for k, v in list(_PRODUCTS_CACHE.items()) if now - v["timestamp"] > _PRODUCTS_CACHE_TTL]
                for k in expired:
                    _PRODUCTS_CACHE.pop(k, None)
                if len(_PRODUCTS_CACHE) >= _PRODUCTS_CACHE_MAX_ENTRIES:
                    _PRODUCTS_CACHE.clear()
            _PRODUCTS_CACHE[key] = {"data": data, "timestamp": now}


def set_cached_product_response(key: str, data: Any):
    global _PRODUCTS_CACHE
    import time
    now = time.time()
    with _SYNC_CACHE_LOCK:
        if len(_PRODUCTS_CACHE) >= _PRODUCTS_CACHE_MAX_ENTRIES:
            expired = [k for k, v in list(_PRODUCTS_CACHE.items()) if now - v["timestamp"] > _PRODUCTS_CACHE_TTL]
            for k in expired:
                _PRODUCTS_CACHE.pop(k, None)
            if len(_PRODUCTS_CACHE) >= _PRODUCTS_CACHE_MAX_ENTRIES:
                _PRODUCTS_CACHE.clear()
        _PRODUCTS_CACHE[key] = {"data": data, "timestamp": now}


from app.core.datetime_utils import format_utc_iso


def infer_category_and_brand(title: str, domain: str = "") -> tuple[str, Optional[str]]:
    """
    Intelligently infers product category and brand from title and retailer domain.
    """
    t_lower = (title or "").lower()
    d_lower = (domain or "").lower()

    # 1. Category Inference
    category = "General"
    if any(k in t_lower for k in ["shoe", "shoes", "sneaker", "sneakers", "vomero", "air max", "runner", "running", "slides", "cleats", "boots"]):
        category = "Footwear"
    elif any(k in t_lower for k in ["shirt", "t-shirt", "hoodie", "jacket", "pants", "shorts", "dress", "trousers", "jeans", "apparel", "bra", "leggings"]):
        category = "Apparel"
    elif any(k in t_lower for k in ["headphone", "headphones", "earbuds", "earphone", "soundbar", "speaker", "audio", "microphone"]):
        category = "Audio"
    elif any(k in t_lower for k in ["laptop", "macbook", "desktop", "gpu", "cpu", "processor", "ram", "ssd", "motherboard", "keyboard", "mouse", "monitor"]):
        category = "Computers"
    elif any(k in t_lower for k in ["phone", "smartphone", "iphone", "galaxy", "tv", "television", "camera", "smartwatch", "watch", "tablet", "ipad"]):
        category = "Electronics"
    elif any(k in t_lower for k in ["refrigerator", "microwave", "oven", "vacuum", "air conditioner", "ac", "purifier", "blender", "washer"]):
        category = "Appliances"

    # 2. Brand Inference
    KNOWN_BRANDS = [
        "Nike", "Adidas", "Puma", "Apple", "Samsung", "Sony", "Dell", "HP", "Lenovo",
        "Asus", "Acer", "boAt", "Noise", "Logitech", "Razer", "Bose", "Sennheiser",
        "JBL", "OnePlus", "Xiaomi", "Realme", "Canon", "Nikon", "Microsoft", "LG"
    ]
    brand = None
    for b in KNOWN_BRANDS:
        if b.lower() in t_lower or b.lower() in d_lower:
            brand = b
            break

    return category, brand


# Schemas
class BulkImportRequestSchema(BaseModel):
    urls: List[str]


class AddProductByUrlSchema(BaseModel):
    url: str


async def _get_or_create_store(db: AsyncSession, domain: str) -> Store:
    clean_domain = (domain or "").lower().removeprefix("www.").strip()
    stmt = select(Store).where(Store.domain == clean_domain)
    store = (await db.execute(stmt)).scalar_one_or_none()

    if not store:
        meta = find_store_by_domain(clean_domain)
        store = Store(
            name=meta["name"] if meta else clean_domain.title(),
            domain=clean_domain,
            slug=meta["slug"] if meta else clean_domain.replace(".", "-"),
            country=meta["country"] if meta else (CountryCode.IN if clean_domain.endswith(".in") else CountryCode.US),
            tier=meta["tier"] if meta else StoreTier.TIER_B,
            status=StoreStatus.UNVERIFIED,
            verified_product_count=0
        )
        db.add(store)
        await db.commit()
        await db.refresh(store)

    return store


@router.get("/")
async def list_products(
    q: Optional[str] = Query(None, description="Search term across title and brand"),
    category: Optional[str] = Query(None, description="Filter by category"),
    currency: str = Query("USD", description="Target display currency"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    import time
    cache_key = f"products_{q}_{category}_{currency}_{limit}_{offset}"
    now = time.time()

    cached_response = await async_get_cached_product_response(cache_key)
    if cached_response is not None:
        return cached_response

    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store),
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    )

    if q:
        search_term = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.title.ilike(search_term), Product.brand.ilike(search_term)))

    if category and category != "All":
        stmt = stmt.where(Product.category.ilike(category.strip()))

    stmt = stmt.offset(offset).limit(limit)
    res = await db.execute(stmt)
    products = res.scalars().all()

    output = []
    for p in products:
        # Calculate lowest price across available listings
        valid_listings = [l for l in p.listings if l.current_price and l.current_price > 0 and l.in_stock]
        best_price = None
        best_listing = None

        for l in valid_listings:
            norm_price = convert_currency(l.current_price, l.currency, currency)
            if best_price is None or norm_price < best_price:
                best_price = norm_price
                best_listing = l

        deal_metrics = None
        if best_listing:
            deal_metrics = compute_listing_deal_metrics(
                best_listing.current_price,
                best_listing.original_price,
                best_listing.currency,
                best_listing.price_histories,
                target_currency=currency
            )

        output.append({
            "id": p.id,
            "title": p.title,
            "canonical_name": p.title,
            "canonical_slug": p.canonical_slug,
            "brand": p.brand,
            "category": p.category,
            "image_url": p.image_url,
            "store_count": len(p.listings),
            "stores_count": len(p.listings),
            "best_price": best_price,
            "currency": currency,
            "formatted_best_price": f"${best_price:.2f}" if best_price else "N/A",
            "original_price": best_listing.original_price if best_listing else None,
            "original_price_converted": convert_currency(best_listing.original_price, best_listing.currency, currency) if (best_listing and best_listing.original_price) else None,
            "display_currency": currency,
            "deal_rating": deal_metrics["deal_rating"] if deal_metrics else "UNAVAILABLE",
            "discount_percent": deal_metrics["discount_percent"] if deal_metrics else 0.0,
            "is_lowest_in_90_days": deal_metrics["is_lowest_in_90_days"] if deal_metrics else False,
            "is_all_time_low": deal_metrics["is_all_time_low"] if deal_metrics else False,
        })

    response_data = {"products": output, "count": len(output), "currency": currency}
    await async_set_cached_product_response(cache_key, response_data)
    return response_data



@router.get("/{product_id}")
async def get_product_detail(
    product_id: int,
    currency: str = Query("USD", description="Display currency for pricing metrics"),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store),
        selectinload(Product.listings).selectinload(StoreProduct.price_histories),
        selectinload(Product.listings).selectinload(StoreProduct.reviews)
    ).where(Product.id == product_id)

    res = await db.execute(stmt)
    product = res.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    listings_out = []
    all_histories_out = []

    for idx, l in enumerate(product.listings):
        is_primary = (idx == 0 or l.scrape_layer_used != "cross_store_discovery")
        norm_price = convert_currency(l.current_price, l.currency, currency) if l.current_price else None
        
        # If original_price was not scraped as higher, default MRP to current_price
        orig_price_val = l.original_price if (l.original_price and l.original_price > 0) else l.current_price
        norm_orig_price = convert_currency(orig_price_val, l.currency, currency) if orig_price_val else norm_price
        
        deal_metrics = compute_listing_deal_metrics(
            l.current_price,
            l.original_price,
            l.currency,
            l.price_histories,
            target_currency=currency
        )

        listings_out.append({
            "id": l.id,
            "store_name": l.store.name if l.store else "Retailer",
            "store_domain": l.store.domain if l.store else "",
            "store_tier": l.store.tier.value if l.store else "tier_b",
            "url": l.url,
            "native_price": l.current_price,
            "native_original_price": orig_price_val,
            "native_currency": l.currency,
            "converted_price": norm_price,
            "converted_original_price": norm_orig_price,
            "discount_percent": deal_metrics["discount_percent"] if deal_metrics else 0.0,
            "display_currency": currency,
            "in_stock": l.in_stock,
            "is_primary": is_primary,
            "data_source": l.data_source.value,  # PROVENANCE INVARIANT
            "scrape_layer_used": l.scrape_layer_used,
            "last_scraped_at": format_utc_iso(l.last_scraped_at),
            "rating": l.rating,
            "review_count": l.review_count,
            "deal_metrics": deal_metrics
        })

        for h in l.price_histories:
            all_histories_out.append({
                "id": h.id,
                "listing_id": l.id,
                "store_name": l.store.name if l.store else "Retailer",
                "price": h.price,
                "converted_price": convert_currency(h.price, h.currency, currency),
                "currency": h.currency,
                "is_primary": is_primary,
                "data_source": h.data_source.value,
                "sale_event": h.sale_event,
                "recorded_at": format_utc_iso(h.recorded_at)
            })

    # Sort histories chronologically
    all_histories_out.sort(key=lambda x: x["recorded_at"])

    best_pr = listings_out[0]["converted_price"] if (listings_out and listings_out[0]["converted_price"]) else None
    return {
        "id": product.id,
        "title": product.title,
        "canonical_name": product.title,
        "canonical_slug": product.canonical_slug,
        "brand": product.brand,
        "category": product.category,
        "image_url": product.image_url,
        "description": product.description,
        "stores_count": len(listings_out),
        "best_price": best_pr,
        "currency": currency,
        "formatted_best_price": f"${best_pr:.2f}" if best_pr else "N/A",
        "listings": listings_out,
        "prices": listings_out,
        "price_history": all_histories_out,
        "history": all_histories_out,
        "display_currency": currency
    }



@router.post("/{product_id}/discover")
async def discover_competitor_stores(
    product_id: int,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Triggers autonomous cross-store discovery for this product across competitor retailers.
    Finds authentic live matches on Amazon US, Amazon IN, Walmart, Flipkart, Nike, etc.
    """
    from app.services.cross_store_discovery import auto_discover_competitors_for_product
    new_listings = await auto_discover_competitors_for_product(db, product_id)

    return {
        "status": "success",
        "product_id": product_id,
        "discovered_count": len(new_listings),
        "new_listings": new_listings
    }


@router.delete("/{product_id}")
async def delete_product(
    product_id: int,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Permanently deletes a tracked product and its associated listings, price histories, reviews, and alerts.
    """
    from app.models.alert import PriceAlert, WatchlistItem
    from app.models.review import Review
    from app.models.price_history import PriceHistory
    from app.models.store_product import StoreProduct

    stmt_p = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.price_histories),
        selectinload(Product.listings).selectinload(StoreProduct.reviews)
    ).where(Product.id == product_id)

    res = await db.execute(stmt_p)
    product = res.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Delete alerts and watchlist items for this product
    stmt_alerts = select(PriceAlert).where(PriceAlert.product_id == product_id)
    alerts = (await db.execute(stmt_alerts)).scalars().all()
    for a in alerts:
        await db.delete(a)

    stmt_watchlist = select(WatchlistItem).where(WatchlistItem.product_id == product_id)
    watchlist_items = (await db.execute(stmt_watchlist)).scalars().all()
    for w in watchlist_items:
        await db.delete(w)

    # Delete store listings and their histories/reviews
    for listing in product.listings:
        for history in listing.price_histories:
            await db.delete(history)
        for review in listing.reviews:
            await db.delete(review)
        await db.delete(listing)

    # Delete canonical product
    await db.delete(product)
    await db.commit()

    invalidate_products_cache()
    logger.info(f"Successfully deleted product #{product_id} ('{product.title}')")
    return {
        "status": "success",
        "message": f"Successfully removed product '{product.title}'",
        "product_id": product_id
    }


@router.post("/scrape")
async def scrape_product_by_url(
    req: AddProductByUrlSchema,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    On-demand scrape and ingestion of a product by URL.
    Enforces honest error reporting: if blocked or unextractable, returns explicit error.
    """
    url = req.url.strip()
    if not url.startswith("http"):
        raise HTTPException(status_code=400, detail="Invalid URL protocol. Must be HTTP/HTTPS.")

    try:
        product, listing, layer_used = await ProductIngestionService.ingest_url(db, url)
    except ValueError as e:
        raise HTTPException(
            status_code=422,
            detail=f"{str(e)} (Zero-Fabrication Policy: No synthetic placeholder created)."
        )

    invalidate_products_cache()

    return {
        "status": "success",
        "product_id": product.id,
        "listing_id": listing.id,
        "title": product.title,
        "price": listing.current_price,
        "currency": listing.currency,
        "image_url": product.image_url,
        "in_stock": listing.in_stock,
        "data_source": listing.data_source.value,
        "layer_used": layer_used
    }



@router.post("/bulk-import")
async def bulk_import_urls(
    req: BulkImportRequestSchema,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Bulk imports product URLs.
    CRITICAL INVARIANT: Fails honestly for blocked URLs.
    Never fabricates dummy $299.99 products or stock photos.
    """
    successful = 0
    failed = 0
    results = []

    cascade = ScraperCascade()

    for url in req.urls:
        url_clean = url.strip()
        if not url_clean.startswith("http"):
            failed += 1
            results.append({"url": url_clean, "status": "failed", "reason": "Invalid URL protocol"})
            continue

        try:
            product, listing, layer_used = await ProductIngestionService.ingest_url(db, url_clean)
            successful += 1
            results.append({
                "url": url_clean,
                "status": "success",
                "product_id": product.id,
                "price": listing.current_price,
                "currency": listing.currency
            })
        except Exception as e:
            failed += 1
            results.append({"url": url_clean, "status": "failed", "reason": str(e)})

    invalidate_products_cache()

    return {
        "total_requested": len(req.urls),
        "successful": successful,
        "failed": failed,
        "details": results
    }
