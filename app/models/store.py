from typing import List, Optional
from sqlalchemy import String, Integer, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin
from app.models.enums import StoreTier, StoreStatus, CountryCode


class Store(Base, TimestampMixin):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    country: Mapped[CountryCode] = mapped_column(SQLEnum(CountryCode), default=CountryCode.US, nullable=False)
    logo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    tier: Mapped[StoreTier] = mapped_column(SQLEnum(StoreTier), default=StoreTier.TIER_B, nullable=False)
    status: Mapped[StoreStatus] = mapped_column(SQLEnum(StoreStatus), default=StoreStatus.UNVERIFIED, nullable=False)
    verified_product_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    listings: Mapped[List["StoreProduct"]] = relationship("StoreProduct", back_populates="store", cascade="all, delete-orphan")
