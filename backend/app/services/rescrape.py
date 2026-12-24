"""Re-reads every store listing of one product (the "Re-scrape now" button and its background job).

Each store is applied and committed as soon as its scrape finishes, and announced through `on_event`, so the dashboard can show stores arriving instead of
one wait at the end. The price-sanity gate, stock rules and offer-detail rules are the same as the scheduler's.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import DataSource
from app.models.price_history import PriceHistory
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.scraper import offer_details
from app.scraper.cascade import FORCE_FRESH, URL_ONLY, ScraperCascade
from app.services.image_resolver import is_valid_product_image_url
from app.services import variant_pin
from app.services.price_readings import record_price_reading
from app.services.price_sanity import is_price_anomalous, recent_trusted_prices
from app.services.stock_events import note_stock

logger = logging.getLogger("pricehound.rescrape")

RESCRAPE_TIMEOUT_SECONDS = 90.0   # per store; the cascade can take a minute when it has to fall back to a browser layer


async def rescrape_product(db: AsyncSession, product_id: int, on_event: Optional[Callable[[Dict[str, Any]], None]] = None) -> Optional[Dict[str, Any]]:
    """Returns the summary dict, or None when the product does not exist."""
    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store),
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    ).where(Product.id == product_id)
    res = await db.execute(stmt)
    product = res.scalar_one_or_none()

    if not product:
        return None

    if not product.listings:
        return {
            "status": "success",
            "product_id": product_id,
            "refreshed_count": 0,
            "failed_count": 0,
            "message": "No store listings linked to this product."
        }

    cascade = ScraperCascade()
    seen_pages: Dict[int, str] = {}      # listing id -> the raw page the price was read from (archive hook; filled in the scraping task, used after the reading is accepted)

    async def scrape_single_listing(listing_obj):
        try:
            _fresh = FORCE_FRESH.set(True)
            try:
                scraped, layer = await asyncio.wait_for(cascade.scrape(listing_obj.url), timeout=RESCRAPE_TIMEOUT_SECONDS)
            finally:
                FORCE_FRESH.reset(_fresh)
            try:
                from app.services import archive_hooks
                if archive_hooks.enabled() and scraped is not None and getattr(scraped, "price", None):
                    seen_pages[listing_obj.id] = archive_hooks.current_scrape_page(scraped)
            except Exception:
                logger.debug("archive page capture failed", exc_info=True)
            return listing_obj, scraped, layer, None
        except asyncio.TimeoutError:
            return listing_obj, None, "FAILED", f"The store did not answer within {int(RESCRAPE_TIMEOUT_SECONDS)} seconds. It may block automatic reads: open its page with the PriceHound extension on to refresh the price."
        except Exception as err_exc:
            return listing_obj, None, "FAILED", (str(err_exc) or type(err_exc).__name__)

    tasks = [scrape_single_listing(l) for l in product.listings]
    emit = on_event or (lambda event: None)
    emit({"type": "start", "total": len(tasks)})

    async def completed():
        """Each store's result as it arrives; the previous one is committed (and announced) once the loop has applied it."""
        for fut in asyncio.as_completed(tasks):
            item = await fut
            yield item
            await db.commit()
            listing_done = item[0]
            emit({
                "type": "store_done",
                "store": listing_done.store.name if listing_done.store else "Store",
                "price": listing_done.current_price,
                "currency": listing_done.currency,
                "in_stock": listing_done.in_stock,
                "stock_status": listing_done.stock_status,
                "error": listing_done.scrape_error,
                "url": listing_done.url,
            })

    refreshed_count = 0
    failed_count = 0
    results_detail = []

    async for listing, scraped_data, layer_used, err in completed():
        listing.last_scraped_at = datetime.now(timezone.utc)
        listing.scrape_attempt_count = (listing.scrape_attempt_count or 0) + 1
        # `scrape_layer_used` names the layer behind the price this listing HOLDS. A failed attempt must not overwrite it with
        # "FAILED": the stored price is still the last good reading; the failure is recorded in `scrape_error`.

        if err:
            failed_count += 1
            listing.scrape_error = err
            results_detail.append({
                "store": listing.store.name if listing.store else "Store",
                "status": "failed",
                "reason": err
            })
            continue

        # A re-read never downgrades a reading taken from the store's own page to one a search card or third-party reader produced.

        if scraped_data and listing.price_source in ("PAGE_DOM", "PAGE_STRUCTURED", "OFFICIAL_API") and getattr(scraped_data, "price_source", None) in ("SEARCH_CARD", "THIRD_PARTY_READER"):

            failed_count += 1

            if listing.scrape_layer_used != "BROWSER_EXTENSION":
                listing.scrape_error = "Only an unverified source answered (a search card or a third-party reader); the stored page-read price is kept"

            results_detail.append({"store": listing.store.name if listing.store else "Store", "status": "failed", "reason": listing.scrape_error})

            continue

        if scraped_data and (scraped_data.price or not scraped_data.in_stock or scraped_data.title):
            try:      # additive archive hook: every image this store showed, in its order (images/index.json)
                from app.services import archive_hooks
                archive_hooks.note_images(product.id, scraped_data.image_candidates or ([scraped_data.image_url] if scraped_data.image_url else []),
                                          store=listing.store.domain if listing.store else None, source="rescrape")
            except Exception:
                logger.debug("archive image hook failed", exc_info=True)
            if scraped_data.image_candidates:
                # One store's gallery must not replace a fuller one from another store: keep the longer gallery of the two (the setter drops duplicates).
                from app.services.image_resolver import dedupe_images
                fresh = dedupe_images(scraped_data.image_candidates)
                if len(fresh) > len(product.images_list) or not product.images_list:
                    product.images_list = fresh
            elif scraped_data.image_url and is_valid_product_image_url(scraped_data.image_url):
                if not product.image_url or "productimage" in scraped_data.image_url.lower() or "media-amazon" in scraped_data.image_url.lower():
                    product.image_url = scraped_data.image_url
                    if not product.images_list:
                        product.images_list = [scraped_data.image_url]

            # The listing stays on the variant (colour / capacity / size) it was tracked with: a page that now shows another one is held, and one that no longer
            # states it is kept but labelled "variant unconfirmed". A listing tracked before pins existed is pinned from its own URL only (never guessed from titles).
            variant_state = "confirmed"
            if scraped_data.price and scraped_data.price > 0:
                pin = variant_pin.read_pin(listing.variants_json)
                if pin is None:
                    legacy = variant_pin.identity(None, listing.url)
                    if legacy["params"] or legacy["asin"]:
                        listing.variants_json = variant_pin.with_pin(listing.variants_json, None, listing.url)
                        pin = variant_pin.read_pin(listing.variants_json)
                variant_state, variant_why = variant_pin.verdict(pin, scraped_data.title, getattr(scraped_data, "resolved_url", None) or listing.url)
                if variant_state == "mismatch":
                    listing.variants_json = variant_pin.set_status(listing.variants_json, "mismatch", variant_why)
                    listing.scrape_error = f"Variant changed: {variant_why}. The price of the tracked variant is kept."
                    failed_count += 1
                    results_detail.append({"store": listing.store.name if listing.store else "Store", "status": "failed", "reason": listing.scrape_error})
                    continue

            if scraped_data.price and scraped_data.price > 0 and is_price_anomalous(listing.current_price, scraped_data.price, await recent_trusted_prices(db, listing.id)):
                # Implausible jump (likely a parsing slip): keep the trusted price, record the reading as flagged.
                db.add(PriceHistory(
                    store_product_id=listing.id,
                    price=scraped_data.price,
                    currency=scraped_data.currency or listing.currency or "USD",
                    data_source=DataSource.FLAGGED_ANOMALY,
                    scrape_layer=layer_used,
                    recorded_at=datetime.now(timezone.utc)
                ))
                listing.scrape_error = "Price change held for confirmation (implausible jump)"
                failed_count += 1
                results_detail.append({
                    "store": listing.store.name if listing.store else "Store",
                    "status": "failed",
                    "reason": "Scraped price differs implausibly from the last known price and was held for confirmation"
                })
                continue

            if scraped_data.price and scraped_data.price > 0:
                stock_before = listing.in_stock
                listing.current_price = scraped_data.price
                listing.scrape_layer_used = layer_used
                listing.currency = scraped_data.currency or listing.currency
                # A stale list price must not outlive the sale it belonged to: take the page's current one (or "no markdown").
                listing.original_price = scraped_data.original_price or scraped_data.price
                if getattr(scraped_data, "in_stock_known", True):
                    listing.in_stock = scraped_data.in_stock
                    await note_stock(db, listing.id, scraped_data.in_stock, getattr(scraped_data, "availability_detail", None) if not scraped_data.in_stock else None)
                listing.stock_status = getattr(scraped_data, "stock_status", None) or listing.stock_status
                offer_details.copy_to_listing(listing, scraped_data)
                # where the page was rendered for, and whether it said it cannot be delivered there (a priced reading with no such notice clears an older one)
                listing.ships_to_location = getattr(scraped_data, "ships_to_location", None)
                listing.location_used = getattr(scraped_data, "location_used", None) or listing.location_used
                fresh_variants = getattr(scraped_data, "variants_json", None) or listing.variants_json
                listing.variants_json = variant_pin.carry_pin(fresh_variants, listing.variants_json, variant_state)
                if variant_state == "unconfirmed":
                    listing.variants_json = variant_pin.set_status(listing.variants_json, "unconfirmed", variant_why)
                listing.scrape_error = None
                listing.scrape_success_count = (listing.scrape_success_count or 0) + 1

                if scraped_data.rating is not None:
                    listing.rating = scraped_data.rating
                if scraped_data.review_count is not None:
                    listing.review_count = scraped_data.review_count

                # Shared rule with the scheduler: a row on change or after 24 h, otherwise the last row is extended.
                await record_price_reading(
                    db, listing.id, scraped_data.price, listing.currency,
                    scrape_layer=layer_used, stock_changed=(stock_before != listing.in_stock),
                )
                try:      # additive archive hook: queued, never raises, never blocks
                    from app.services import archive_hooks
                    archive_hooks.note_page(product.id, listing.url, seen_pages.pop(listing.id, ""), layer=layer_used, kind="rescrape",
                                            domain=listing.store.domain if listing.store else None, observed_at=listing.last_scraped_at.isoformat())
                except Exception:
                    logger.debug("archive page hook failed", exc_info=True)
            else:
                # No price on the page. Only a page that STATES the item is unavailable makes it out of stock; a parse gap keeps the last known
                # stock and is reported as unreadable (a missing price is not evidence of "out of stock").
                if getattr(scraped_data, "in_stock_known", False) and scraped_data.in_stock is False:
                    listing.scrape_layer_used = layer_used
                    listing.in_stock = False
                    listing.stock_status = getattr(scraped_data, "stock_status", None) or "out_of_stock"
                    await note_stock(db, listing.id, False, getattr(scraped_data, "availability_detail", None))
                    listing.scrape_error = None
                else:
                    listing.scrape_error = f"Page read via {layer_used} but no price could be read from it"

            refreshed_count += 1
            results_detail.append({
                "store": listing.store.name if listing.store else "Store",
                "status": "success",
                "price": listing.current_price,
                "currency": listing.currency,
                "in_stock": listing.in_stock,
                "layer": layer_used
            })
        else:
            failed_count += 1
            listing.scrape_error = f"Unextractable via {layer_used}"
            results_detail.append({
                "store": listing.store.name if listing.store else "Store",
                "status": "failed",
                "reason": f"Unable to extract price/stock via {layer_used}"
            })

    await db.commit()

    return {
        "status": "success",
        "product_id": product_id,
        "refreshed_count": refreshed_count,
        "failed_count": failed_count,
        "details": results_detail
    }
