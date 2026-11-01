"""Records a change of availability for a listing (stock_events). Called wherever a scrape or the extension states whether the item can be bought."""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.stock_event import StockEvent


async def note_stock(db: AsyncSession, store_product_id: int, in_stock: Optional[bool], stock_status: Optional[str] = None) -> bool:
    """Adds an event when availability changed since the last event (or when the first thing known about the listing is that it is unavailable).
    `in_stock` None means the page said nothing: nothing is recorded. Returns True when an event was added; the caller commits."""
    if in_stock is None or store_product_id is None:
        return False
    latest = (await db.execute(
        select(StockEvent).where(StockEvent.store_product_id == store_product_id).order_by(StockEvent.recorded_at.desc(), StockEvent.id.desc(), StockEvent.id.desc()).limit(1)
    )).scalars().first()
    if latest is None and in_stock:
        return False
    if latest is not None and latest.in_stock == in_stock and (in_stock or latest.stock_status == stock_status):
        return False
    db.add(StockEvent(store_product_id=store_product_id, in_stock=bool(in_stock), stock_status=(stock_status or None), recorded_at=datetime.now(timezone.utc)))
    return True
