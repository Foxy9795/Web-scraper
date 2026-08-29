from typing import List, Optional
from datetime import datetime, timezone
from sqlalchemy import String, Float, Boolean, Integer, DateTime, ForeignKey, UniqueConstraint, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, utc_now
from app.models.enums import DataSource


class StoreListing(Base):
    """
    StoreListing represents a single retailer listing for a Product.
    Includes scraped title pre-normalization, confidence_score, and data provenance.
    """
    __tablename__ = "store_listings"
    __table_args__ = (
        UniqueConstraint("product_id", "store_domain", name="uq_product_store_domain"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    store_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("stores.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    store_domain: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Raw scraped title
    price: Mapped[float] = mapped_column(Float, nullable=False)
    original_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # MRP / Was-Price
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    data_source: Mapped[DataSource] = mapped_column(
        SQLEnum(DataSource),
        default=DataSource.SCRAPED_LIVE,
        nullable=False
    )
    scrape_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False
    )
    resolution_layer: Mapped[str] = mapped_column(
        String(50),
        default="layer1_httpx",
        nullable=False
    )
    confidence_score: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        nullable=False
    )

    # Relationships
    product: Mapped["Product"] = relationship("Product", back_populates="listings")
    store: Mapped[Optional["Store"]] = relationship("Store", back_populates="listings", lazy="selectin")
    price_histories: Mapped[List["PriceHistory"]] = relationship(
        "PriceHistory",
        back_populates="listing",
        cascade="all, delete-orphan",
        order_by="PriceHistory.recorded_at.asc()",
        lazy="selectin"
    )
    reviews: Mapped[List["Review"]] = relationship(
        "Review",
        back_populates="listing",
        cascade="all, delete-orphan",
        lazy="selectin"
    )

    @property
    def current_price(self) -> float:
        return self.price

    @current_price.setter
    def current_price(self, val: float):
        self.price = val

    @property
    def last_scraped_at(self) -> datetime:
        return self.scraped_at
