from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Float, String, Text, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class Review(Base):
    """
    Review represents a real customer review scraped directly from the store page.
    Directly connected to a StoreProduct listing.
    """
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    store_product_id: Mapped[int] = mapped_column(ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False, index=True)
    
    author: Mapped[str] = mapped_column(String(255), default="Verified Buyer", nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    verified_purchase: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    review_date: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    scraped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    # Relationships
    store_product: Mapped["StoreProduct"] = relationship("StoreProduct", back_populates="reviews")
