from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.currency import convert_currency
from app.scraper.search_scrapers import discover_cross_store_listings

router = APIRouter(prefix="/compare", tags=["Comparison"])


@router.get("/discover")
@limiter.limit("30/minute")
async def live_cross_store_search(
    request: Request,
    q: str = Query(..., min_length=2, description="Product search term (e.g. Nike Vomero 18, Sony WH-1000XM5)"),
    currency: str = Query("USD", description="Target normalized currency")
):
    """
    Executes live cross-store discovery across Amazon US, Amazon IN, Walmart, Flipkart, Nike,
    and returns genuine competitor prices normalized to the requested currency.
    """
    candidates = await discover_cross_store_listings(query=q, min_similarity=0.35)

    normalized_results = []
    for item in candidates:
        price = item.get("price", 0.0)
        curr = item.get("currency", "USD")
        norm_price = convert_currency(price, curr, currency) if price > 0 else None

        normalized_results.append({
            "title": item.get("title", ""),
            "store_name": item.get("store_name", ""),
            "domain": item.get("domain", ""),
            "native_price": price,
            "native_currency": curr,
            "converted_price": norm_price,
            "display_currency": currency,
            "url": item.get("url", ""),
            "image_url": item.get("image_url", None),
            "similarity_score": item.get("similarity_score", 0.0),
        })

    return {
        "query": q,
        "results_count": len(normalized_results),
        "currency": currency,
        "results": normalized_results
    }


@router.get("/")
@limiter.limit("60/minute")
async def compare_products(
    request: Request,
    ids: str = Query(..., description="Comma-separated product IDs to compare (e.g. 1,2,3)"),
    currency: str = Query("USD", description="Target comparison currency"),
    db: AsyncSession = Depends(get_db)
):
    try:
        id_list = [int(i.strip()) for i in ids.split(",") if i.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid product ID list format")

    if len(id_list) < 2 or len(id_list) > 4:
        raise HTTPException(status_code=400, detail="Comparison requires between 2 and 4 product IDs.")

    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Product.id.in_(id_list))

    res = await db.execute(stmt)
    products = res.scalars().all()

    comparison_out = []
    for p in products:
        listings_out = []
        best_price = None
        for l in p.listings:
            norm_price = convert_currency(l.current_price, l.currency, currency) if l.current_price else None
            if l.in_stock is False or (l.condition or "new") in ("used", "refurbished"):
                norm_price_for_best = None      # unavailable or used: not the product's price
            else:
                norm_price_for_best = norm_price
            if norm_price_for_best and (best_price is None or norm_price_for_best < best_price):
                best_price = norm_price_for_best

            listings_out.append({
                "store_name": l.store.name if l.store else "Store",
                "store_tier": l.store.tier.value if l.store else "tier_b",
                "native_price": l.current_price,
                "native_currency": l.currency,
                "converted_price": norm_price,
                "in_stock": l.in_stock,
                "url": l.url,
                "data_source": l.data_source.value
            })

        comparison_out.append({
            "id": p.id,
            "title": p.title,
            "brand": p.brand,
            "category": p.category,
            "image_url": p.image_url,
            "best_price": best_price,
            "display_currency": currency,
            "listings": listings_out
        })

    return {"comparison": comparison_out, "currency": currency}
