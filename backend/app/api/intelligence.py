import time
from typing import Optional, Dict, Any, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.user import User
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.currency import convert_currency, display_currency_for
from app.services.price_sanity import trusted_histories
from app.services.ghost_pricing import analyze_ghost_pricing
from app.services.price_match import generate_price_match_dossier
from app.services.geo_arbitrage import calculate_geo_arbitrage, unavailable_geo_arbitrage
from app.services.spec_intelligence import extract_spec_intelligence
from app.services.depreciation import calculate_tco_and_depreciation
from app.services.discount_authenticity import analyze_discount_authenticity
from app.services.sentiment_drift import analyze_review_sentiment_drift
from app.services.cross_store_arbitrage import detect_cross_store_arbitrage
from app.services.price_forecast import calculate_price_forecast
from app.services.variant_matrix import compute_variant_matrix
from app.services.ai_studio import google_ai_studio
from app.services.price_velocity import analyze_price_movement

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


def _analysis_currency(product: Product, requested: str) -> Tuple[str, Optional[str]]:
    """
    (currency to run the analysis in, note for the response). The requested currency when at least one priced listing converts to it;
    otherwise the listings' own currency, so a product whose prices have no exchange rate (e.g. RUB viewed in USD) is analysed in its
    native amounts under their true label instead of at an invented rate.
    """
    priced = [sp for sp in (getattr(product, "listings", []) or []) if sp.current_price and sp.current_price > 0]
    used, is_requested = display_currency_for([sp.currency for sp in priced], requested)
    if is_requested:
        return used, None
    return used, f"No exchange rate between {used} and {requested}: the figures are in {used} (the store's own currency), not converted."


def _unconverted_listings(product: Product, user_curr: str) -> list:
    """Priced listings that cannot be expressed in `user_curr` (no exchange rate), as native prices in their own currency."""
    out = []
    for sp in getattr(product, "listings", []) or []:
        if sp.current_price and sp.current_price > 0 and convert_currency(sp.current_price, sp.currency, user_curr) is None:
            out.append({
                "store_name": sp.store.name if sp.store else "Retailer",
                "store_domain": sp.store.domain if sp.store else "",
                "native_price": sp.current_price,
                "native_currency": sp.currency,
                "url": sp.url,
                "in_stock": sp.in_stock,
            })
    return out


def _deal_facts(product: Product, user_curr: str) -> Dict[str, Any]:
    """The inputs of the deal dossier, all in the display currency (a store's list price is converted like its current price)."""
    best, best_original, priced, histories = 0.0, None, 0, []
    for sp in getattr(product, "listings", []) or []:
        if sp.current_price and sp.current_price > 0:
            priced += 1
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if converted is None:
                continue        # no exchange rate: this listing cannot be compared with the others (it is reported as unconverted)
            histories.extend(sp.price_histories or [])
            if best == 0.0 or converted < best:
                best = converted
                best_original = convert_currency(sp.original_price, sp.currency, user_curr) if sp.original_price else None
    trusted = [h for h in trusted_histories(histories) if h.price]
    readings = [r for r in (convert_currency(h.price, getattr(h, "currency", user_curr) or user_curr, user_curr) for h in trusted) if r is not None]
    stamps = [h.recorded_at.replace(tzinfo=None) for h in trusted if getattr(h, "recorded_at", None)]
    span_days = (max(stamps) - min(stamps)).total_seconds() / 86400 if len(stamps) > 1 else 0.0
    return {
        "title": product.title,
        "current_price": best,
        "original_price": best_original,
        "lowest_price": min(readings) if readings else None,
        "highest_price": max(readings) if readings else None,
        "store_count": priced or 1,
        "currency": user_curr,
        "rating": getattr(product, "rating", None),
        "review_count": getattr(product, "review_count", None),
        "history_points": len(readings),
        "history_days": round(span_days, 1),
    }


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
    requested_curr = (currency or "USD").upper().strip()
    user_curr = requested_curr
    cache_key = (product_id, requested_curr)
    now = time.time()

    # Check cache
    if cache_key in _INTELLIGENCE_CACHE:
        cached_time, cached_val = _INTELLIGENCE_CACHE[cache_key]
        if now - cached_time < _CACHE_TTL_SECONDS:
            return cached_val

    product = await _get_product_with_listings(product_id, db)
    # Every figure below is in `user_curr`: the requested currency, or - when no listing has an exchange rate to it - the listings' own currency.
    user_curr, currency_note = _analysis_currency(product, requested_curr)
    unconverted_listings = _unconverted_listings(product, user_curr)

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
            if converted is None:
                continue        # no exchange rate: listed under `unconverted_listings` with its native price instead
            usd_p = convert_currency(sp.current_price, sp.currency, "USD")      # None when the currency has no rate to USD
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
                best_original_price_user_curr = convert_currency(sp.original_price, sp.currency, user_curr) if sp.original_price else None
                base_price_usd = usd_p
                best_listing_url = sp.url
                best_store_name = store_name

    if best_price_user_curr == 0.0:
        # Never analyse an invented price: with no scraped listing there is nothing to report.
        raise HTTPException(status_code=409, detail="No priced listing yet; intelligence needs at least one scraped price.")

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
    if base_price_usd:
        geo_arbitrage_data = calculate_geo_arbitrage(
            product_title=product.title,
            base_price_usd=base_price_usd,
            user_currency=user_curr,
            category=product.category or ""
        )
    else:
        # The model works from the USD price; with no exchange rate to USD there is no honest base to model from.
        geo_arbitrage_data = unavailable_geo_arbitrage(user_curr, "Not modelled: there is no exchange rate from this product's currency to USD.")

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
    rated = [(sp.rating, sp.review_count or 0) for sp in product_listings if getattr(sp, "rating", None)]
    total_reviews = sum(rc for _, rc in rated)
    real_rating = (
        sum(r * (rc or 1) for r, rc in rated) / sum((rc or 1) for _, rc in rated) if rated else None
    )
    sentiment_drift_data = analyze_review_sentiment_drift(
        product_title=product.title,
        overall_rating=real_rating,
        review_count=total_reviews,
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

    # 11. Deal dossier: built-in rules, or a cached Gemini answer if the user already asked for one. This page view never calls Gemini.
    facts = _deal_facts(product, user_curr)
    ai_dossier = google_ai_studio.cached_or_heuristic(**facts)

    # 12. Price movement: speed, volatility and unusual-price score, each only when the recorded history supports it
    movement_points = [(h.recorded_at, p)
                       for h in trusted_histories(all_price_histories) if h.price and getattr(h, "recorded_at", None)
                       for p in [convert_currency(h.price, getattr(h, "currency", user_curr) or user_curr, user_curr)] if p is not None]
    price_movement = analyze_price_movement(movement_points, best_price_user_curr)

    response_payload = {
        "product_id": product.id,
        "product_title": product.title,
        "currency": user_curr,
        "requested_currency": requested_curr,
        "currency_note": currency_note,
        "unconverted_listings": unconverted_listings,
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
        "ai_dossier": ai_dossier,
        "price_movement": price_movement,
    }

    # Bounded cache write with LRU eviction
    if len(_INTELLIGENCE_CACHE) >= _MAX_CACHE_SIZE:
        oldest_key = min(_INTELLIGENCE_CACHE.keys(), key=lambda k: _INTELLIGENCE_CACHE[k][0])
        _INTELLIGENCE_CACHE.pop(oldest_key, None)

    _INTELLIGENCE_CACHE[cache_key] = (now, response_payload)

    return response_payload


@router.post("/{product_id}/ai-dossier")
@limiter.limit("10/minute")
async def ask_gemini_for_dossier(
    request: Request,
    product_id: int,
    currency: Optional[str] = Query(None, description="Preferred display currency"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),  # spends Gemini quota: never anonymous (guest only in development)
) -> Dict[str, Any]:
    """
    The ONLY place the product page's dossier calls Gemini, and only when the user presses "Ask Gemini". Cached per question, capped per day,
    cheap model (see services/gemini_budget.py). Sends the product title and its prices to Google.
    """
    if not google_ai_studio.is_configured():
        raise HTTPException(status_code=409, detail="Gemini is not set up: add GEMINI_API_KEY to backend/.env (ENABLE_GEMINI must not be false).")
    requested_curr = (currency or "USD").upper().strip()
    product = await _get_product_with_listings(product_id, db)
    user_curr, _note = _analysis_currency(product, requested_curr)
    facts = _deal_facts(product, user_curr)
    if facts["current_price"] <= 0:
        raise HTTPException(status_code=409, detail="No priced listing yet; there is nothing to analyse.")
    result = await google_ai_studio.analyze_deal(use_ai=True, **facts)
    _INTELLIGENCE_CACHE.pop((product_id, requested_curr), None)   # let the next suite load pick up the cached answer
    return result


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
    user_curr, _note = _analysis_currency(product, user_curr)    # the listings' own currency when none has a rate to the requested one

    best_price = 0.0
    all_histories = []
    for sp in (product.listings or []):
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if converted is None:
                continue
            if best_price == 0.0 or converted < best_price:
                best_price = converted
            if sp.price_histories:
                all_histories.extend(sp.price_histories)

    if not best_price:
        raise HTTPException(status_code=409, detail="No priced listing yet; a forecast needs at least one scraped price.")
    return calculate_price_forecast(
        current_price=best_price,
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
    user_curr, _note = _analysis_currency(product, user_curr)

    listings_data = []
    for sp in (product.listings or []):
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if converted is None:
                continue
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


