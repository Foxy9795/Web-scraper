from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_current_user_id
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct as StoreListing
from app.api.products import ProductSummaryOut, _get_user_preferred_currency
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.currency import currency_service, format_price

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=List[ProductSummaryOut])
@limiter.limit("60/minute")
async def search_products(
    request: Request,
    q: str = Query("", description="Search query keywords"),
    category: Optional[str] = Query(None, description="Category filter"),
    min_price: Optional[float] = Query(None, description="Minimum price filter"),
    max_price: Optional[float] = Query(None, description="Maximum price filter"),
    in_stock_only: Optional[bool] = Query(False, description="Filter for in-stock products only"),
    sort: Optional[str] = Query("newest", description="Sort by: newest, price_asc, price_desc, discount"),
    db: AsyncSession = Depends(get_db),
    user_id: Optional[int] = Depends(get_current_user_id)
):
    """
    Search catalog with multi-field filtering, rate limiting, and currency normalization.
    """
    pref_curr = await _get_user_preferred_currency(user_id, db)

    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreListing.price_histories)
    )

    if q and q.strip():
        search_term = f"%{q.strip()}%"
        stmt = stmt.where(
            Product.canonical_name.ilike(search_term) |
            Product.category.ilike(search_term) |
            Product.brand.ilike(search_term) |
            Product.gtin.ilike(search_term)
        )

    if category and category.strip() and category.lower() != "all":
        stmt = stmt.where(Product.category.ilike(f"%{category.strip()}%"))

    products = (await db.execute(stmt)).scalars().all()
    results: List[ProductSummaryOut] = []

    for p in products:
        all_listings = p.listings
        if in_stock_only:
            all_listings = [l for l in all_listings if l.in_stock]

        all_prices = [l.price for l in all_listings if l.price > 0]
        if not all_prices:
            continue

        best_price = min(all_prices)
        base_curr = all_listings[0].currency if all_listings else "USD"

        # Apply price filters (converted to USD for fair comparison)
        best_price_usd = currency_service.convert(best_price, base_curr, "USD")
        if min_price is not None and best_price_usd < min_price:
            continue
        if max_price is not None and best_price_usd > max_price:
            continue

        all_histories = []
        for l in p.listings:
            all_histories.extend(l.price_histories)

        metrics = compute_listing_deal_metrics(
            current_price=best_price,
            original_price=None,
            currency=base_curr,
            price_histories=all_histories
        )

        conv_best = currency_service.convert(best_price, base_curr, pref_curr)

        results.append(ProductSummaryOut(
            id=p.id,
            canonical_name=p.canonical_name,
            category=p.category,
            brand=p.brand,
            image_url=p.image_url,
            created_at=p.created_at,
            stores_count=len(p.listings),
            best_price=best_price,
            currency=base_curr,
            formatted_best_price=format_price(best_price, base_curr),
            converted_best_price=conv_best,
            converted_formatted=format_price(conv_best, pref_curr),
            preferred_currency=pref_curr,
            deal_rating=metrics["deal_rating"],
            discount_percent=metrics["discount_percent"],
            is_all_time_low=metrics["is_all_time_low"]
        ))

    # Apply sorting
    if sort == "price_asc":
        results.sort(key=lambda x: (x.converted_best_price or float("inf")))
    elif sort == "price_desc":
        results.sort(key=lambda x: (x.converted_best_price or 0.0), reverse=True)
    elif sort == "discount":
        results.sort(key=lambda x: x.discount_percent, reverse=True)
    else:  # newest
        results.sort(key=lambda x: x.created_at, reverse=True)

    return results
