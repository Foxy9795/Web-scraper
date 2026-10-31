import time
from datetime import timezone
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
from app.services.discount_authenticity import analyze_discount_authenticity
from app.services.cross_store_arbitrage import detect_cross_store_arbitrage
from app.services.price_forecast import calculate_price_forecast
from app.services.variant_matrix import compute_variant_matrix
from app.services.price_velocity import analyze_price_movement

router = APIRouter(prefix="/intelligence", tags=["intelligence"])

# Thread-safe Bounded TTL In-Memory Cache (500 max items, 180s TTL)
_INTELLIGENCE_CACHE: Dict[Tuple[int, str], Tuple[float, Dict[str, Any]]] = {}
_MAX_CACHE_SIZE = 500
_CACHE_TTL_SECONDS = 180.0


def summarize_history(histories) -> Dict[str, Any]:
    """Real counts for one listing: stored price changes, total checks (rows plus unchanged re-reads), and the span in days."""
    rows = [h for h in trusted_histories(list(histories or [])) if getattr(h, "recorded_at", None)]
    if not rows:
        return {"price_changes": 0, "checks": 0, "span_days": 0.0, "label": None}

    def utc(dt):
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

    start = min(utc(h.recorded_at) for h in rows)
    end = max(utc(getattr(h, "confirmed_until", None) or h.recorded_at) for h in rows)
    checks = sum(1 + int(getattr(h, "confirm_count", 0) or 0) for h in rows)
    days = round((end - start).total_seconds() / 86400, 1)
    changes = max(len(rows) - 1, 0)      # the first row is the starting price, not a change
    d = int(round(days))
    label = f"{changes} price change{'' if changes == 1 else 's'}, checked {checks} time{'' if checks == 1 else 's'} over {d} day{'' if d == 1 else 's'}"
    return {"price_changes": changes, "checks": checks, "span_days": days, "label": label}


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
    # Analyses (deal check, price movement, lowest recorded) are worked out from verified readings only: a price that only a third-party reader or a search card
    # reported, and the history points a third-party reader produced, are left out (set_committed_value: this read-only view is never written back).
    from sqlalchemy.orm.attributes import set_committed_value
    verified = [l for l in product.listings if l.price_source not in ("THIRD_PARTY_READER", "SEARCH_CARD")]
    # A store whose stock data disagrees is left out while another store can be analysed; when it is the only one, its (verified) price is still analysed.
    kept = [l for l in verified if getattr(l, "availability_detail", None) != "conflicting"] or verified
    for l in kept:
        set_committed_value(l, "price_histories", [h for h in l.price_histories if getattr(h, "scrape_layer", None) != "L5_EDGE_READER"])
    set_committed_value(product, "listings", kept)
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
    listings = getattr(product, "listings", []) or []
    # A store that says it cannot sell the item right now is not "the current price": it only counts when no store can sell it.
    any_purchasable = any(sp.current_price and sp.current_price > 0 and getattr(sp, "in_stock", None) is not False for sp in listings)
    for sp in listings:
        if sp.current_price and sp.current_price > 0:
            priced += 1
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if converted is None:
                continue        # no exchange rate: this listing cannot be compared with the others (it is reported as unconverted)
            if getattr(sp, "in_stock", None) is False or getattr(sp, "condition", None) in ("used", "refurbished"):
                continue        # an unavailable store, or a used copy: not the price of the product has no price to quote: neither as current nor in the lows
            if getattr(sp, "price_source", None) in ("SEARCH_CARD", "THIRD_PARTY_READER") or (getattr(sp, "scrape_error", None) or "").strip():
                continue        # a price only a search card showed, or whose latest read failed, is not evidence for a buy call (same rule as the page's cheapest row)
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
        "lowest_price": min(readings + ([best] if best > 0 else [])) if (readings or best > 0) else None,      # the price now is itself a reading: the "lowest" can never be above it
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
    Returns the intelligence that is computed from real recorded data only:
    - Deal dossier, price movement and price forecast (from the product's own scraped history)
    - Fake-discount check (list price vs the recorded history)
    - Cross-store price gaps and the variant matrix (from scraped listings)
    Modelled or unverifiable features (geo-arbitrage, resale curves, price-match policies, ghost pricing, spec scoring, review drift)
    were removed: they produced figures the scrapers never saw.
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

    product_listings = getattr(product, "listings", []) or []
    # A listing that cannot be bought (out of stock, "available soon") is not the best price while another one can.
    any_purchasable = any(sp.current_price and sp.current_price > 0 and sp.in_stock is not False for sp in product_listings)
    best_listing_histories: list = []

    for sp in product_listings:
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if converted is None:
                continue        # no exchange rate: listed under `unconverted_listings` with its native price instead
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

            if any_purchasable and sp.in_stock is False:
                continue
            if best_price_user_curr == 0.0 or converted < best_price_user_curr:
                best_listing_histories = list(sp.price_histories or [])
                best_price_user_curr = converted
                best_original_price_user_curr = convert_currency(sp.original_price, sp.currency, user_curr) if sp.original_price else None
                best_listing_url = sp.url
                best_store_name = store_name

    if best_price_user_curr == 0.0:
        # Never analyse an invented price: with no scraped listing there is nothing to report.
        raise HTTPException(status_code=409, detail="No priced listing yet; intelligence needs at least one scraped price.")

    # 6. Fake Discount & Coupon Stacking Radar
    discount_auth_data = analyze_discount_authenticity(
        current_price=best_price_user_curr,
        original_price=best_original_price_user_curr,
        currency=user_curr,
        price_histories=best_listing_histories,
        store_name=best_store_name,
        pdp_url=best_listing_url,
        target_currency=user_curr
    )

    # 9. Statistical Price Trend Forecasting & Buy/Wait Recommendation
    forecast_data = calculate_price_forecast(
        current_price=best_price_user_curr,
        currency=user_curr,
        price_histories=best_listing_histories,
        target_currency=user_curr
    )

    # The reading count shown in the UI is real: stored rows are price changes, confirmations are unchanged re-reads of the best listing.
    history_summary = summarize_history(best_listing_histories)
    discount_auth_data = {**discount_auth_data, "history_summary": history_summary}
    forecast_data = {**forecast_data, "history_summary": history_summary}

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

    # 12. Price movement (of the listing that holds the best price, never pooled across stores: a cheaper store is not a price drop): speed, volatility and unusual-price score, each only when the recorded history supports it
    movement_points = [(h.recorded_at, p)
                       for h in trusted_histories(best_listing_histories) if h.price and getattr(h, "recorded_at", None)
                       for p in [convert_currency(h.price, getattr(h, "currency", user_curr) or user_curr, user_curr)] if p is not None]
    price_movement = analyze_price_movement(movement_points, best_price_user_curr)

    response_payload = {
        "product_id": product.id,
        "product_title": product.title,
        "currency": user_curr,
        "requested_currency": requested_curr,
        "currency_note": currency_note,
        "unconverted_listings": unconverted_listings,
        "discount_authenticity": discount_auth_data,
        "cross_store_arbitrage": arbitrage_data,
        "price_forecast": forecast_data,
        "variant_matrix": variant_matrix_data,
        "price_movement": price_movement,
        "history_summary": history_summary,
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
    user_curr, _note = _analysis_currency(product, user_curr)    # the listings' own currency when none has a rate to the requested one

    best_price = 0.0
    best_histories: list = []
    for sp in (product.listings or []):
        if sp.current_price and sp.current_price > 0:
            converted = convert_currency(sp.current_price, sp.currency, user_curr)
            if converted is None:
                continue
            if getattr(sp, "in_stock", None) is False or getattr(sp, "condition", None) in ("used", "refurbished"):
                continue        # unavailable or used: not the price of the product
            if best_price == 0.0 or converted < best_price:
                best_price = converted
                best_histories = list(sp.price_histories or [])     # the cheapest listing's own history: pooling stores would read a cheaper store as a price drop

    if not best_price:
        raise HTTPException(status_code=409, detail="No priced listing yet; a forecast needs at least one scraped price.")
    return calculate_price_forecast(
        current_price=best_price,
        currency=user_curr,
        price_histories=best_histories,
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


