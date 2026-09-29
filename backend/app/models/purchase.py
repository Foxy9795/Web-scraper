from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Float, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, utc_now


class UserPurchase(Base, TimestampMixin):
    __tablename__ = "user_purchases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    store_product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("store_products.id", ondelete="SET NULL"), nullable=True)
    store_name: Mapped[str] = mapped_column(String(100), default="Retailer", nullable=False)
    purchase_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
    store_product: Mapped[Optional["StoreProduct"]] = relationship("StoreProduct", foreign_keys=[store_product_id])
