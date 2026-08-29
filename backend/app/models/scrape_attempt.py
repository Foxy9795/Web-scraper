from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Float, Boolean, Integer, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class ScrapeAttempt(Base, TimestampMixin):
    """
    Forensic log of every scraping execution attempt across all stores and layers.
    Provides complete visibility into successes, failures, and anti-bot challenge rates.
    """
    __tablename__ = "scrape_attempts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    store_product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("store_products.id", ondelete="CASCADE"), nullable=True, index=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    layer_used: Mapped[str] = mapped_column(String(50), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    error_category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    
    winning_selector: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    html_snapshot: Mapped[Optional[str]] = mapped_column(String(4000), nullable=True)
    extracted_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)

    # Relationships
    store: Mapped["Store"] = relationship("Store", foreign_keys=[store_id])
    store_product: Mapped[Optional["StoreProduct"]] = relationship("StoreProduct", foreign_keys=[store_product_id])
