from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.store_product import StoreProduct
from app.models.user import User
from app.services.new_arrivals import new_arrivals

router = APIRouter(prefix="/discover", tags=["Discover"])


@router.get("/new-arrivals")
@limiter.limit("30/minute")
async def get_new_arrivals(
    request: Request,
    limit: int = Query(6, ge=1, le=20),
    seen: List[str] = Query(default=[], description="Product links the caller already shows, so the next call returns different products"),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Products published in the last three weeks on stores' own catalogs that are NOT tracked yet. Each item's price, currency and stock come from the
    store's own product endpoint (nothing is modelled); an item whose price the store will not state is left out. `published_at` is the store's date.
    """
    tracked = {row[0] for row in (await db.execute(select(StoreProduct.url))).all() if row[0]}
    items = await new_arrivals(tracked, set(seen[:200]), limit)
    return {"items": items, "count": len(items)}
