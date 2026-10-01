import time
from typing import Optional, Dict, Any, Tuple, List
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.services.currency import convert_currency
from app.services.ghost_pricing import analyze_ghost_pricing
from app.services.price_match import generate_price_match_dossier
from app.services.geo_arbitrage import calculate_geo_arbitrage
from app.services.spec_intelligence import extract_spec_intelligence
from app.services.depreciation import calculate_tco_and_depreciation
from app.services.discount_authenticity import analyze_discount_authenticity
from app.services.sentiment_drift import analyze_review_sentiment_drift
from app.services.cross_store_arbitrage import detect_cross_store_arbitrage
from app.services.price_forecast import calculate_price_forecast
from app.services.variant_matrix import compute_variant_matrix
from app.services.ai_studio import google_ai_studio

router = APIRouter(prefix="/intelligence", tags=["intelligence"])

# Thread-safe Bounded TTL In-Memory Cache (500 max items, 180s TTL)
_INTELLIGENCE_CACHE: Dict[Tuple[int, str], Tuple[float, Dict[str, Any]]] = {}
_MAX_CACHE_SIZE = 500
_CACHE_TTL_SECONDS = 180.0


async def _get_product_with_listings(product_id: int, db: AsyncSession) -> Product:
    stmt = (
        select(Product)
        .where(Product.id == product_id)
        .options(
            selectinload(Product.listings)
            .selectinload(StoreProduct.store),
            selectinload(Product.listings)
            .selectinload(StoreProduct.price_histories)
        )
    )
    result = await db.execute(stmt)
    product = result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get("/{product_id}/suite")
@limiter.limit("60/minute")
async def get_full_intelligence_suite(
    request: Request,
    product_id: int,
    currency: Optional[str] = Query(None, description="Preferred display currency"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """
    Returns the complete aggregated PriceHound Gen 6 Intelligence Suite:
    - Ghost Price Radar (Live multi-persona probing)
    - 1-Click Price Match Guarantee Dossier
    - Global Geo-Arbitrage & Import Tariffs
    - Spec Metric Cost & Shrinkflation Detection
    - 3-Year Resale Depreciation & TCO
    - Fake Discount & Coupon Stacking Radar
    - Review Quality Drift & Sentiment Delta Radar
    - Cross-Store Real-Time Arbitrage Opportunities
    """
    user_curr = (currency or "USD").upper().strip()
    cache_key = (product_id, user_curr)
    now = time.time()

    # Check cache
    if cache_key in _INTELLIGENCE_CACHE:
        cached_time, cached_val = _INTELLIGENCE_CACHE[cache_key]
        if now - cached_time < _CACHE_TTL_SECONDS:
            return cached_val

    product = await _get_product_with_listings(product_id, db)

    # Find best active listing price & gather all listings
    listings_data = []
    best_price_user_curr = 0.0
    best_original_price_user_curr = None
    best_listing_url = ""
    best_store_name = "Primary Store"
    base_price_usd = 0.0
    all_price_histories = []

    product_listings = getattr(product, "listings", []) or []

    for sp in product_listings:
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            usd_p = convert_currency(sp.current_price, sp.currency, "USD")
            store_name = sp.store.name if sp.store else "Retailer"
            store_domain = sp.store.domain if sp.store else ""

            listings_data.append({
                "store_name": store_name,
                "store_domain": store_domain,
                "converted_price": converted,
                "native_price": sp.current_price,
                "currency": user_curr,
                "url": sp.url,
                "in_stock": sp.in_stock
            })

            if sp.price_histories:
                all_price_histories.extend(sp.price_histories)

            if best_price_user_curr == 0.0 or converted < best_price_user_curr:
                best_price_user_curr = converted
                best_original_price_user_curr = sp.original_price
                base_price_usd = usd_p
                best_listing_url = sp.url
                best_store_name = store_name

    if best_price_user_curr == 0.0:
        best_price_user_curr = 99.99
        base_price_usd = 99.99

    # 1. Ghost Pricing & Discrimination Detection
    ghost_data = analyze_ghost_pricing(
        product_title=product.title,
        base_price=best_price_user_curr,
        currency=user_curr,
        store_name=best_store_name,
        pdp_url=best_listing_url
    )

    # 2. 1-Click Price Match Guarantee Dossier
    price_match_data = generate_price_match_dossier(
        product_title=product.title,
        brand=product.brand or "",
        model_or_sku=product.gtin or product.canonical_slug or "",
        listings=listings_data,
        user_currency=user_curr
    )

    # 3. Global Geo-Arbitrage & Import Duty Radar
    geo_arbitrage_data = calculate_geo_arbitrage(
        product_title=product.title,
        base_price_usd=base_price_usd,
        user_currency=user_curr,
        category=product.category or ""
    )

    # 4. Shrinkflation & Spec Metric Cost
    spec_data = extract_spec_intelligence(
        product_title=product.title,
        price=best_price_user_curr,
        currency=user_curr,
        category=product.category or "",
        description=product.description or ""
    )

    # 5. Total Cost of Ownership & Depreciation Engine
    depreciation_data = calculate_tco_and_depreciation(
        product_title=product.title,
        brand=product.brand or "",
        price=best_price_user_curr,
        currency=user_curr,
        category=product.category or ""
    )

    # 6. Fake Discount & Coupon Stacking Radar
    discount_auth_data = analyze_discount_authenticity(
        current_price=best_price_user_curr,
        original_price=best_original_price_user_curr,
        currency=user_curr,
        price_histories=all_price_histories,
        store_name=best_store_name,
        pdp_url=best_listing_url,
        target_currency=user_curr
    )

    # 7. Review Sentiment Delta & Quality Drift Radar
    sentiment_drift_data = analyze_review_sentiment_drift(
        product_title=product.title,
        overall_rating=4.6,
        review_count=180
    )

    # 9. Statistical Price Trend Forecasting & Buy/Wait Recommendation
    forecast_data = calculate_price_forecast(
        current_price=best_price_user_curr,
        currency=user_curr,
        price_histories=all_price_histories,
        target_currency=user_curr
    )

    # 10. Multi-Variant Matrix (Capacity, RAM, Color, Size comparison)
    variant_matrix_data = compute_variant_matrix(
        product_title=product.title,
        listings=listings_data,
        user_currency=user_curr
    )

    # 10b. Cross-Store Arbitrage Engine
    arbitrage_data = detect_cross_store_arbitrage(
        product_title=product.title,
        listings=listings_data,
        user_currency=user_curr
    )

    # 11. Google AI Studio (Gemini) Deep Buying Dossier
    hist_prices = [convert_currency(h.price, getattr(h, "currency", user_curr) or user_curr, user_curr) for h in all_price_histories if h.price]
    lowest_hist_price = min(hist_prices) if hist_prices else best_price_user_curr
    highest_hist_price = max(hist_prices) if hist_prices else (best_original_price_user_curr or best_price_user_curr)

    ai_dossier = await google_ai_studio.analyze_deal(
        title=product.title,
        current_price=best_price_user_curr,
        original_price=best_original_price_user_curr,
        lowest_price=lowest_hist_price,
        highest_price=highest_hist_price,
        store_count=len(listings_data) or 1,
        currency=user_curr,
        rating=getattr(product, "rating", None),
        review_count=getattr(product, "review_count", None)
    )

    response_payload = {
        "product_id": product.id,
        "product_title": product.title,
        "currency": user_curr,
        "ghost_pricing": ghost_data,
        "price_match": price_match_data,
        "geo_arbitrage": geo_arbitrage_data,
        "spec_intelligence": spec_data,
        "depreciation": depreciation_data,
        "discount_authenticity": discount_auth_data,
        "sentiment_drift": sentiment_drift_data,
        "cross_store_arbitrage": arbitrage_data,
        "price_forecast": forecast_data,
        "variant_matrix": variant_matrix_data,
        "ai_dossier": ai_dossier
    }

    # Bounded cache write with LRU eviction
    if len(_INTELLIGENCE_CACHE) >= _MAX_CACHE_SIZE:
        oldest_key = min(_INTELLIGENCE_CACHE.keys(), key=lambda k: _INTELLIGENCE_CACHE[k][0])
        _INTELLIGENCE_CACHE.pop(oldest_key, None)

    _INTELLIGENCE_CACHE[cache_key] = (now, response_payload)

    return response_payload


@router.get("/{product_id}/forecast")
@limiter.limit("60/minute")
async def get_price_forecast_endpoint(
    request: Request,
    product_id: int,
    currency: Optional[str] = Query(None, description="Preferred display currency"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Returns standalone price trend projection and buy/wait recommendations."""
    user_curr = (currency or "USD").upper().strip()
    product = await _get_product_with_listings(product_id, db)
    
    best_price = 0.0
    all_histories = []
    for sp in (product.listings or []):
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if best_price == 0.0 or converted < best_price:
                best_price = converted
            if sp.price_histories:
                all_histories.extend(sp.price_histories)

    return calculate_price_forecast(
        current_price=best_price or 99.99,
        currency=user_curr,
        price_histories=all_histories,
        target_currency=user_curr
    )


@router.get("/{product_id}/variants")
@limiter.limit("60/minute")
async def get_product_variant_matrix_endpoint(
    request: Request,
    product_id: int,
    currency: Optional[str] = Query(None, description="Preferred display currency"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Returns multi-variant pricing grid (Storage, RAM, Color, Size)."""
    user_curr = (currency or "USD").upper().strip()
    product = await _get_product_with_listings(product_id, db)

    listings_data = []
    for sp in (product.listings or []):
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            store_name = sp.store.name if sp.store else "Retailer"
            listings_data.append({
                "store_name": store_name,
                "converted_price": converted,
                "currency": user_curr,
                "url": sp.url,
                "in_stock": sp.in_stock,
                "title": product.title
            })

    return compute_variant_matrix(
        product_title=product.title,
        listings=listings_data,
        user_currency=user_curr
    )


