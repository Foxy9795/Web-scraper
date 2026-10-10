import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select

from app.api.auth import get_current_user_or_api_key
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.alert import PriceAlert
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.user import User
from app.scraper.cascade import ScraperCascade
from app.services.product_ingestion import ProductIngestionService
from app.services.store_registry import clean_canonical_product_url

logger = logging.getLogger("pricehound.api.extension")

router = APIRouter(tags=["Extension Ingestion"])


# A rendered product page is rarely above ~3 MB; cap the payload so the endpoint cannot be used to exhaust memory.
MAX_EXTENSION_HTML_CHARS = 6_000_000
# Conservative hostname grammar: labels of letters/digits/hyphens only. Anything else (spaces, <, >, quotes, ...)
# would end up in Store.name / Store.domain and from there in other pages' DOM.
_HOSTNAME_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")


class ExtensionIngestRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    title: Optional[str] = Field(None, max_length=500)
    html: str = Field(..., max_length=MAX_EXTENSION_HTML_CHARS)
    target_price: Optional[float] = Field(None, gt=0)
    tags: Optional[str] = Field(None, max_length=200)


class ExtensionIngestResponse(BaseModel):
    success: bool
    product_id: Optional[int] = None
    listing_id: Optional[int] = None
    title: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    extraction_method: str = "BROWSER_EXTENSION_INGEST"
    error: Optional[str] = None


@router.post("/extension-ingest", response_model=ExtensionIngestResponse, operation_id="ingest_from_extension_hyphen")
@router.post("/extension/ingest", response_model=ExtensionIngestResponse, operation_id="ingest_from_extension_slash")
@limiter.limit("30/minute")
async def ingest_from_extension(
    request: Request,
    payload: ExtensionIngestRequest,
    current_user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db)
):
    """
    Ingests live rendered HTML directly from the user's active browser session.
    Bypasses 100% of WAF challenges (Kasada, Cloudflare, Akamai, PerimeterX, login gates).
    """
    url = payload.url.strip()
    html = payload.html

    if not url or not html:
        raise HTTPException(status_code=400, detail="URL and HTML payload are required.")

    parsed_check = urlparse(url)
    ingest_domain = (parsed_check.hostname or "").lower().removeprefix("www.")
    if parsed_check.scheme not in ("http", "https") or not _HOSTNAME_RE.match(ingest_domain):
        raise HTTPException(status_code=400, detail="URL must be an http(s) product page on a valid public hostname.")

    canonical_url = clean_canonical_product_url(url)

    # 1. The same extraction pipeline and trust gate as a server scrape, on the HTML the user's own browser rendered.
    cascade = ScraperCascade()
    scraped_data, _tag = cascade.extract_from_rendered_html(html, canonical_url)
    if not scraped_data or not scraped_data.price or scraped_data.price <= 0:
        return ExtensionIngestResponse(
            success=False,
            error="Could not confirm a price for a single product on this page. Open the product's own page (not a category, search or promo page) and try again."
        )
    if len((scraped_data.title or "").strip()) < 3:
        return ExtensionIngestResponse(success=False, error="Could not read a product title on this page, so it was not tracked. Open the product's own page and try again.")

    # 2. The same persistence as a server scrape: price-sanity hold, stock only when the page stated it, offer details, canonical listing URL.
    try:
        product, listing, _layer = await ProductIngestionService.persist_scraped(db, canonical_url, ingest_domain, scraped_data, "BROWSER_EXTENSION")
    except ValueError as exc:
        return ExtensionIngestResponse(success=False, error=str(exc))

    if payload.target_price:
        # The popup's "target price" field used to be accepted and silently dropped; it becomes the user's price alert for this product.
        alert = (await db.execute(select(PriceAlert).where(PriceAlert.user_id == current_user.id, PriceAlert.product_id == product.id))).scalar_one_or_none()
        if alert:
            alert.target_price, alert.currency, alert.is_active = payload.target_price, listing.currency or "USD", True
        else:
            db.add(PriceAlert(user_id=current_user.id, product_id=product.id, target_price=payload.target_price, currency=listing.currency or "USD"))
        await db.commit()

    logger.info(f"Extension ingested: {product.title} -> {listing.currency} {listing.current_price}")
    return ExtensionIngestResponse(
        success=True,
        product_id=product.id,
        listing_id=listing.id,
        title=product.title,
        price=listing.current_price,
        currency=listing.currency,
        extraction_method="BROWSER_EXTENSION_INGEST",
    )


class ExtensionDueItem(BaseModel):
    listing_id: int
    url: str
    last_scraped_at: Optional[datetime] = None
    reason: str


@router.get("/extension/due", response_model=list[ExtensionDueItem], operation_id="get_extension_due_listings")
@limiter.limit("30/minute")
async def get_extension_due_listings(
    request: Request,
    limit: int = Query(20, ge=1, le=50),
    stale_hours: int = Query(24, ge=1, le=24 * 30),
    _user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db),
):
    """
    Tracked listings the server could not refresh recently (its last attempt failed, or nothing was read for `stale_hours`).
    The extension opens them one at a time in the user's own browser and sends what that browser renders to /extension/ingest,
    so a store that refuses the server is still tracked from the user's normal session. Failing listings come first.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=stale_hours)
    rows = (await db.execute(
        select(StoreProduct)
        .where(or_(StoreProduct.scrape_error.is_not(None), StoreProduct.last_scraped_at.is_(None), StoreProduct.last_scraped_at < cutoff))
        .order_by(StoreProduct.scrape_error.is_(None), StoreProduct.last_scraped_at.asc())
        .limit(limit)
    )).scalars().all()
    return [
        ExtensionDueItem(listing_id=r.id, url=r.url, last_scraped_at=r.last_scraped_at,
                         reason="server_failed" if r.scrape_error else ("never_read" if r.last_scraped_at is None else "stale"))
        for r in rows
    ]


@router.get("/extension/quick-price", operation_id="get_extension_quick_price_slash")
@router.get("/extension-quick-price", operation_id="get_extension_quick_price_hyphen")
@limiter.limit("60/minute")
async def get_extension_quick_price(
    request: Request,
    url: str = Query(..., max_length=2048),
    _user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns instant price intelligence and historical deal ratings for the active retailer URL.
    Hydrates the Chrome Extension inline overlay badge directly in the user's browser.
    """
    clean_url = clean_canonical_product_url(url.strip())   # tracking parameters must not make a tracked listing look untracked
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

    last_seen = listing.last_scraped_at
    if last_seen is not None and last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    age_hours = (datetime.now(timezone.utc) - last_seen).total_seconds() / 3600 if last_seen else None
    from_browser = listing.scrape_layer_used == "BROWSER_EXTENSION"
    # A listing the server could not scrape (it only ever came from the user's browser) is refreshed when the user visits again; so is a stale one.
    needs_browser_refresh = bool(age_hours is None or (from_browser and age_hours >= 1) or age_hours >= 24)

    return {
        "is_tracked": True,
        "source_label": "your browser" if from_browser else "PriceHound server",
        "last_seen_at": last_seen.isoformat() if last_seen else None,
        "needs_browser_refresh": needs_browser_refresh,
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

