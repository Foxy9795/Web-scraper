from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Float, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class PriceAlert(Base, TimestampMixin):
    __tablename__ = "price_alerts"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_user_product_alert"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    
    target_price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    alert_type: Mapped[str] = mapped_column(String(32), default="TARGET_PRICE", nullable=False)
    threshold_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notify_on_restock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    def __init__(self, **kwargs):
        if "active" in kwargs and "is_active" not in kwargs:
            kwargs["is_active"] = kwargs.pop("active")
        super().__init__(**kwargs)

    @property
    def active(self) -> bool:
        return self.is_active

    @active.setter
    def active(self, val: bool):
        self.is_active = val

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="alerts")
    product: Mapped["Product"] = relationship("Product", back_populates="alerts")



class WatchlistItem(Base, TimestampMixin):
    __tablename__ = "watchlist_items"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_user_product_watchlist"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="watchlist_items")
    product: Mapped["Product"] = relationship("Product", back_populates="watchlist_items")
