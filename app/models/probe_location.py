from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class ProbeLocation(Base):
    """A place the OWNER lets PriceHound set as the delivery location when a store ships only inside its own country (an Indian owner's amazon.com read
    can use a US postcode). Postcodes only, no street address or name. Mirrored to data/probe_locations.json (services/market_views.py) so the scraper
    can read it without a database."""
    __tablename__ = "probe_locations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    label: Mapped[str] = mapped_column(String(60), nullable=False)            # "US East probe"
    country: Mapped[str] = mapped_column(String(2), nullable=False)           # ISO 3166-1 alpha-2: the store country this probe serves
    postcode: Mapped[str] = mapped_column(String(16), nullable=False)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    use_for: Mapped[str] = mapped_column(String(40), default="amazon", nullable=False)   # "all" or a comma list of store families, e.g. "amazon,flipkart"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
