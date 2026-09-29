import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import String, Float, Integer, Text, Boolean, DateTime, ForeignKey, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, utc_now


class ProductGroup(Base, TimestampMixin):
    """
    Represents a custom project bundle or smart collection of products
    (e.g., 'Gaming PC Build 2026', 'Home Office Setup', 'Running Gear').
    """
    __tablename__ = "product_groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    icon: Mapped[str] = mapped_column(String(50), default="📦", nullable=False)
    color: Mapped[str] = mapped_column(String(50), default="#10b981", nullable=False)
    target_budget: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_smart: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    smart_filter: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True
    )

    # Relationships
    items: Mapped[List["ProductGroupItem"]] = relationship(
        "ProductGroupItem",
        back_populates="group",
        cascade="all, delete-orphan",
        order_by="ProductGroupItem.added_at.desc()"
    )
    user: Mapped[Optional["User"]] = relationship("User")


class ProductGroupItem(Base):
    """
    Join table linking Products to a ProductGroup with quantity and custom user notes.
    """
    __tablename__ = "product_group_items"
    __table_args__ = (
        UniqueConstraint("group_id", "product_id", name="uq_group_product"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("product_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )

    # Relationships
    group: Mapped["ProductGroup"] = relationship("ProductGroup", back_populates="items")
    product: Mapped["Product"] = relationship("Product")


@event.listens_for(ProductGroup, "init")
def _init_group_slug(target, args, kwargs):
    if "name" in kwargs and "slug" not in kwargs:
        base_slug = re.sub(r"[^\w\s-]", "", kwargs["name"]).strip().lower()
        base_slug = re.sub(r"[-\s]+", "-", base_slug)
        if not base_slug:
            base_slug = "group"
        target.slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
