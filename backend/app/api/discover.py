from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.store_product import StoreProduct
from app.models.user import User
from app.services.arrivals_sweep import sweep_status, top_feed

import logging
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/discover", tags=["Discover"])


@router.get("/new-arrivals")
@limiter.limit("30/minute")
async def get_new_arrivals(
    request: Request,
    limit: int = Query(6, ge=1, le=24),
    interests: str = Query("", description="Comma-separated category ids the person chose; their products come first and more are shown"),
    seen: List[str] = Query(default=[], description="Product links the caller already shows, so the next call returns different products"),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    The six best products that stores published or discounted and that are NOT tracked yet, from the always-on sweep of all registered stores' own catalogs
    (`services/arrivals_sweep.py`): a real discount against the store's list price, a drop against the price seen before, scarcity (options already sold out)
    and freshness decide the order. Prices are the store's own, in its own currency. Everything swept is saved, tracked or not.
    """
    tracked = {row[0] for row in (await db.execute(select(StoreProduct.url))).all() if row[0]}
    wanted = [x for x in interests.split(",") if x.strip()]
    # New arrivals = what the sweep found most recently (newest first), only in the kinds the person chose; with none chosen, every kind
    import asyncio
    items = await asyncio.to_thread(top_feed, tracked, limit, wanted, True, True)      # sorting and classifying thousands of saved items stays off the event loop
    from app.services.arrivals_categories import CATEGORIES
    try:
        from app.services.image_warmup import warm_feed_urls
        from app.api.integrations import _spawn_background
        _spawn_background(warm_feed_urls([i.get("image_url") for i in items if i.get("image_url")]))      # the pictures are fetched once in the background: the cards fill in at once next time
    except Exception:
        logger.debug("feed picture warm-up not started", exc_info=True)
    return {"items": items, "count": len(items), "sweep": sweep_status(), "categories": [{"id": i, "label": l} for i, l in CATEGORIES]}
