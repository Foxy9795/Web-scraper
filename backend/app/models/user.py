from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Boolean, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    notification_channel: Mapped[Optional[str]] = mapped_column(String(50), default="email", nullable=True)
    telegram_chat_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    webhook_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    interests: Mapped[Optional[str]] = mapped_column(Text, nullable=True)      # JSON list of New arrivals category ids; None = never asked
    digest_frequency: Mapped[str] = mapped_column(String(20), default="instant", nullable=False)
    api_key: Mapped[Optional[str]] = mapped_column(String(128), unique=True, index=True, nullable=True)
    api_key_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    wishlist_share_token: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True, nullable=True)
    wishlist_is_shared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    alerts: Mapped[List["PriceAlert"]] = relationship("PriceAlert", back_populates="user", cascade="all, delete-orphan")
    watchlist_items: Mapped[List["WatchlistItem"]] = relationship("WatchlistItem", back_populates="user", cascade="all, delete-orphan")
    wishlists: Mapped[List["Wishlist"]] = relationship("Wishlist", back_populates="user", cascade="all, delete-orphan")

