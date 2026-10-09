import time
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


from app.core.database import get_db
from app.core.datetime_utils import format_utc_iso
from app.core.rate_limit import limiter
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.scrape_attempt import ScrapeAttempt
from app.models.enums import StoreStatus, StoreTier, CountryCode

router = APIRouter(prefix="/stores", tags=["Stores"])

# High-Speed In-Memory Cache for Store Registry (Sub-millisecond retrieval)
_STORE_CACHE: Dict[str, Any] = {}
_STORE_CACHE_TTL = 30.0  # 30 seconds


def invalidate_stores_cache():
    global _STORE_CACHE
    _STORE_CACHE.clear()


@router.get("/")
@limiter.limit("60/minute")
async def list_stores(
    request: Request,
    country: Optional[str] = Query(None, description="Filter by Country Code (US, IN)"),
    status: Optional[str] = Query(None, description="Filter by Status (supported, experimental, unverified)"),
    test_status: Optional[str] = Query(None, description="Filter by test status (all, passed, failed)"),
    db: AsyncSession = Depends(get_db)
):
    cache_key = f"stores_{country}_{status}_{test_status}"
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
        c_up = country.upper()
        if c_up in ("US", "IN"):
            stmt = stmt.where(Store.country == c_up)
        elif c_up in ("UK", "GB"):
            stmt = stmt.where(
                (Store.country == "UK")
                | (Store.domain.like("%.uk"))
                | (Store.domain.like("%.co.uk"))
                | (Store.domain.in_(["argos.co.uk", "currys.co.uk", "asda.com", "boots.com", "tessuti.co.uk", "overclockers.co.uk", "screwfix.com", "ao.com", "jdsports.co.uk"]))
            )
        elif c_up == "DE":
            stmt = stmt.where(
                (Store.country == "DE")
                | (Store.domain.like("%.de"))
                | (Store.domain.in_(["mediamarkt.de", "saturn.de", "otto.de", "zalando.de", "kaufland.de", "lidl.de", "conrad.de", "cyberport.de", "alternate.de", "mindfactory.de"]))
            )
        elif c_up == "JP":
            stmt = stmt.where(
                (Store.country == "JP")
                | (Store.domain.like("%.jp"))
                | (Store.domain.like("%.co.jp"))
                | (Store.domain.in_(["rakuten.co.jp", "yodobashi.com", "biccamera.com", "dmm.com"]))
            )
        elif c_up == "CA":
            stmt = stmt.where(
                (Store.country == "CA")
                | (Store.domain.like("%.ca"))
                | (Store.domain.in_(["bestbuy.ca", "costco.ca", "walmart.ca", "canadiantire.ca", "thebay.com"]))
            )
        elif c_up == "AU":
            stmt = stmt.where(
                (Store.country == "AU")
                | (Store.domain.like("%.au"))
                | (Store.domain.like("%.com.au"))
                | (Store.domain.in_(["jbhifi.com.au", "harveynorman.com.au", "kogan.com/au", "officeworks.com.au", "bws.com.au", "myer.com.au"]))
            )
        else:
            stmt = stmt.where(Store.country == c_up)

    if status and status != "ALL":
        stmt = stmt.where(Store.status == status.lower())

    res = await db.execute(stmt)
    rows = res.all()

    # Query latest scrape attempts for each store
    latest_attempts_stmt = (
        select(
            ScrapeAttempt.store_id,
            ScrapeAttempt.success,
            ScrapeAttempt.error_category,
            ScrapeAttempt.error_message,
            ScrapeAttempt.layer_used,
            ScrapeAttempt.duration_ms,
            ScrapeAttempt.attempted_at,
        )
        .where(
            ScrapeAttempt.id.in_(
                select(func.max(ScrapeAttempt.id)).group_by(ScrapeAttempt.store_id)
            )
        )
    )
    attempts_res = await db.execute(latest_attempts_stmt)
    attempts_map = {
        row[0]: {
            "last_test_success": row[1],
            "last_test_error_category": row[2],
            "last_test_failure_reason": row[3],
            "last_test_layer": row[4],
            "last_duration_ms": row[5],
            "last_tested_at": format_utc_iso(row[6]) if row[6] else None,
        }
        for row in attempts_res.all()
    }

    output = []
    for r in rows:
        store_id = r[0]
        attempt = attempts_map.get(store_id, {})
        has_test = "last_test_success" in attempt

        # Apply test_status filter if requested
        if test_status and test_status.lower() != "all":
            if test_status.lower() == "passed" and attempt.get("last_test_success") is not True:
                continue
            if test_status.lower() == "failed" and attempt.get("last_test_success") is not False:
                continue

        output.append({
            "id": store_id,
            "name": r[1],
            "domain": r[2],
            "slug": r[3],
            "country": r[4].value if hasattr(r[4], "value") else str(r[4]),
            "tier": r[5].value if hasattr(r[5], "value") else str(r[5]),
            "status": r[6].value if hasattr(r[6], "value") else str(r[6]),
            "verified_product_count": r[7],
            "total_listings": r[8] or 0,
            "active_listings": int(r[9] or 0),
            "last_test_success": attempt.get("last_test_success"),
            "last_test_error_category": attempt.get("last_test_error_category"),
            "last_test_failure_reason": attempt.get("last_test_failure_reason"),
            "last_test_layer": attempt.get("last_test_layer"),
            "last_duration_ms": attempt.get("last_duration_ms"),
            "last_tested_at": attempt.get("last_tested_at"),
        })

    passed_count = sum(1 for s in output if s.get("last_test_success") is True)
    failed_count = sum(1 for s in output if s.get("last_test_success") is False)
    untested_count = sum(1 for s in output if s.get("last_test_success") is None)

    response_data = {
        "stores": output,
        "total_count": len(output),
        "summary": {
            "total": len(output),
            "passed": passed_count,
            "failed": failed_count,
            "untested": untested_count,
            "pass_rate_pct": round((passed_count / max(1, passed_count + failed_count)) * 100, 1) if (passed_count + failed_count) > 0 else 0.0
        }
    }
    _STORE_CACHE[cache_key] = {"data": response_data, "timestamp": now}
    return response_data


@router.get("/{store_id}")
@limiter.limit("60/minute")
async def get_store_detail(request: Request, store_id: int, db: AsyncSession = Depends(get_db)):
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
