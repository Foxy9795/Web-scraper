import time
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.datetime_utils import format_utc_iso
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.enums import StoreStatus, StoreTier, CountryCode

router = APIRouter(prefix="/stores", tags=["Stores"])

# High-Speed In-Memory Cache for Store Registry (Sub-millisecond retrieval)
_STORE_CACHE: Dict[str, Any] = {}
_STORE_CACHE_TTL = 30.0  # 30 seconds


def invalidate_stores_cache():
    global _STORE_CACHE
    _STORE_CACHE.clear()


@router.get("/")
async def list_stores(
    country: Optional[str] = Query(None, description="Filter by Country Code (US, IN)"),
    status: Optional[str] = Query(None, description="Filter by Status (supported, experimental, unverified)"),
    db: AsyncSession = Depends(get_db)
):
    cache_key = f"stores_{country}_{status}"
    now = time.time()

    if cache_key in _STORE_CACHE:
        entry = _STORE_CACHE[cache_key]
        if now - entry["timestamp"] < _STORE_CACHE_TTL:
            return entry["data"]

    # Single-pass aggregated query without loading thousands of child objects into Python memory
    stmt = (
        select(
            Store.id,
            Store.name,
            Store.domain,
            Store.slug,
            Store.country,
            Store.tier,
            Store.status,
            Store.verified_product_count,
            func.count(StoreProduct.id).label("total_listings"),
            func.sum(
                case(
                    ((StoreProduct.current_price > 0) & (StoreProduct.in_stock == True), 1),
                    else_=0
                )
            ).label("active_listings")
        )
        .outerjoin(StoreProduct, Store.id == StoreProduct.store_id)
        .group_by(Store.id)
    )

    if country and country != "ALL":
        stmt = stmt.where(Store.country == country.upper())

    if status and status != "ALL":
        stmt = stmt.where(Store.status == status.lower())

    res = await db.execute(stmt)
    rows = res.all()

    output = []
    for r in rows:
        output.append({
            "id": r[0],
            "name": r[1],
            "domain": r[2],
            "slug": r[3],
            "country": r[4].value if hasattr(r[4], "value") else str(r[4]),
            "tier": r[5].value if hasattr(r[5], "value") else str(r[5]),
            "status": r[6].value if hasattr(r[6], "value") else str(r[6]),
            "verified_product_count": r[7],
            "total_listings": r[8] or 0,
            "active_listings": int(r[9] or 0)
        })

    response_data = {"stores": output, "total_count": len(output)}
    _STORE_CACHE[cache_key] = {"data": response_data, "timestamp": now}
    return response_data


@router.get("/{store_id}")
async def get_store_detail(store_id: int, db: AsyncSession = Depends(get_db)):
    stmt = select(Store).options(
        selectinload(Store.listings).selectinload(StoreProduct.product)
    ).where(Store.id == store_id)

    res = await db.execute(stmt)
    store = res.scalar_one_or_none()

    if not store:
        raise HTTPException(status_code=404, detail="Store not found")

    listings_out = []
    for l in store.listings:
        listings_out.append({
            "id": l.id,
            "product_id": l.product_id,
            "product_title": l.product.title if l.product else "Item",
            "url": l.url,
            "current_price": l.current_price,
            "currency": l.currency,
            "in_stock": l.in_stock,
            "data_source": l.data_source.value,
            "last_scraped_at": format_utc_iso(l.last_scraped_at)
        })

    return {
        "id": store.id,
        "name": store.name,
        "domain": store.domain,
        "slug": store.slug,
        "country": store.country.value,
        "tier": store.tier.value,
        "status": store.status.value,
        "verified_product_count": store.verified_product_count,
        "listings": listings_out
    }
