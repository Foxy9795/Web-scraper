from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.auth import get_current_user_id
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.user import User
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.currency import convert_currency, format_price
import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/search", tags=["search"])


class ProductSummaryOut(BaseModel):
    id: int
    canonical_name: str
    category: Optional[str] = None
    brand: Optional[str] = None
    image_url: Optional[str] = None
    created_at: Optional[datetime] = None
    stores_count: int = 0
    best_price: Optional[float] = None
    currency: str = "USD"
    formatted_best_price: Optional[str] = None
    converted_best_price: Optional[float] = None
    converted_formatted: Optional[str] = None
    preferred_currency: str = "USD"
    deal_rating: Optional[str] = None
    discount_percent: float = 0.0
    is_all_time_low: bool = False


async def _get_user_preferred_currency(user_id: Optional[int], db: AsyncSession) -> str:
    if user_id:
        try:
            u = await db.get(User, user_id)
            if u and getattr(u, "preferred_currency", None):
                return u.preferred_currency
        except Exception:
            logger.debug("search._get_user_preferred_currency: ignored error", exc_info=True)
    return "USD"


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
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    )

    if q and q.strip():
        search_term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.title.ilike(search_term),
                Product.category.ilike(search_term),
                Product.brand.ilike(search_term),
                Product.gtin.ilike(search_term)
            )
        )

    if category and category.strip() and category.lower() != "all":
        stmt = stmt.where(Product.category.ilike(f"%{category.strip()}%"))

    products = (await db.execute(stmt)).scalars().all()
    results: List[ProductSummaryOut] = []

    for p in products:
        all_listings = p.listings or []
        if in_stock_only:
            all_listings = [l for l in all_listings if l.in_stock]

        priced = [l for l in all_listings if l.current_price and l.current_price > 0]
        if not priced:
            continue

        # "Best price" = the cheapest listing AFTER converting to one currency (INR 4,999 is not cheaper than USD 60), preferring new
        # condition, and reported in that listing's own currency (the old code took min() of raw numbers and labelled it with listing #1's currency).
        pool = [l for l in priced if (l.condition or "new") == "new"] or priced
        # A listing whose currency has no exchange rate cannot be ranked against the others (an unknown code used to count as 1.0 USD).
        ranked = [(usd, l) for l in pool for usd in [convert_currency(l.current_price, l.currency or "USD", "USD")] if usd is not None]
        if ranked:
            best_price_usd, best_listing = min(ranked, key=lambda t: t[0])
        else:
            # Nothing converts: the cheapest of the listings quoted in the first listing's currency, by their own prices, with no USD figure.
            first_curr = pool[0].currency or "USD"
            best_listing = min((l for l in pool if (l.currency or "USD") == first_curr), key=lambda l: l.current_price)
            best_price_usd = None
        best_price = best_listing.current_price
        base_curr = best_listing.currency or "USD"

        # Apply price filters (converted to USD for fair comparison); a price that cannot be converted cannot be shown to satisfy a USD filter
        if (min_price is not None or max_price is not None) and best_price_usd is None:
            continue
        if min_price is not None and best_price_usd < min_price:
            continue
        if max_price is not None and best_price_usd > max_price:
            continue

        all_histories = []
        for l in p.listings or []:
            if (l.currency or "USD") == base_curr:        # histories of other currencies would mix INR and USD in one low/high
                all_histories.extend(l.price_histories or [])

        metrics = compute_listing_deal_metrics(
            current_price=best_price,
            original_price=None,
            currency=base_curr,
            price_histories=all_histories
        )

        conv_best = convert_currency(best_price, base_curr, pref_curr)

        results.append(ProductSummaryOut(
            id=p.id,
            canonical_name=p.title,
            category=p.category,
            brand=p.brand,
            image_url=p.image_url,
            created_at=p.created_at,
            stores_count=len(p.listings or []),
            best_price=best_price,
            currency=base_curr,
            formatted_best_price=format_price(best_price, base_curr),
            converted_best_price=conv_best,
            # no exchange rate to the preferred currency: the text shows the listing's own price in its own currency (it carries its symbol)
            converted_formatted=format_price(conv_best, pref_curr) if conv_best is not None else format_price(best_price, base_curr),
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
        results.sort(key=lambda x: x.created_at or datetime.min, reverse=True)

    return results
