from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.store_product import StoreProduct
from app.models.user import User
from app.services import arrivals_sweep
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


class VerifyArrivalRequest(BaseModel):
    url: str


@router.post("/new-arrivals/refresh")
@limiter.limit("10/minute")
async def refresh_new_arrivals(
    request: Request,
    limit: int = Query(6, ge=1, le=24),
    interests: str = Query(""),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Triggers an on-demand catalog sweep tick and returns the updated New Arrivals feed."""
    import asyncio
    try:
        await asyncio.wait_for(arrivals_sweep.sweep_tick(), timeout=20.0)
    except Exception:
        logger.debug("on-demand arrivals tick timed out or failed", exc_info=True)
    tracked = {row[0] for row in (await db.execute(select(StoreProduct.url))).all() if row[0]}
    wanted = [x for x in interests.split(",") if x.strip()]
    items = await asyncio.to_thread(top_feed, tracked, limit, wanted, True, True)
    from app.services.arrivals_categories import CATEGORIES
    return {"items": items, "count": len(items), "sweep": sweep_status(), "categories": [{"id": i, "label": l} for i, l in CATEGORIES]}


@router.post("/new-arrivals/verify")
@limiter.limit("20/minute")
async def verify_new_arrival_price(
    request: Request,
    body: VerifyArrivalRequest,
    _current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Re-verifies a single New Arrivals item's live price and stock status from the store."""
    from datetime import datetime, timezone
    from app.services.image_resolver import is_safe_url_host_async
    from app.scraper.platform_apis import PlatformApis
    from app.scraper.cascade import ScraperCascade

    target_url = (body.url or "").strip()
    if not await is_safe_url_host_async(target_url):
        raise HTTPException(status_code=400, detail="Invalid or non-routable product URL")

    scraped = await PlatformApis.try_resolve(target_url)
    if scraped is None or not scraped.price or scraped.price <= 0:
        scraped, _layer = await ScraperCascade().scrape(target_url)

    if scraped is None or not scraped.price or scraped.price <= 0:
        return {"url": target_url, "verified": False}

    now_iso = datetime.now(timezone.utc).isoformat()
    state = arrivals_sweep._load()
    entry = state["items"].get(target_url)
    if isinstance(entry, dict):
        history = entry.get("history") or []
        if not history or history[-1][1] != scraped.price:
            history.append([now_iso, scraped.price])
        entry["price"] = scraped.price
        entry["original_price"] = scraped.original_price
        if scraped.currency:
            entry["currency"] = scraped.currency
        if scraped.in_stock_known:
            entry["in_stock"] = scraped.in_stock
        entry["last_seen"] = now_iso
        entry["history"] = history[-30:]
        import asyncio
        await asyncio.to_thread(arrivals_sweep._save, __import__("json").dumps(state))

    return {
        "url": target_url,
        "verified": True,
        "price": scraped.price,
        "original_price": scraped.original_price,
        "currency": scraped.currency,
        "in_stock": scraped.in_stock if scraped.in_stock_known else None,
        "last_seen": now_iso,
    }
