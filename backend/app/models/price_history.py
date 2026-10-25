from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Float, Integer, String, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import DataSource


class PriceHistory(Base):
    """
    PriceHistory represents an immutable point-in-time price record.
    Carries data_source provenance and optional sale_event annotations (Diwali, Black Friday, etc.).
    """
    __tablename__ = "price_histories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    store_product_id: Mapped[int] = mapped_column(ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False, index=True)
    
    price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    
    data_source: Mapped[DataSource] = mapped_column(
        SQLEnum(DataSource),
        default=DataSource.SCRAPED_LIVE,
        nullable=False,
        index=True
    )
    scrape_layer: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    sale_event: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # e.g., 'Diwali Mega Sale', 'Black Friday 2026'
    
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True
    )

    # Unchanged re-reads do not add rows: they extend the last row. `confirmed_until` is the newest time the store still showed this
    # price; `confirm_count` is how many later reads agreed with it (NULL/0 for rows written before this existed).
    confirmed_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confirm_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=0)

    def __init__(self, **kwargs):
        if "store_price_id" in kwargs and "store_product_id" not in kwargs:
            kwargs["store_product_id"] = kwargs.pop("store_price_id")
        super().__init__(**kwargs)

    @property
    def store_price_id(self) -> int:
        return self.store_product_id

    @store_price_id.setter
    def store_price_id(self, value: int):
        self.store_product_id = value

    # Relationships
    store_product: Mapped["StoreProduct"] = relationship("StoreProduct", back_populates="price_histories")

