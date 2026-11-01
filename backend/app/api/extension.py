from app.scraper import page_type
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
    # The tracked listing this read was opened for (queue / "Read in my browser"). When that listing was pinned to a category page and the extension followed the
    # matching card to the product's own page, the listing takes the product page's address (after a title check).
    listing_id: Optional[int] = None
    # Offers read from Amazon's "See All Buying Options" panel after the extension clicked it (an ordinary shopper click): [{seller, price_text, condition}].
    other_offers: Optional[list] = Field(None, max_length=40)


from app.scraper.buying_options import lowest_new_offer as _lowest_new_offer  # noqa: E402,F401  (kept under its old name for tests)


async def _adopt_listing_address(db: AsyncSession, listing_id: int, new_url: str, domain: str, page_title: str) -> str:
    """A listing pinned to a category page (many products) takes the address of the product page the extension reached through the matching card, only when the
    product page's title is the same product as the tracked one (entity matcher, the same capacities) and the store is the same. Unknown beats a guess.
    Returns "n/a" (the listing is not pinned to a category page: nothing to do), "ok" (address taken) or "refused" (the page is not provably the tracked product)."""
    from app.scraper.entity_matcher import is_exact_entity_match
    from app.scraper.trust import is_listing_url
    listing = await db.get(StoreProduct, listing_id)
    if not listing or not is_listing_url(listing.url) or is_listing_url(new_url):
        return "n/a"
    if (urlparse(listing.url).hostname or "").lower().removeprefix("www.") != domain:
        return "refused"
    product = await db.get(Product, listing.product_id)
    if not product or not (product.title or "").strip():
        return "refused"
    _score, same = is_exact_entity_match(product.title, page_title)
    cap = lambda t: sorted(re.sub(r"\s+", "", m).lower() for m in re.findall(r"\d+\s?(?:gb|tb)", t or "", re.I))
    colours = lambda t: sorted(set(re.findall(r"\b(black|white|silver|blue|orange|red|green|gold|grey|gray|pink|purple|yellow|titanium|graphite|midnight|starlight|teal|bronze|cream|navy|beige|brown)\b", (t or "").lower())))
    if not same or cap(product.title) != cap(page_title) or colours(product.title) != colours(page_title):
        return "refused"      # another capacity or colour is another variant; a page title that does not name the tracked colour proves nothing
    taken = (await db.execute(select(StoreProduct.id).where(StoreProduct.url == new_url, StoreProduct.id != listing.id))).first()
    if taken:
        return "refused"
    listing.url = new_url
    await db.commit()
    return "ok"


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


_GONE_TITLE_RE = re.compile(r"(?:^|\W)(?:404|page not found|not found|seite nicht gefunden|page introuvable|p\u00e1gina no encontrada|pagina non trovata|pagina niet gevonden)(?:\W|$)", re.I)


def _page_is_gone(html: str) -> bool:
    """The store answered with its own "page not found": a short page whose title says so and which carries no product data."""
    m = re.search(r"<title[^>]*>(.*?)</title>", html[:60000], re.S | re.I)
    title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    if not title or not _GONE_TITLE_RE.search(title):
        # the title may be generic ("Oops!") while the visible page says it: a short page with "404" and "page not found" in its text and no product data
        body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html[:120000], flags=re.S | re.I)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).lower()
        if not (len(html) < 120000 and "404" in text and ("page not found" in text or "seite nicht gefunden" in text or "page introuvable" in text)):
            return False
    return '"@type":"Product"' not in html.replace(" ", "") and "add-to-cart" not in html.lower()


def _no_price_reason(html: str, url: str) -> str:
    """A listing/category address, or a page whose own markup says it is a collection or article, is not a product page; anything else just had no readable price."""
    from app.scraper.page_type import declares_non_product_page
    from app.scraper.trust import is_listing_url
    try:
        if is_listing_url(url) or declares_non_product_page(html, url):
            return "not_product_page"
    except Exception:
        logger.debug("page-type check failed while classifying a no-price ingest", exc_info=True)
    if _page_is_gone(html):
        return "page_gone"
    if "buybox-see-all-buying-choices" in html:
        return "no_featured_offer"      # Amazon shows no buy box, only "See All Buying Options"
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
    "page_gone": "Page gone (404): the store no longer has this page; the listing is removed.",
    "no_featured_offer": "Amazon shows no buy box for this item (only \"See All Buying Options\", other sellers). No price was saved and the stock is not stated.",
    "wrong_currency": "The page showed prices in another currency than this store's own (for example INR on amazon.co.uk), so no price was saved. Set the store's currency to its own.",
}


def _bare_host(url: str) -> str:
    return (urlparse(url or "").hostname or "").lower().removeprefix("www.")


async def _same_storefront_listings(db: AsyncSession, canonical_url: str, limit: int = 5):
    """The tracked listings that are THIS page: the exact address, or (Amazon) the same ASIN on the SAME storefront. One ASIN is sold on many Amazon countries, so the host is compared
    exactly (a substring test made amazon.com match amazon.com.br / .com.mx / .com.au) and a `/dp/<ASIN>` address with or without a query string is found."""
    asin = re.search(r"/dp/([A-Z0-9]{10})", canonical_url or "")
    if not asin:
        return (await db.execute(select(StoreProduct).where(StoreProduct.url == canonical_url).limit(limit))).scalars().all()
    host = _bare_host(canonical_url)
    candidates = (await db.execute(select(StoreProduct).where(StoreProduct.url.like(f"%/dp/{asin.group(1)}%")).limit(50))).scalars().all()
    return [l for l in candidates if _bare_host(l.url) == host][:limit]


async def _note_failed_read(db: AsyncSession, canonical_url: str, reason: str, html: str = "") -> None:
    """A read that found no price still happened: the tracked listing records when and why, keeps its last price, and stops looking 'still reading' on the dashboard."""
    try:
        rows = await _same_storefront_listings(db, canonical_url)
        for listing in rows:
            if reason == "page_gone":
                # owner's rule (2026-10-30): a store's own 404 page does not come back; the listing is removed at once (the store stays, the removal is logged), and a
                # product left with no listing at all is removed too
                from app.services import store_ban
                store_ban.log_removal(listing, "page_gone_404")
                product_id = listing.product_id
                logger.info("Listing %s: the store answered 404; the listing is removed", listing.id)
                await db.delete(listing)
                await db.flush()
                left = (await db.execute(select(StoreProduct.id).where(StoreProduct.product_id == product_id).limit(1))).first()
                if left is None:
                    gone = await db.get(Product, product_id)
                    if gone is not None:
                        await db.delete(gone)
                continue
            if reason in ("no_featured_offer", "out_of_stock"):
                listing.in_stock = False
                listing.stock_status = "out_of_stock"
                listing.availability_detail = reason
                listing.scrape_error = None
                listing.scrape_layer_used = "BROWSER_EXTENSION"
                listing.last_scraped_at = datetime.now(timezone.utc)
                if html:
                    _keep_ratings(listing, None, html)
                continue
            listing.last_scraped_at = datetime.now(timezone.utc)
            listing.scrape_error = _FAILED_READ_TEXT.get(reason, _FAILED_READ_TEXT["no_price"])
            if html:
                _keep_ratings(listing, None, html)      # a page with no price (out of stock, no buy box) still states its rating and review count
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


_OOS_WORDS = ("currently unavailable", "out of stock", "temporarily out of stock", "ausverkauft", "nicht lieferbar", "en rupture de stock", "derzeit nicht verfügbar", "no featured offers available",
              "tijdelijk niet op voorraad", "momenteel niet verkrijgbaar", "niet leverbaar", "niet op voorraad", "no disponible temporalmente", "non disponibile", "não disponível")


def _visibly_unavailable(html: str) -> bool:
    """Out-of-stock wording the shopper can SEE and no active add-to-cart control. The raw page also carries these words in scripts, hidden templates and other variants' labels, and
    "See All Buying Options" (buybox-see-all-buying-choices) is not out of stock at all."""
    try:
        from bs4 import BeautifulSoup

        from app.scraper.stock_signals import page_says_unavailable
        return page_says_unavailable(BeautifulSoup(html, "html.parser"), _OOS_WORDS)
    except Exception:
        logger.debug("visible-stock check failed", exc_info=True)
        return False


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

    from app.services import store_ban
    if store_ban.looks_banned(html):
        store_ban.mark(ingest_domain, "the store's own 'Access is temporarily restricted' page was read in the owner's browser")
        return ExtensionIngestResponse(success=False, reason="banned", error="This store has blocked the address. It will not be contacted again for 14 days.")

    # A bot-check page the browser was still showing (Hoka's DataDome "browser verification" is a 2 KB page that turns into the product page a second later) is not a
    # product page: nothing is read from it and the listing is left as it was.
    _low = html[:20000].lower()
    if len(html) < 20000 and any(m in _low for m in ("captcha-delivery", "datadome", "px-captcha", "cf-chl", "challenge-platform", "just a moment", "_incapsula_", "cf-turnstile")):
        return ExtensionIngestResponse(success=False, reason="challenge", error="The store was still showing its check when the page was read. Open the page, let it finish loading, then read it again.")

    # 1. The same extraction pipeline and trust gate as a server scrape, on the HTML the user's own browser rendered.
    cascade = ScraperCascade()
    scraped_data, _tag = cascade.extract_from_rendered_html(html, canonical_url, payload.other_offers)
    if payload.listing_id and scraped_data is not None and (scraped_data.title or "").strip() and scraped_data.price and scraped_data.price > 0:
        if await _adopt_listing_address(db, payload.listing_id, canonical_url, ingest_domain, scraped_data.title) == "refused":
            await _note_failed_read(db, canonical_url, "not_product_page")
            return ExtensionIngestResponse(success=False, reason="not_product_page", error="The matching card's page is not provably the tracked product (title, capacity or colour differs), so nothing was stored.")
    selected_size = None
    if isinstance(payload.selected_options, dict) and isinstance(payload.selected_options.get("size"), str):
        selected_size = payload.selected_options["size"][:16]
    if scraped_data is not None:
        scraped_data.selected_size = selected_size       # judged against the pinned size by `persist_scraped`
    from app.services import data_hoard
    data_hoard.note_page(canonical_url, ingest_domain, html)      # only when Store all scraped data is on
    from app.services.page_archive import archive_rendered_page
    _priced = bool(scraped_data and scraped_data.price and scraped_data.price > 0)
    archive_rendered_page(canonical_url, html, "priced" if _priced else "noprice", reason=None if _priced else _no_price_reason(html, canonical_url))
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

    _is_oos = bool(
        (scraped_data and not (scraped_data.price and scraped_data.price > 0) and scraped_data.in_stock is False)
        or (
            (not scraped_data or not scraped_data.price or scraped_data.price <= 0)
            and not page_type.looks_like_listing(html, canonical_url)
            and _visibly_unavailable(html)
        )
    )
    if _is_oos and (not scraped_data or not (scraped_data.price and scraped_data.price > 0)):
        try:
            rows = await _same_storefront_listings(db, canonical_url)       # the SAME storefront only: a read of amazon.com says nothing about amazon.it
            if rows:
                for listing in rows:
                    listing.in_stock = False
                    listing.stock_status = "out_of_stock"
                    listing.scrape_layer_used = "BROWSER_EXTENSION"
                    listing.scrape_error = None
                    listing.last_scraped_at = datetime.now(timezone.utc)
                await db.commit()
                product = (await db.execute(select(Product).where(Product.id == rows[0].product_id))).scalars().first()
                _archive_ingested_page(rows[0].product_id, canonical_url, html, ingest_domain)
                return ExtensionIngestResponse(
                    success=True,
                    product_id=rows[0].product_id,
                    listing_id=rows[0].id,
                    title=product.title if product else (payload.title or "Product"),
                    price=rows[0].current_price,
                    currency=rows[0].currency,
                    reason="out_of_stock",
                )
        except Exception:
            logger.debug("Failed to record out of stock confirmation from browser", exc_info=True)
    if not scraped_data or not scraped_data.price or scraped_data.price <= 0:
        # If Amazon or international storefront rendered in user's display currency, convert and accept
        from app.services.currency import explicit_currency, infer_currency_from_domain_or_text, convert_for_storage as convert_currency, has_exchange_rate
        from app.scraper.base_parser import parse_numeric_price, ScrapedData
        expected_cur = infer_currency_from_domain_or_text(ingest_domain, "")
        m_cur = re.search(r'priceToPay[^>]*>.{0,400}?a-price-symbol">([^<]{1,6})</span><span class="a-price-whole">([\d,.]+)(?:<span class="a-price-fraction">(\d+)</span>)?', html, re.S)
        if m_cur and expected_cur:
            shown_cur = explicit_currency(m_cur.group(1))
            val_str = m_cur.group(2) + ('.' + m_cur.group(3) if m_cur.group(3) else '')
            raw_p = parse_numeric_price(val_str)
            if raw_p and raw_p > 0 and shown_cur:
                if shown_cur != expected_cur and has_exchange_rate(shown_cur) and has_exchange_rate(expected_cur):
                    conv = convert_currency(raw_p, shown_cur, expected_cur)
                    if conv and conv > 0:
                        if not scraped_data:
                            scraped_data = ScrapedData(url=canonical_url)
                        scraped_data.price = round(conv, 2)
                        scraped_data.currency = expected_cur
                        # stock stays as the page stated it (unknown): a price block is not a statement that the item can be bought
                        if not scraped_data.title:
                            scraped_data.title = (payload.title or "").strip()
                elif shown_cur == expected_cur:
                    if not scraped_data:
                        scraped_data = ScrapedData(url=canonical_url)
                    scraped_data.price = raw_p
                    scraped_data.currency = expected_cur

    if not scraped_data or not scraped_data.price or scraped_data.price <= 0:
        no_price_reason = _no_price_reason(html, canonical_url)
        await _note_failed_read(db, canonical_url, no_price_reason, html)
        return ExtensionIngestResponse(
            success=False,
            reason=no_price_reason,
            error="Could not confirm a price for a single product on this page. Open the product's own page (not a category, search or promo page) and try again."
        )
    if len((scraped_data.title or "").strip()) < 3:
        return ExtensionIngestResponse(success=False, error="Could not read a product title on this page, so it was not tracked. Open the product's own page and try again.")

    # 2. The same persistence as a server scrape: price-sanity hold, stock only when the page stated it, offer details, canonical listing URL.
    _server_read = None
    _before = None
    try:        # what the SERVER last read for this listing, kept before the browser read overwrites it (accuracy record: services/read_pairs.py)
        _prior = (await db.execute(select(StoreProduct).where(StoreProduct.url == canonical_url).limit(1))).scalars().first()
        if _prior is not None:
            _before = (_prior.current_price, bool(_prior.in_stock), _prior.currency)      # for the alert check below
        if _prior is not None and _prior.current_price and (_prior.scrape_layer_used or "") != "BROWSER_EXTENSION":
            _server_read = (float(_prior.current_price), _prior.currency, _prior.scrape_layer_used, _prior.last_scraped_at)
    except Exception:
        logger.debug("prior server reading not looked up", exc_info=True)
    try:
        product, listing, _layer = await ProductIngestionService.persist_scraped(db, canonical_url, ingest_domain, scraped_data, "BROWSER_EXTENSION")
    except ValueError as exc:
        return ExtensionIngestResponse(success=False, error=str(exc))
    if _server_read:
        from app.services import read_pairs
        read_pairs.note_pair(ingest_domain, canonical_url, _server_read[0], _server_read[1], _server_read[2], _server_read[3], scraped_data.price, scraped_data.currency)
    if _before is not None:
        # A drop or a restock that only the owner's browser sees (a store the server cannot read) used to alert nobody: alerts ran only in the scheduler. Same rules, same function.
        try:
            old_price, old_in_stock, old_currency = _before
            new_in_stock = bool(listing.in_stock)
            if listing.current_price != old_price or new_in_stock != old_in_stock:
                from app.services.alert_dispatch import evaluate_alerts
                async with db.begin_nested():       # a savepoint: a failure in the alert check can never disturb the reading that was just saved
                    await evaluate_alerts(
                        db, product, listing, old_price=old_price, old_in_stock=old_in_stock, new_price=listing.current_price, new_in_stock=new_in_stock,
                        stock_known=(listing.stock_status or "unknown") in ("in_stock", "out_of_stock"), price_stated=bool(scraped_data.price and scraped_data.price > 0),
                        currency_changed=bool(old_currency and listing.currency and old_currency.upper() != listing.currency.upper()),
                        mrp=scraped_data.original_price, discount_pct=listing.discount_percent)
                await db.commit()
        except Exception:
            logger.warning("alert check after a browser reading failed", exc_info=True)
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
            and_(StoreProduct.in_stock.is_(False), or_(StoreProduct.stock_status.is_(None), StoreProduct.stock_status.in_(("unknown", "unconfirmed"))), or_(StoreProduct.scrape_layer_used.is_(None), StoreProduct.scrape_layer_used != "BROWSER_EXTENSION"), StoreProduct.last_scraped_at < unverified_cutoff),     # only ambiguous or unconfirmed stock
        ))
        .order_by(StoreProduct.scrape_error.is_(None), unverified.desc(), StoreProduct.last_scraped_at.asc())
        .limit(limit)
    )).scalars().all()
    from app.services import store_ban
    rows = [r for r in rows if not store_ban.is_banned(r.url)]      # a store that banned the address is never queued again
    return [
        ExtensionDueItem(listing_id=r.id, url=r.url, last_scraped_at=r.last_scraped_at,
                         product_id=r.product_id, product_title=(r.product.title if r.product else None), store_name=(r.store.name if r.store else None),
                         reason="server_failed" if r.scrape_error else ("never_read" if r.last_scraped_at is None else ("unverified" if r.price_source in UNVERIFIED_SOURCES else ("stock_unconfirmed" if (r.in_stock is False and r.stock_status in (None, "unknown", "unconfirmed") and (r.scrape_layer_used is None or r.scrape_layer_used != "BROWSER_EXTENSION")) else "stale"))))
        for r in rows
    ]


class VerifierStatus(BaseModel):
    waiting: int
    tried: int
    confirmed: int
    left_for_browser: int
    next_run_at: Optional[datetime] = None


@router.get("/extension/read-pairs", operation_id="get_extension_read_pairs")
@limiter.limit("30/minute")
async def get_read_pairs(request: Request, _user: User = Depends(get_current_user_or_api_key)):
    """How often the server's reading of a page matched the owner's own browser reading of the same listing (per store, with 95% intervals)."""
    from app.services import read_pairs
    return read_pairs.summarize(read_pairs.load_pairs())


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
    needs_browser_refresh = True      # owner's feature (2026-10-30): opening a TRACKED page reads it (the extension throttles to once per 10 minutes per page); no other page is ever read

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
