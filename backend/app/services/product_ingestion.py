import logging
import re
from datetime import datetime, timezone
from typing import Tuple, Optional
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode
from app.scraper.cascade import ScraperCascade
from app.services.matching import resolve_or_create_product
from app.services.store_registry import find_store_by_domain, extract_domain_from_url
from app.services.image_resolver import resolve_best_product_image

logger = logging.getLogger("pricehound.service.ingestion")


class ProductIngestionService:
    @staticmethod
    async def get_or_create_store(db: AsyncSession, domain: str) -> Store:
        clean_domain = (domain or "").lower().removeprefix("www.").strip()
        stmt = select(Store).where(Store.domain == clean_domain)
        store = (await db.execute(stmt)).scalar_one_or_none()

        if not store:
            meta = find_store_by_domain(clean_domain)
            store = Store(
                name=meta["name"] if meta else clean_domain.title(),
                domain=clean_domain,
                slug=meta["slug"] if meta else clean_domain.replace(".", "-"),
                country=meta["country"] if meta else (CountryCode.IN if clean_domain.endswith(".in") else CountryCode.US),
                tier=meta["tier"] if meta else StoreTier.TIER_B,
                status=StoreStatus.UNVERIFIED,
                verified_product_count=0
            )
            db.add(store)
            await db.commit()
            await db.refresh(store)

        return store

    @staticmethod
    def infer_category_and_brand(title: str, domain: str = "") -> Tuple[str, Optional[str]]:
        t_lower = (title or "").lower()
        d_lower = (domain or "").lower()

        category = "General"
        if any(k in t_lower for k in ["shoe", "shoes", "sneaker", "sneakers", "vomero", "air max", "runner", "running", "slides", "cleats", "boots"]):
            category = "Footwear"
        elif any(k in t_lower for k in ["shirt", "t-shirt", "hoodie", "jacket", "pants", "shorts", "dress", "trousers", "jeans", "apparel", "bra", "leggings"]):
            category = "Apparel"
        elif any(k in t_lower for k in ["headphone", "headphones", "earbuds", "earphone", "soundbar", "speaker", "audio", "microphone"]):
            category = "Audio"
        elif any(k in t_lower for k in ["laptop", "macbook", "desktop", "gpu", "cpu", "processor", "ram", "ssd", "motherboard", "keyboard", "mouse", "monitor"]):
            category = "Computers"
        elif any(k in t_lower for k in ["phone", "smartphone", "iphone", "galaxy", "tv", "television", "camera", "smartwatch", "watch", "tablet", "ipad"]):
            category = "Electronics"
        elif any(k in t_lower for k in ["refrigerator", "microwave", "oven", "vacuum", "air conditioner", "ac", "purifier", "blender", "washer"]):
            category = "Appliances"

        KNOWN_BRANDS = [
            "Nike", "Adidas", "Puma", "Apple", "Samsung", "Sony", "Dell", "HP", "Lenovo",
            "Asus", "Acer", "boAt", "Noise", "Logitech", "Razer", "Bose", "Sennheiser",
            "JBL", "OnePlus", "Xiaomi", "Realme", "Canon", "Nikon", "Microsoft", "LG", "V-Color"
        ]
        brand = None
        for b in KNOWN_BRANDS:
            if b.lower() in t_lower or b.lower() in d_lower:
                brand = b
                break

        return category, brand

    @classmethod
    async def ingest_url(cls, db: AsyncSession, url: str) -> Tuple[Product, StoreProduct, str]:
        url = url.strip()
        domain = extract_domain_from_url(url)
        if not domain:
            raise ValueError("Could not parse valid store domain from URL.")

        store = await cls.get_or_create_store(db, domain)
        cascade = ScraperCascade()
        scraped_data, layer_used = await cascade.scrape(url)

        has_valid_price = (scraped_data.price and scraped_data.price > 0) or (scraped_data.original_price and scraped_data.original_price > 0)
        if not scraped_data or not scraped_data.title or len(scraped_data.title) < 3 or not has_valid_price:
            raise ValueError(f"Scraper was blocked or unable to extract authentic price/title from {domain}.")

        # Resolve authentic image
        image_url = await resolve_best_product_image(
            scraped_data.image_candidates or ([scraped_data.image_url] if scraped_data.image_url else [])
        )

        cat_inferred, brand_inferred = cls.infer_category_and_brand(scraped_data.title, domain)

        # Entity resolution with O(k) candidate pre-filtering
        product, confidence = await resolve_or_create_product(
            db=db,
            scraped_title=scraped_data.title,
            category=cat_inferred,
            brand=brand_inferred,
            image_url=image_url or scraped_data.image_url
        )

        # Check for existing StoreProduct listing (by URL or store_id + product_id pair)
        canonical_url = scraped_data.resolved_url or url
        stmt_sp = select(StoreProduct).where(
            or_(
                StoreProduct.url == url,
                StoreProduct.url == canonical_url,
                (StoreProduct.store_id == store.id) & (StoreProduct.product_id == product.id)
            )
        )
        listing = (await db.execute(stmt_sp)).scalars().first()

        effective_price = scraped_data.price if (scraped_data.price and scraped_data.price > 0) else (scraped_data.original_price or 0.0)

        # Evaluate price anomaly vs historic listing price
        is_anomalous = False
        if listing and listing.current_price and listing.current_price > 0 and effective_price and effective_price > 0:
            ratio = effective_price / listing.current_price
            if ratio < 0.15 or ratio > 6.0:
                is_anomalous = True
                logger.warning(f"[PriceSanity] Listing {listing.id} price jump from {listing.current_price} to {effective_price} (ratio: {ratio:.2f}) flagged as FLAGGED_ANOMALY.")

        item_data_source = DataSource.FLAGGED_ANOMALY if is_anomalous else DataSource.SCRAPED_LIVE

        if not listing:
            listing = StoreProduct(
                product_id=product.id,
                store_id=store.id,
                url=canonical_url,
                current_price=effective_price,
                original_price=scraped_data.original_price,
                currency=scraped_data.currency or "USD",
                in_stock=scraped_data.in_stock,
                data_source=item_data_source,
                scrape_layer_used=layer_used,
                last_scraped_at=datetime.now(timezone.utc),
                rating=scraped_data.rating,
                review_count=scraped_data.review_count
            )
            db.add(listing)
            await db.commit()
            await db.refresh(listing)
        else:
            if effective_price and effective_price > 0:
                listing.current_price = effective_price
            if scraped_data.original_price:
                listing.original_price = scraped_data.original_price
            listing.in_stock = scraped_data.in_stock
            listing.data_source = item_data_source
            listing.scrape_layer_used = layer_used
            listing.last_scraped_at = datetime.now(timezone.utc)
            if scraped_data.rating:
                listing.rating = scraped_data.rating
            if scraped_data.review_count:
                listing.review_count = scraped_data.review_count
            await db.commit()
            await db.refresh(listing)

        # Record Price History
        if effective_price and effective_price > 0:
            history = PriceHistory(
                store_product_id=listing.id,
                price=effective_price,
                currency=scraped_data.currency or "USD",
                data_source=item_data_source,
                recorded_at=datetime.now(timezone.utc)
            )
            db.add(history)
            await db.commit()

        return product, listing, layer_used
