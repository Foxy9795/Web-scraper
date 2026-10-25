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
from app.scraper.cascade import FORCE_FRESH, ScraperCascade
from app.services.image_resolver import is_valid_product_image_url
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

    async def scrape_single_listing(listing_obj):
        try:
            _fresh = FORCE_FRESH.set(True)   # the rescrape button wants the live page, not a cached copy
            try:
                scraped, layer = await asyncio.wait_for(cascade.scrape(listing_obj.url), timeout=RESCRAPE_TIMEOUT_SECONDS)
            finally:
                FORCE_FRESH.reset(_fresh)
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

        if scraped_data and (scraped_data.price or not scraped_data.in_stock or scraped_data.title):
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
                listing.variants_json = getattr(scraped_data, "variants_json", None) or listing.variants_json
                listing.scrape_error = None
                listing.scrape_success_count = (listing.scrape_success_count or 0) + 1

                # Record new telemetry price history point
                new_history = PriceHistory(
                    store_product_id=listing.id,
                    price=scraped_data.price,
                    currency=listing.currency,
                    scrape_layer=layer_used,
                    recorded_at=datetime.now(timezone.utc)
                )
                db.add(new_history)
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
