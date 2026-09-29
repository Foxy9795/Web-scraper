import logging
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus
from app.scraper.all_850_stores import scrape_dedicated_store_pdp
from app.scraper.cascade import ScraperCascade
from app.services.currency import infer_currency_from_domain_or_text

logger = logging.getLogger("pricehound.api.extension")

router = APIRouter(tags=["Extension Ingestion"])


class ExtensionIngestRequest(BaseModel):
    url: str
    title: Optional[str] = None
    html: str
    target_price: Optional[float] = None
    tags: Optional[str] = None


class ExtensionIngestResponse(BaseModel):
    success: bool
    product_id: Optional[int] = None
    listing_id: Optional[int] = None
    title: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    extraction_method: str = "BROWSER_EXTENSION_INGEST"
    error: Optional[str] = None


def _slugify(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[\s_-]+", "-", s).strip("-")[:80]


@router.post("/extension-ingest", response_model=ExtensionIngestResponse, operation_id="ingest_from_extension_hyphen")
@router.post("/extension/ingest", response_model=ExtensionIngestResponse, operation_id="ingest_from_extension_slash")
@limiter.limit("30/minute")
async def ingest_from_extension(
    request: Request,
    payload: ExtensionIngestRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Ingests live rendered HTML directly from the user's active browser session.
    Bypasses 100% of WAF challenges (Kasada, Cloudflare, Akamai, PerimeterX, login gates).
    """
    url = payload.url.strip()
    html = payload.html
    user_title = payload.title or ""

    if not url or not html:
        raise HTTPException(status_code=400, detail="URL and HTML payload are required.")

    # 1. Parse HTML via dedicated store PDP parser
    scraped_data = await scrape_dedicated_store_pdp(html, url)

    # Fallback to general cascade DOM extraction if store-specific parser missed
    if not scraped_data or not scraped_data.price:
        cascade = ScraperCascade()
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        scraped_data = (
            cascade._extract_first_product_json_ld(soup)
            or cascade._extract_next_data_product(html, url)
            or cascade._parse_rendered_dom_for_price(soup, url)
        )

    if not scraped_data or not scraped_data.price or scraped_data.price <= 0:
        return ExtensionIngestResponse(
            success=False,
            error="Could not detect a valid price on this page. Please ensure you are on a specific product detail page."
        )

    final_title = (scraped_data.title or user_title or "Tracked Product").strip()
    final_price = float(scraped_data.price)
    final_currency = scraped_data.currency or infer_currency_from_domain_or_text(url, final_title)
    final_image = scraped_data.image_url

    parsed_url = urlparse(url)
    domain = parsed_url.netloc.lower().replace("www.", "")

    # 2. Get or create Store
    stmt_store = select(Store).where(Store.domain == domain)
    store = (await db.execute(stmt_store)).scalars().first()
    if not store:
        store_name = domain.split(".")[0].capitalize()
        store = Store(
            name=store_name,
            domain=domain,
            slug=_slugify(store_name),
            country="US" if domain.endswith(".com") else "IN" if domain.endswith(".in") else "GLOBAL",
            tier=StoreTier.TIER_C,
            status=StoreStatus.EXPERIMENTAL,
            verified_product_count=0
        )
        db.add(store)
        await db.flush()

    # 3. Check if Product already exists by slug or URL
    slug = _slugify(final_title)
    stmt_prod = select(Product).where(Product.canonical_slug == slug)
    product = (await db.execute(stmt_prod)).scalars().first()

    if not product:
        product = Product(
            title=final_title,
            canonical_slug=slug,
            category="Electronics",
            image_url=final_image
        )
        db.add(product)
        await db.flush()
    else:
        if final_image and not product.image_url:
            product.image_url = final_image

    # 4. Check if StoreProduct listing exists
    stmt_listing = select(StoreProduct).where(StoreProduct.url == url)
    listing = (await db.execute(stmt_listing)).scalars().first()

    now = datetime.now(timezone.utc)
    if not listing:
        listing = StoreProduct(
            product_id=product.id,
            store_id=store.id,
            url=url,
            current_price=final_price,
            currency=final_currency,
            in_stock=True,
            data_source=DataSource.SCRAPED_LIVE,
            scrape_layer_used="BROWSER_EXTENSION",
            last_scraped_at=now
        )
        db.add(listing)
        await db.flush()
    else:
        listing.current_price = final_price
        listing.currency = final_currency
        listing.in_stock = True
        listing.data_source = DataSource.SCRAPED_LIVE
        listing.scrape_layer_used = "BROWSER_EXTENSION"
        listing.last_scraped_at = now

    # 5. Record PriceHistory
    history = PriceHistory(
        store_product_id=listing.id,
        price=final_price,
        currency=final_currency,
        data_source=DataSource.SCRAPED_LIVE,
        scrape_layer="BROWSER_EXTENSION",
        recorded_at=now
    )
    db.add(history)
    await db.commit()

    logger.info(f"Extension ingested: {product.title} -> {final_currency} {final_price}")

    return ExtensionIngestResponse(
        success=True,
        product_id=product.id,
        listing_id=listing.id,
        title=product.title,
        price=final_price,
        currency=final_currency,
        extraction_method="BROWSER_EXTENSION_INGEST"
    )


@router.get("/extension/quick-price", operation_id="get_extension_quick_price_slash")
@router.get("/extension-quick-price", operation_id="get_extension_quick_price_hyphen")
@limiter.limit("60/minute")
async def get_extension_quick_price(
    request: Request,
    url: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Returns instant price intelligence and historical deal ratings for the active retailer URL.
    Hydrates the Chrome Extension inline overlay badge directly in the user's browser.
    """
    clean_url = url.strip()
    if not clean_url:
        raise HTTPException(status_code=400, detail="URL parameter is required.")

    from app.services.deal_metrics import compute_listing_deal_metrics
    from sqlalchemy.orm import selectinload

    stmt = (
        select(StoreProduct)
        .options(
            selectinload(StoreProduct.product).selectinload(Product.listings).selectinload(StoreProduct.store),
            selectinload(StoreProduct.price_histories),
            selectinload(StoreProduct.store)
        )
        .where(StoreProduct.url == clean_url)
    )
    listing = (await db.execute(stmt)).scalar_one_or_none()

    if not listing or not listing.product:
        # Check domain / slug match fallback
        return {
            "is_tracked": False,
            "url": clean_url,
            "message": "Product not yet tracked in PriceHound. 1-Click Track available."
        }

    product = listing.product
    deal_metrics = compute_listing_deal_metrics(
        current_price=listing.current_price,
        original_price=listing.original_price,
        currency=listing.currency or "USD",
        price_histories=listing.price_histories or []
    )

    # Check competitor stores for this product
    other_stores = []
    for other in product.listings:
        if other.id != listing.id and other.current_price and other.current_price > 0:
            other_stores.append({
                "store_name": other.store.name if other.store else "Store",
                "price": other.current_price,
                "currency": other.currency or "USD",
                "url": other.url
            })

    other_stores.sort(key=lambda x: x["price"])
    best_alt = other_stores[0] if other_stores else None

    return {
        "is_tracked": True,
        "product_id": product.id,
        "product_title": product.title,
        "current_price": listing.current_price,
        "currency": listing.currency or "USD",
        "original_price": listing.original_price,
        "discount_percent": listing.discount_percent,
        "in_stock": listing.in_stock,
        "store_name": listing.store.name if listing.store else "Store",
        "deal_rating": deal_metrics.get("deal_rating", "FAIR_PRICE"),
        "historical_low_90d": deal_metrics.get("historical_low_90d"),
        "confidence_label": deal_metrics.get("confidence_label"),
        "is_all_time_low": deal_metrics.get("is_all_time_low", False),
        "competitor_count": len(other_stores),
        "best_competitor": best_alt
    }

