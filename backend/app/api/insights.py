"""Insights computed from stored data only (see services/insights.py), the price-match dossier export, and the archive backup controls. No store is contacted."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.review import Review
from app.models.store_product import StoreProduct
from app.models.user import User
from app.services import archive_backup, insights, price_match_dossier
from app.services.currency import convert_currency

router = APIRouter(prefix="/insights", tags=["Insights"])


async def _load(db: AsyncSession, product_id: int) -> Product:
    product = (await db.execute(select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def _store_name(listing: StoreProduct) -> str:
    return listing.store.name if getattr(listing, "store", None) else "Store"


@router.get("/product/{product_id}")
@limiter.limit("60/minute")
async def product_insights(request: Request, product_id: int, currency: str = Query("USD"), db: AsyncSession = Depends(get_db), _current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    """Volume tiers, coupon-adjusted prices, review trend and unit costs of one product, from what is stored."""
    product = await _load(db, product_id)
    cur = currency.upper()
    tiers, effective, unit = [], [], []
    for l in product.listings:
        t = insights.volume_tiers_of(l)
        if t:
            for row in t["tiers"]:
                row["unit_price_converted"] = convert_currency(row["unit_price"], l.currency or "USD", cur) if l.currency else None
            tiers.append({"store": _store_name(l), "url": l.url, "currency": l.currency, **t})
        e = insights.effective_price_of(l)
        if e:
            e["listed_price_converted"] = convert_currency(e["listed_price"], l.currency or "USD", cur)
            e["effective_price_converted"] = convert_currency(e["effective_price"], l.currency or "USD", cur)
            effective.append({"store": _store_name(l), "url": l.url, **e})
    best = min((l for l in product.listings if l.current_price and l.current_price > 0 and l.in_stock is not False), key=lambda l: convert_currency(l.current_price, l.currency or "USD", cur) or 1e18, default=None)
    if best is not None:
        best_price = convert_currency(best.current_price, best.currency or "USD", cur)
        unit = insights.unit_costs(product.title, best_price, cur) if best_price else []
    listing_ids = [l.id for l in product.listings]
    rows = []
    if listing_ids:
        rows = (await db.execute(select(Review).where(Review.store_product_id.in_(listing_ids)))).scalars().all()
    trend = insights.review_trend([{"rating": r.rating, "review_date": r.review_date} for r in rows])
    return {
        "product_id": product.id, "currency": cur,
        "volume_tiers": tiers,
        "effective_prices": effective,
        "review_trend": trend,
        "unit_costs": {"store": _store_name(best), "items": unit} if best is not None and unit else None,
    }


@router.get("/product/{product_id}/price-match")
@limiter.limit("30/minute")
async def price_match(request: Request, product_id: int, currency: str = Query("USD"), format: str = Query("json", pattern="^(json|markdown)$"), db: AsyncSession = Depends(get_db), _current_user: User = Depends(get_current_user)):
    """The evidence for a support price-match claim from stored listings. `format=markdown` returns a downloadable text file."""
    product = await _load(db, product_id)
    dossier = price_match_dossier.build_dossier(product, list(product.listings), currency)
    if format == "markdown":
        return PlainTextResponse(price_match_dossier.to_markdown(dossier), media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="price-match-{product.id}.md"'})
    return dossier


@router.get("/backups")
async def list_archive_backups(_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {"enabled": settings.ENABLE_ARCHIVE_BACKUP, "keep": settings.ARCHIVE_BACKUP_KEEP, "interval_hours": settings.ARCHIVE_BACKUP_INTERVAL_HOURS,
            "backups": archive_backup.list_backups()}


@router.post("/backups/run")
@limiter.limit("6/hour")
async def run_archive_backup(request: Request, force: bool = Query(False), _user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return await archive_backup.run_backup_async(keep=settings.ARCHIVE_BACKUP_KEEP, force=force)
