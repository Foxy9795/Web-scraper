from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Text, Float, Boolean, Integer, DateTime, ForeignKey, UniqueConstraint, Enum as SQLEnum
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
    # Markdown vs. the retailer's list price at the last scrape; null when the page shows no discount.
    discount_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # Provenance of the stored price (scraper/trust.py) and whether the page's other price signals confirmed it
    # (scraper/corroboration.py): PAGE_STRUCTURED | PAGE_DOM | OFFICIAL_API | SEARCH_CARD | THIRD_PARTY_READER, and agree | single | conflict.
    price_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    price_corroboration: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    # JSON witness of where the page spells out the price (scraper/provenance.py); NULL = could not be located in the HTML.
    price_witness: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # in_stock / out_of_stock / unknown: `in_stock` (bool, legacy) keeps its last KNOWN value; this says whether the last scrape knew.
    stock_status: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    # What the page stated besides the price (scraper/offer_details.py). NULL = not stated, never a default.
    condition: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    market_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)      # what the store showed for the person's country, by country (services/market_views.py)
    condition_grade: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)      # "very good", "acceptable"... as the store words it (only for used / refurbished)
    seller_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    seller_type: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    shipping_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    shipping_note: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    free_shipping_threshold: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    price_valid_until: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    coupon_text: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    coupon_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    coupon_discount_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coupon_discount_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit_price_text: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    subscription_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    availability_detail: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    other_offer_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    return_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)            # the return window the store's structured data states
    return_policy_text: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    delivery_min_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)     # handling + transit time the store states (not for a particular address)
    delivery_max_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # What the store's page showed in the USER'S browser for the delivery location set there (extension only): text, the location shown, when, and
    # whether the page said it cannot deliver there. Never computed, never copied from another location.
    delivery_text: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    delivery_location_text: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    delivery_observed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ships_to_postal: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    # Server-side reading (scraper/ship_signals.py): False = the page said it cannot be delivered to `location_used` (the place the request was rendered for);
    # NULL = unknown. It is not a stock fact: a can't-ship notice leaves stock unknown instead of marking the item out of stock.
    ships_to_location: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    location_used: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    variants_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)   # variants / volume tiers the page declared (services/variants_store.py)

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

