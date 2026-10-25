from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now

LEGS = ("store_to_dest", "store_to_forwarder", "forwarder_fee", "intl_leg", "duties")
BASES = ("STORE_CART_QUOTE", "STORE_PAGE_STATED", "POLICY_TABLE", "RATE_CARD", "USER_ENTERED", "NOT_STATED")


class DeliveryQuote(Base):
    """One leg of getting one store listing to one destination: what it costs (or why that is not stated), and how we know.
    `basis` says where the number came from (STORE_CART_QUOTE | STORE_PAGE_STATED | POLICY_TABLE | RATE_CARD | USER_ENTERED | NOT_STATED); a NOT_STATED row has
    amount NULL and the reason in inputs_json["reason"]. Mirrored into the archive (stores/<domain>/delivery.json, key "quotes")."""
    __tablename__ = "delivery_quotes"
    __table_args__ = (Index("ix_delivery_quote_lookup", "store_product_id", "dest_key", "leg"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    store_product_id: Mapped[int] = mapped_column(ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False, index=True)
    dest_key: Mapped[str] = mapped_column(String(40), nullable=False)        # "IN-500032": where the leg ends (the user's PIN, or a forwarder's warehouse)
    leg: Mapped[str] = mapped_column(String(24), nullable=False)             # store_to_dest | store_to_forwarder | forwarder_fee | intl_leg | duties
    provider: Mapped[str] = mapped_column(String(80), nullable=False, default="")   # "shopify cart", a forwarder / courier name, "India customs table"
    amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    min_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ships: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)    # False = the source said it does not ship / serve this destination
    basis: Mapped[str] = mapped_column(String(24), nullable=False)
    inputs_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # what the number was computed from (weight, rate card + capture date, reason when NOT_STATED...)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductWeight(Base):
    """The automatically extracted parcel weight of a product (services/weight.py). One row per product; the archive's weight.json holds the same with every candidate."""
    __tablename__ = "product_weights"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    weight_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    weight_kind: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)     # package | item | unknown
    dims_cm_json: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)    # [L, W, H]
    source: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="not_stated")   # ok | conflicting | not_stated
    spread_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
