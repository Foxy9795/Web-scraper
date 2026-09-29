from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Float, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, utc_now


class PendingDigestNotification(Base):
    __tablename__ = "pending_digest_notifications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    product_title: Mapped[str] = mapped_column(String(300), nullable=False)
    old_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    new_price: Mapped[float] = mapped_column(Float, nullable=False)
    target_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    store_name: Mapped[str] = mapped_column(String(100), default="Store", nullable=False)
    url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), default="price_drop", nullable=False)  # "price_drop", "restock", "spec_deal"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
