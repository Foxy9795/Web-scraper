from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class StockEvent(Base):
    """A change in whether a listing could be bought, as a scrape or the extension saw it. The price chart cuts a store's line while it is unavailable
    and marks the change; no price is recorded for an unavailable period (there was none to read)."""
    __tablename__ = "stock_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    store_product_id: Mapped[int] = mapped_column(ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False, index=True)
    in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False)
    stock_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
