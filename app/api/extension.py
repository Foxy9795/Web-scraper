import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import selectinload

from app.api.auth import get_current_user_or_api_key
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.alert import PriceAlert
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.user import User
from app.scraper.cascade import ScraperCascade
from app.services import unconfirmed_verifier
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
    # What the page's size selector showed in the owner's browser (extension 6.5+): the selected size (null when none is marked) and the sizes offered.
    selected_options: Optional[dict] = None
    size_options: Optional[list] = Field(None, max_length=80)


class ExtensionIngestResponse(BaseModel):
    success: bool
    product_id: Optional[int] = None
    listing_id: Optional[int] = None
    title: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    extraction_method: str = "BROWSER_EXTENSION_INGEST"
    error: Optional[str] = None
    # Why nothing was saved, for the extension's per-URL queue report: "not_product_page" or "no_price". None on success.
    reason: Optional[str] = None
    # What the page stated about ratings (None = not stated); stored on the listing like a server scrape.
    rating: Optional[float] = None
    review_count: Optional[int] = None
async def _store_browser_delivery(db, listing, html: str, domain: str) -> None:
    """Keeps what the page showed about delivery to the location set in the user's browser, with when it was read (see scraper/delivery_facts.py)."""
    from app.scraper.delivery_facts import browser_delivery_from_html
    facts = browser_delivery_from_html(html, domain)
    if facts is None:
        return
    listing.delivery_text = facts["delivery_text"]
    listing.delivery_location_text = facts["delivery_location_text"]
    listing.ships_to_postal = facts["ships_to_postal"]
    listing.delivery_observed_at = datetime.now(timezone.utc)
    await db.commit()


def ratings_from_html(html: str):
    """(rating, review_count) as the rendered page states them: schema.org aggregateRating (JSON-LD or microdata), else Amazon's own review widgets
    (#acrPopover / #acrCustomerReviewText). None for a value the page does not state; nothing is defaulted or computed."""
    import json as _json
    from bs4 import BeautifulSoup
    from app.scraper.enterprise_api_resolvers import clean_rating

    soup = BeautifulSoup(html or "", "lxml")

    def agg_nodes(obj):
        if isinstance(obj, list):
            for it in obj:
                yield from agg_nodes(it)
        elif isinstance(obj, dict):
            if isinstance(obj.get("aggregateRating"), dict):
                yield obj["aggregateRating"]
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    yield from agg_nodes(v)

    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = _json.loads(tag.string or tag.get_text() or "")
        except ValueError:
            continue
        for agg in agg_nodes(data):
            rating, count = clean_rating(agg.get("ratingValue"), agg.get("reviewCount") if agg.get("reviewCount") is not None else agg.get("ratingCount"))
            if rating is not None or count is not None:
                return rating, count
    scope = soup.select_one('[itemprop="aggregateRating"]')
    if scope is not None:
        val, cnt = scope.select_one('[itemprop="ratingValue"]'), scope.select_one('[itemprop="reviewCount"], [itemprop="ratingCount"]')
        rating, count = clean_rating((val.get("content") or val.get_text()) if val else None, (cnt.get("content") or cnt.get_text()) if cnt else None)
        if rating is not None or count is not None:
            return rating, count
    star = soup.select_one("#acrPopover, #averageCustomerReviews span.a-icon-alt, i[data-hook='average-star-rating'] span.a-icon-alt")
    reviews = soup.select_one("#acrCustomerReviewText, [data-hook='total-review-count']")
    m_star = re.search(r"(\d+(?:[.,]\d+)?)", (star.get("title") or star.get_text(" ", strip=True)) if star else "")
    m_count = re.search(r"([\d.,]+)", reviews.get_text(" ", strip=True) if reviews else "")
    return clean_rating(m_star.group(1).replace(",", ".") if m_star else None, re.sub(r"[.,]", "", m_count.group(1)) if m_count else None)


def _keep_ratings(listing, scraped_data, html: str) -> None:
    """Fills the listing's rating / review_count from the scrape result, else from the page's own markup; a value the page does not state leaves the old one."""
    rating, count = getattr(scraped_data, "rating", None), getattr(scraped_data, "review_count", None)
    if rating is None or count is None:
        page_rating, page_count = ratings_from_html(html)
        rating = rating if rating is not None else page_rating
        count = count if count is not None else page_count
    if rating is not None:
        listing.rating = rating
    if count is not None:
        listing.review_count = count


def _no_price_reason(html: str, url: str) -> str:
    """A listing/category address, or a page whose own markup says it is a collection or article, is not a product page; anything else just had no readable price."""
    from app.scraper.page_type import declares_non_product_page
    from app.scraper.trust import is_listing_url
    try:
        if is_listing_url(url) or declares_non_product_page(html, url):
            return "not_product_page"
    except Exception:
        logger.debug("page-type check failed while classifying a no-price ingest", exc_info=True)
    try:
        # Amazon shows prices in the visitor's chosen currency (INR on amazon.co.uk): the trust gate refuses a price whose currency contradicts the storefront
        from app.services.currency import explicit_currency, infer_currency_from_domain_or_text
        m = re.search(r'priceToPay[^>]*>.{0,400}?a-price-symbol">([^<]{1,6})</span><span class="a-price-whole">([\d,.]+)', html, re.S)
        if m:
            shown = explicit_currency(m.group(1) + m.group(2))
            expected = infer_currency_from_domain_or_text((urlparse(url).hostname or "").lower().removeprefix("www."), "")
            if shown and expected and shown != expected:
                return "wrong_currency"
    except Exception:
        logger.debug("currency check failed while classifying a no-price ingest", exc_info=True)
    return "no_price"

_FAILED_READ_TEXT = {
    "not_product_page": "The page opened in your browser was not a product page, so no price was read.",
    "no_price": "The page was read in your browser but showed no price.",
    "wrong_currency": "The page showed prices in another currency than this store's own (for example INR on amazon.co.uk), so no price was saved. Set the store's currency to its own.",
}


async def _note_failed_read(db: AsyncSession, canonical_url: str, reason: str) -> None:
    """A read that found no price still happened: the tracked listing records when and why, keeps its last price, and stops looking 'still reading' on the dashboard."""
    try:
        asin = re.search(r"/dp/([A-Z0-9]{10})", canonical_url)
        cond = StoreProduct.url == canonical_url if not asin else StoreProduct.url.like(f"%/dp/{asin.group(1)}%")
        rows = (await db.execute(select(StoreProduct).where(cond).limit(5))).scalars().all()
        host = (urlparse(canonical_url).hostname or "").lower().removeprefix("www.")
        for listing in rows:
            if asin and host not in (listing.url or "").lower():
                continue
            listing.last_scraped_at = datetime.now(timezone.utc)
            listing.scrape_error = _FAILED_READ_TEXT.get(reason, _FAILED_READ_TEXT["no_price"])
        if rows:
            await db.commit()
    except Exception:
        logger.debug("could not note a failed browser read", exc_info=True)
        await db.rollback()


def _archive_ingested_page(product_id: int, url: str, html: str, domain: str) -> None:
    """Additive archive hook: keep the page the owner's browser rendered (gzipped, last 3 per store). Queued; never raises, never blocks."""
    try:
        from app.services import archive_hooks
        # the same text page_archive.archive_rendered_page stores, so the archive writer's pick-up of extension_pages/ is recognised as the same page
        archive_hooks.note_page(product_id, url, f"<!-- source: {url} -->\n{html}", layer="BROWSER_EXTENSION", kind="ext", domain=domain, with_source_header=False)
    except Exception:
        logger.debug("archive page hook failed", exc_info=True)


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
    Ingests the page the user's own browser rendered. The page goes through the same extraction
    pipeline and trust gate as a server scrape. A store that shows a check or a login still needs the
    person to pass it in their browser; nothing here solves or bypasses a challenge, and one reading
    is not lasting coverage (it goes stale).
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
    selected_size = None
    if isinstance(payload.selected_options, dict) and isinstance(payload.selected_options.get("size"), str):
        selected_size = payload.selected_options["size"][:16]
    if scraped_data is not None:
        scraped_data.selected_size = selected_size       # judged against the pinned size by `persist_scraped`
    from app.services.page_archive import archive_rendered_page
    archive_rendered_page(canonical_url, html, "priced" if scraped_data and scraped_data.price and scraped_data.price > 0 else "noprice")
    cannot_ship_here = bool(scraped_data and getattr(scraped_data, "ships_to_location", None) is False)
    if (scraped_data and (scraped_data.title or "").strip() and not (scraped_data.price and scraped_data.price > 0)
            and ((getattr(scraped_data, "in_stock_known", False) and scraped_data.in_stock is False) or cannot_ship_here)):
        # The page itself says the item cannot be bought here (no featured offer, available soon) or cannot be delivered to the location set in the browser (stock
        # is then left as it was). A tracked listing learns that; no price is stored.
        try:
            product, listing, _layer = await ProductIngestionService.persist_scraped(db, canonical_url, ingest_domain, scraped_data, "BROWSER_EXTENSION")
            _archive_ingested_page(product.id, canonical_url, html, ingest_domain)
            await _store_browser_delivery(db, listing, html, ingest_domain)
            _keep_ratings(listing, scraped_data, html)
            listing.last_scraped_at = datetime.now(timezone.utc)       # the read happened, whatever it said: the dashboard row stops waiting
            await db.commit()
            return ExtensionIngestResponse(success=True, product_id=product.id, listing_id=listing.id, title=product.title, price=listing.current_price,
                                           currency=listing.currency, reason="cannot_ship_to_location" if cannot_ship_here and scraped_data.in_stock is not False else "not_purchasable",
                                           rating=listing.rating, review_count=listing.review_count)
        except ValueError:
            pass        # not a tracked listing yet: nothing to update, so report it like any no-price page below
    if not scraped_data or not scraped_data.price or scraped_data.price <= 0:
        no_price_reason = _no_price_reason(html, canonical_url)
        await _note_failed_read(db, canonical_url, no_price_reason)
        return ExtensionIngestResponse(
            success=False,
            reason=no_price_reason,
            error="Could not confirm a price for a single product on this page. Open the product's own page (not a category, search or promo page) and try again."
        )
    if len((scraped_data.title or "").strip()) < 3:
        return ExtensionIngestResponse(success=False, error="Could not read a product title on this page, so it was not tracked. Open the product's own page and try again.")

    # 2. The same persistence as a server scrape: price-sanity hold, stock only when the page stated it, offer details, canonical listing URL.
    try:
        product, listing, _layer = await ProductIngestionService.persist_scraped(db, canonical_url, ingest_domain, scraped_data, "BROWSER_EXTENSION")
    except ValueError as exc:
        return ExtensionIngestResponse(success=False, error=str(exc))
    _archive_ingested_page(product.id, canonical_url, html, ingest_domain)

    from app.services.variants_store import snapshot_from_html
    snapshot = snapshot_from_html(html, canonical_url)
    from app.services import variant_pin
    held_variant = variant_pin.read_status(listing.variants_json)[0] == "mismatch" and bool(listing.scrape_error and listing.scrape_error.startswith("Variant changed"))
    if snapshot and not held_variant:
        listing.variants_json = variant_pin.carry_pin(snapshot, listing.variants_json)
        await db.commit()
    if payload.size_options:
        listing.variants_json = variant_pin.set_size_options(listing.variants_json, payload.size_options)
    await _store_browser_delivery(db, listing, html, ingest_domain)
    _keep_ratings(listing, scraped_data, html)
    await db.commit()
    if payload.target_price:
        # The popup's "target price" field used to be accepted and silently dropped; it becomes the user's price alert for this product.
        alert = (await db.execute(select(PriceAlert).where(PriceAlert.user_id == current_user.id, PriceAlert.product_id == product.id))).scalar_one_or_none()
        if alert:
            alert.target_price, alert.currency, alert.is_active = payload.target_price, listing.currency or "USD", True
        else:
            db.add(PriceAlert(user_id=current_user.id, product_id=product.id, target_price=payload.target_price, currency=listing.currency or "USD"))
        await db.commit()

    if held_variant:
        # The page shows another colour / capacity than the one this listing was tracked with: nothing was stored as its price.
        return ExtensionIngestResponse(success=False, product_id=product.id, listing_id=listing.id, title=product.title, price=listing.current_price, currency=listing.currency,
                                       reason="variant_changed", error=listing.scrape_error)

    logger.info(f"Extension ingested: {product.title} -> {listing.currency} {listing.current_price}")
    return ExtensionIngestResponse(
        success=True,
        product_id=product.id,
        listing_id=listing.id,
        title=product.title,
        price=listing.current_price,
        currency=listing.currency,
        extraction_method="BROWSER_EXTENSION_INGEST",
        rating=listing.rating,
        review_count=listing.review_count,
    )


UNVERIFIED_SOURCES = ("SEARCH_CARD", "THIRD_PARTY_READER")
UNVERIFIED_RETRY_HOURS = 3


class ExtensionDueItem(BaseModel):
    listing_id: int
    url: str
    last_scraped_at: Optional[datetime] = None
    reason: str
    product_id: Optional[int] = None
    product_title: Optional[str] = None
    store_name: Optional[str] = None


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
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=stale_hours)
    unverified_cutoff = now - timedelta(hours=UNVERIFIED_RETRY_HOURS)
    unverified = StoreProduct.price_source.in_(UNVERIFIED_SOURCES)
    rows = (await db.execute(
        select(StoreProduct)
        .options(selectinload(StoreProduct.product), selectinload(StoreProduct.store))
        .where(or_(
            StoreProduct.scrape_error.is_not(None),
            StoreProduct.last_scraped_at.is_(None),
            StoreProduct.last_scraped_at < cutoff,
            and_(unverified, StoreProduct.last_scraped_at < unverified_cutoff),     # a price only a search card showed: the person's own browser can read the product page
            and_(StoreProduct.in_stock.is_(False), StoreProduct.last_scraped_at < unverified_cutoff),     # 'out of stock' as the SERVER's address saw it: the person's own browser (their own delivery address) may see it in stock
        ))
        .order_by(StoreProduct.scrape_error.is_(None), unverified.desc(), StoreProduct.last_scraped_at.asc())
        .limit(limit)
    )).scalars().all()
    return [
        ExtensionDueItem(listing_id=r.id, url=r.url, last_scraped_at=r.last_scraped_at,
                         product_id=r.product_id, product_title=(r.product.title if r.product else None), store_name=(r.store.name if r.store else None),
                         reason="server_failed" if r.scrape_error else ("never_read" if r.last_scraped_at is None else ("unverified" if r.price_source in UNVERIFIED_SOURCES else ("stock_unconfirmed" if r.in_stock is False else "stale"))))
        for r in rows
    ]


class VerifierStatus(BaseModel):
    waiting: int
    tried: int
    confirmed: int
    left_for_browser: int
    next_run_at: Optional[datetime] = None


@router.get("/extension/verifier-status", response_model=VerifierStatus, operation_id="get_extension_verifier_status")
@limiter.limit("30/minute")
async def get_extension_verifier_status(
    request: Request,
    _user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Read-only: how far the server's headless confirmation of unconfirmed prices has got (services/unconfirmed_verifier.py)."""
    return VerifierStatus(**(await unconfirmed_verifier.status(db)))


class ExtensionCoverageItem(BaseModel):
    domain: str
    name: str
    url: str


@router.get("/extension/coverage-queue", response_model=list[ExtensionCoverageItem], operation_id="get_extension_coverage_queue")
@limiter.limit("30/minute")
async def get_extension_coverage_queue(
    request: Request,
    limit: int = Query(50, ge=1, le=100),
    _user: User = Depends(get_current_user_or_api_key),
):
    """
    Product pages of the stores PriceHound's server still cannot read (one page per store, pinned product pages only), for the extension's
    "Open the stores that still fail". The extension opens them one at a time in the person's own browser at a human pace; a store that shows
    a check keeps its tab open for the person. Same auth as /extension/due. The list logic is shared with scripts/owner_browser_queue.py.
    """
    from app.services.coverage_queue import coverage_queue_items
    return coverage_queue_items(limit=limit)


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
    What PriceHound knows about this exact page, for the extension's note and popup: the stored price in its own currency, when and from where it was read,
    how many readings exist, and a 90-day low only when there is real history for it. No verdicts, ratings or confidence labels, and no currency conversion.
    """
    clean_url = clean_canonical_product_url(url.strip())   # tracking parameters must not make a tracked listing look untracked
    if not clean_url:
        raise HTTPException(status_code=400, detail="URL parameter is required.")

    from app.core.config import settings
    from app.services.page_note import history_summary
    from sqlalchemy.orm import selectinload

    stmt = (
        select(StoreProduct)
        .options(selectinload(StoreProduct.product), selectinload(StoreProduct.price_histories), selectinload(StoreProduct.store))
        .where(StoreProduct.url == clean_url)
    )
    listing = (await db.execute(stmt)).scalar_one_or_none()

    if not listing or not listing.product:
        return {
            "is_tracked": False,
            "url": clean_url,
            "message": "Not tracked in PriceHound yet."
        }

    product = listing.product
    summary = history_summary(listing.currency or "USD", listing.price_histories or [])

    last_seen = listing.last_scraped_at
    if last_seen is not None and last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    age_hours = (datetime.now(timezone.utc) - last_seen).total_seconds() / 3600 if last_seen else None
    from_browser = listing.scrape_layer_used == "BROWSER_EXTENSION"
    # A listing the server could not scrape (it only ever came from the user's browser) is refreshed when the user visits again; so is a stale one.
    needs_browser_refresh = bool(age_hours is None or (from_browser and age_hours >= 1) or age_hours >= 24)

    return {
        "is_tracked": True,
        "listing_id": listing.id,
        "pinned_size": __import__("app.services.variant_pin", fromlist=["read_sizes"]).read_sizes(listing.variants_json)[1],     # the size this listing is tracked at (the page is set to it before reading)
        "source_label": "your browser" if from_browser else "PriceHound server",
        "last_seen_at": last_seen.isoformat() if last_seen else None,
        "needs_browser_refresh": needs_browser_refresh,
        "product_id": product.id,
        "product_title": product.title,
        "current_price": listing.current_price,
        "currency": listing.currency or "USD",
        "in_stock": listing.in_stock,
        "store_name": listing.store.name if listing.store else "Store",
        "readings": summary["readings"],
        "first_seen_at": summary["first_seen_at"],
        "low_90d": summary["low_90d"],
        "dashboard_url": f"{settings.FRONTEND_URL.rstrip('/')}/products/{product.id}",
    }


class ExtensionCompareRow(BaseModel):
    store_name: str
    price: float
    currency: str
    read_at: Optional[str] = None
    source: str
    url: str


@router.get("/extension/compare", operation_id="get_extension_compare")
@limiter.limit("60/minute")
async def get_extension_compare(
    request: Request,
    url: str = Query(..., max_length=2048),
    _user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db),
):
    """
    The same product at other tracked stores, newest reading first, with HOW they were recognised as one product (barcode, manufacturer part number, or title
    only: the popup says which). Prices stay in their own currency; nothing is converted.
    """
    clean_url = clean_canonical_product_url(url.strip())
    if not clean_url:
        raise HTTPException(status_code=400, detail="URL parameter is required.")
    from app.services.gtin import valid_gtin
    from sqlalchemy.orm import selectinload

    listing = (await db.execute(
        select(StoreProduct).options(selectinload(StoreProduct.product).selectinload(Product.listings).selectinload(StoreProduct.store)).where(StoreProduct.url == clean_url)
    )).scalar_one_or_none()
    if not listing or not listing.product:
        return {"is_tracked": False, "matched_by": None, "others": [], "message": "This page is not tracked yet."}
    # How the listings of this product were recognised as one product, strongest first. A title-only link is shown, but labelled as such.
    if valid_gtin(listing.product.gtin):
        matched_by = "barcode"
    elif listing.product.mpn:
        matched_by = "model_number"
    else:
        matched_by = "title"

    others = []
    for other in listing.product.listings:
        if other.id == listing.id or not other.current_price or other.current_price <= 0:
            continue
        stamp = other.last_scraped_at
        if stamp is not None and stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        others.append((stamp or datetime.min.replace(tzinfo=timezone.utc), ExtensionCompareRow(
            store_name=other.store.name if other.store else "Store", price=other.current_price, currency=other.currency or "USD",
            read_at=stamp.isoformat() if other.last_scraped_at else None,
            source="your browser" if other.scrape_layer_used == "BROWSER_EXTENSION" else "PriceHound server", url=other.url)))
    others.sort(key=lambda t: t[0], reverse=True)
    notes = {
        "barcode": "Same product: the barcode matches. Newest reading first.",
        "model_number": "Same product: the manufacturer part number matches. Newest reading first.",
        "title": "Linked by title only (no barcode or model number was found on the pages). Check it is the same model before relying on it.",
    }
    return {"is_tracked": True, "matched_by": matched_by if others else None, "others": [r for _, r in others], "product_id": listing.product_id,
            "message": notes[matched_by] if others else "PriceHound has not found this product at another store yet."}
