"""One rule for storing a price reading, shared by the scheduler and the "Re-scrape now" path.

A new PriceHistory row is written only when the price, the currency or the stock state changed, or when 24 hours have passed since the last row.
Otherwise the last row is extended (`confirmed_until`, `confirm_count`), so the history stays a list of changes while the UI can still say
"checked M times over D days".
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import DataSource
from app.models.price_history import PriceHistory

RECORD_EVERY = timedelta(hours=24)
PRICE_EPSILON = 0.001


def _utc(dt: Optional[datetime]) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def needs_new_row(last: Optional[PriceHistory], price: float, currency: str, stock_changed: bool, now: datetime) -> bool:
    if last is None or stock_changed:
        return True
    if abs(float(price) - float(last.price or 0)) > PRICE_EPSILON:
        return True
    if (last.currency or "").upper() != (currency or "").upper():
        return True
    return (now - _utc(last.recorded_at)) >= RECORD_EVERY


async def record_price_reading(
    db: AsyncSession,
    store_product_id: int,
    price: float,
    currency: Optional[str],
    *,
    data_source: DataSource = DataSource.SCRAPED_LIVE,
    scrape_layer: Optional[str] = None,
    stock_changed: bool = False,
    now: Optional[datetime] = None,
) -> Optional[PriceHistory]:
    """Returns the PriceHistory row that now represents this reading (new, or the extended last one); None when there is no usable price."""
    if not price or price <= 0:
        return None
    now = now or datetime.now(timezone.utc)
    currency = (currency or "USD")
    last = (await db.execute(
        select(PriceHistory)
        .where(PriceHistory.store_product_id == store_product_id, PriceHistory.data_source != DataSource.FLAGGED_ANOMALY)
        .order_by(PriceHistory.recorded_at.desc(), PriceHistory.id.desc())
        .limit(1)
    )).scalar_one_or_none()
    if needs_new_row(last, price, currency, stock_changed, now):
        row = PriceHistory(
            store_product_id=store_product_id,
            price=price,
            currency=currency,
            data_source=data_source,
            scrape_layer=scrape_layer,
            recorded_at=now,
            confirmed_until=now,
            confirm_count=0,
        )
        db.add(row)
        return row
    last.confirmed_until = now
    last.confirm_count = (last.confirm_count or 0) + 1
    return last
