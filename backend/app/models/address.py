from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class Address(Base):
    """A place the user may want things delivered to. Personal data: it is only ever read for its owner and never written to a log."""
    __tablename__ = "addresses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(60), nullable=False)            # "Home", "Office", "Mum's house"
    recipient: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    line1: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    line2: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str] = mapped_column(String(16), nullable=False)      # PIN / ZIP / postcode
    country: Mapped[str] = mapped_column(String(2), nullable=False)           # ISO 3166-1 alpha-2
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ShippingProfile(Base):
    """A way of getting a product to an address that costs extra: a package forwarder (MyUS, Shipito...), a courier, a friend who brings it.
    Every figure on it is entered by the user from the service's own published rates; PriceHound never looks up or guesses a quote."""
    __tablename__ = "shipping_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="forwarder", nullable=False)     # forwarder | courier | other
    rates_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)           # the service's own published rate page (https)
    ship_from_country: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)     # stores in this country can use the profile (a US forwarder: US)
    ship_to_country: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    fee_flat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)               # per package
    fee_per_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fee_percent_of_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)    # handling / duty percentage the user enters
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
