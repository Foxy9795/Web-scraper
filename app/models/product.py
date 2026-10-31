from typing import List, Optional
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin
import logging
logger = logging.getLogger(__name__)


class Product(Base, TimestampMixin):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), index=True, nullable=False)
    canonical_slug: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    brand: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    category: Mapped[str] = mapped_column(String(100), index=True, default="Electronics", nullable=False)
    image_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    images: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gtin: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    mpn: Mapped[Optional[str]] = mapped_column(String(40), index=True, nullable=True)   # normalised manufacturer part number (services/product_identity)

    @property
    def canonical_name(self) -> str:
        return self.title

    @canonical_name.setter
    def canonical_name(self, value: str):
        self.title = value

    @property
    def images_list(self) -> List[str]:
        if self.images:
            try:
                import json
                parsed = json.loads(self.images)
                if isinstance(parsed, list) and parsed:
                    from app.services.image_resolver import clean_gallery
                    return clean_gallery([str(u) for u in parsed if u])    # stored galleries from older reads may hold logos, icons and other items' photos
            except Exception:
                logger.debug("product.images_list: ignored error", exc_info=True)
        return [self.image_url] if self.image_url else []

    @images_list.setter
    def images_list(self, urls: List[str]):
        import json
        if urls:
            from app.services.image_resolver import dedupe_images
            unique = dedupe_images(urls)        # one URL per picture: the same photo at two sizes/qualities is not two images
            self.images = json.dumps(unique)
            if not self.image_url and unique:
                self.image_url = unique[0]
        else:
            self.images = None



    # Relationships
    listings: Mapped[List["StoreProduct"]] = relationship("StoreProduct", back_populates="product", cascade="all, delete-orphan")
    alerts: Mapped[List["PriceAlert"]] = relationship("PriceAlert", back_populates="product", cascade="all, delete-orphan")
    watchlist_items: Mapped[List["WatchlistItem"]] = relationship("WatchlistItem", back_populates="product", cascade="all, delete-orphan")
    wishlists: Mapped[List["Wishlist"]] = relationship("Wishlist", back_populates="product", cascade="all, delete-orphan")


from sqlalchemy import event
import re
import uuid

@event.listens_for(Product, "init")
def _init_product_slug(target, args, kwargs):
    if "canonical_name" in kwargs and "title" not in kwargs:
        kwargs["title"] = kwargs.pop("canonical_name")
    if "canonical_slug" not in kwargs and "title" in kwargs and kwargs["title"]:
        slug = re.sub(r'[^a-zA-Z0-9]+', '-', kwargs["title"].lower()).strip('-')[:180]
        kwargs["canonical_slug"] = f"{slug}-{uuid.uuid4().hex[:6]}"

