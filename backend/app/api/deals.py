from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.currency import convert_currency

router = APIRouter(prefix="/deals", tags=["Deals"])


@router.get("/")
@router.get("/feed")
async def get_best_deals_right_now(

    category: Optional[str] = Query(None, description="Filter deals by category"),
    currency: str = Query("USD", description="Target currency"),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns authentic, real-world deals calculated exclusively from stored PriceHistory
    and real StoreProduct rows. Zero hardcoded lists.
    """
    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store),
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    )

    if category and category != "All":
        stmt = stmt.where(Product.category.ilike(category.strip()))

    res = await db.execute(stmt)
    products = res.scalars().all()

    deals = []
    for p in products:
        valid_listings = [l for l in p.listings if l.current_price and l.current_price > 0 and l.in_stock]
        for l in valid_listings:
            metrics = compute_listing_deal_metrics(
                l.current_price,
                l.original_price,
                l.currency,
                l.price_histories,
                target_currency=currency
            )

            # Only include if there is a genuine deal (discount >= 5% or lowest in 90 days)
            if metrics["is_lowest_in_90_days"] or metrics["discount_percent"] >= 5.0 or metrics["is_all_time_low"]:
                deals.append({
                    "product_id": p.id,
                    "product_title": p.title,
                    "image_url": p.image_url,
                    "category": p.category,
                    "store_name": l.store.name if l.store else "Store",
                    "store_domain": l.store.domain if l.store else "",
                    "url": l.url,
                    "native_price": l.current_price,
                    "native_currency": l.currency,
                    "converted_price": metrics["target_currency_price"],
                    "display_currency": currency,
                    "discount_percent": metrics["discount_percent"],
                    "is_lowest_in_90_days": metrics["is_lowest_in_90_days"],
                    "is_all_time_low": metrics["is_all_time_low"],
                    "deal_rating": metrics["deal_rating"],
                    "data_source": l.data_source.value
                })

    # Sort deals by discount percentage and deal rating
    deals.sort(key=lambda d: (d["is_all_time_low"], d["is_lowest_in_90_days"], d["discount_percent"]), reverse=True)

    return {
        "deals": deals[:limit],
        "total_deals_found": len(deals),
        "currency": currency
    }
