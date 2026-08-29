from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import String, Float, Boolean, Integer, DateTime, ForeignKey, UniqueConstraint, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin
from app.models.enums import DataSource


class StoreProduct(Base, TimestampMixin):
    """
    StoreProduct represents a retailer-specific product listing.
    Enforces the Gen 5 Data Provenance invariant:
    data_source MUST be one of (scraped_live, manual_override, stale, unavailable).
    """
    __tablename__ = "store_products"
    __table_args__ = (
        UniqueConstraint("store_id", "product_id", name="uq_store_product"),
        UniqueConstraint("url", name="uq_store_product_url"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    
    # Pricing & Stock
    current_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    original_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    
    # Data Provenance & Reliability
    data_source: Mapped[DataSource] = mapped_column(
        SQLEnum(DataSource),
        default=DataSource.SCRAPED_LIVE,
        nullable=False,
        index=True
    )
    scrape_layer_used: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    scrape_error: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    winning_selector: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    last_html_snapshot: Mapped[Optional[str]] = mapped_column(String(4000), nullable=True)
    scrape_attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scrape_success_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_scraped_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Ratings & Reviews
    rating: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    review_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    def __init__(self, **kwargs):
        if "price" in kwargs and "current_price" not in kwargs:
            kwargs["current_price"] = kwargs.pop("price")
        if "resolution_layer" in kwargs and "scrape_layer_used" not in kwargs:
            kwargs["scrape_layer_used"] = kwargs.pop("resolution_layer")
        kwargs.pop("store_domain", None)
        if "store_id" not in kwargs:
            kwargs["store_id"] = 1
        super().__init__(**kwargs)


    @property
    def price(self) -> Optional[float]:
        return self.current_price

    @price.setter
    def price(self, val: Optional[float]):
        self.current_price = val

    @property
    def resolution_layer(self) -> Optional[str]:
        return self.scrape_layer_used

    @resolution_layer.setter
    def resolution_layer(self, val: Optional[str]):
        self.scrape_layer_used = val

    # Relationships
    product: Mapped["Product"] = relationship("Product", back_populates="listings")
    store: Mapped["Store"] = relationship("Store", back_populates="listings")
    price_histories: Mapped[List["PriceHistory"]] = relationship("PriceHistory", back_populates="store_product", cascade="all, delete-orphan")
    reviews: Mapped[List["Review"]] = relationship("Review", back_populates="store_product", cascade="all, delete-orphan")

