import asyncio

import json

from app.services.stock_inference import effective_stock_status
from app.scraper.provenance import witness_from_json

import logging

import time

from datetime import datetime, timezone

from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from fastapi.responses import StreamingResponse

from pydantic import BaseModel, Field

from sqlalchemy import select, or_

from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.orm import selectinload



from app.core.database import get_db, async_session_factory

from app.core.rate_limit import limiter

from app.models.product import Product

from app.models.store import Store

from app.models.store_product import StoreProduct

from app.models.price_history import PriceHistory

from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode

from app.scraper import offer_details

from app.scraper.cascade import FORCE_FRESH, ScraperCascade

from app.scraper.variant_matrix import extract_variant_matrix

from app.scraper.offer_extras import extract_offer_extras

from app.scraper.entity_invariants import conflict as product_conflict, explain_conflict

from app.services.deal_metrics import compute_listing_deal_metrics

from app.services.currency import convert_currency, format_price

from app.services.store_registry import find_store_by_domain, extract_domain_from_url

from app.services.image_resolver import is_valid_product_image_url, is_safe_url_host_async

from app.services.product_ingestion import ProductIngestionService

from app.services.product_identity import infer_category_and_brand

from app.services.variants_store import payload_from_snapshot as variants_payload_from_snapshot, snapshot_from_html as variants_snapshot_from_html

from app.services.rescrape import rescrape_product, RESCRAPE_TIMEOUT_SECONDS  # noqa: F401  (the timeout is re-exported for callers of this module)

from app.services.price_sanity import is_price_anomalous, trusted_histories, recent_trusted_prices

from app.api.auth import get_current_user, require_admin_user

from app.models.user import User



logger = logging.getLogger("pricehound.api.products")



router = APIRouter(prefix="/products", tags=["Products"])



# Thread-safe Bounded In-Memory Cache with TTL Eviction

_PRODUCTS_CACHE: Dict[str, Any] = {}

_PRODUCTS_CACHE_MAX_ENTRIES = 500

_PRODUCTS_CACHE_TTL = 30.0  # 30 seconds





def invalidate_products_cache():

    global _PRODUCTS_CACHE

    _PRODUCTS_CACHE.clear()





def set_cached_product_response(key: str, data: Any):

    global _PRODUCTS_CACHE

    import time

    now = time.time()

    # Prune expired or old entries if capacity is reached

    if len(_PRODUCTS_CACHE) >= _PRODUCTS_CACHE_MAX_ENTRIES:

        expired = [k for k, v in _PRODUCTS_CACHE.items() if now - v["timestamp"] > _PRODUCTS_CACHE_TTL]

        for k in expired:

            _PRODUCTS_CACHE.pop(k, None)

        if len(_PRODUCTS_CACHE) >= _PRODUCTS_CACHE_MAX_ENTRIES:

            _PRODUCTS_CACHE.clear()

    _PRODUCTS_CACHE[key] = {"data": data, "timestamp": now}





from app.core.datetime_utils import format_utc_iso









# Schemas

class BulkImportRequestSchema(BaseModel):

    urls: List[str] = Field(..., min_length=1, max_length=25)





class AddProductByUrlSchema(BaseModel):

    url: str = Field(..., min_length=8, max_length=2048)





async def _get_or_create_store(db: AsyncSession, domain: str) -> Store:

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





@router.get("/")

@limiter.limit("120/minute")

async def list_products(

    request: Request,

    q: Optional[str] = Query(None, description="Search term across title and brand"),

    category: Optional[str] = Query(None, description="Filter by category"),

    currency: str = Query("USD", description="Target display currency"),

    limit: int = Query(1000, ge=1, le=2000),

    offset: int = Query(0, ge=0),

    db: AsyncSession = Depends(get_db)

):

    import time

    cache_key = f"products_{q}_{category}_{currency}_{limit}_{offset}"

    now = time.time()



    if cache_key in _PRODUCTS_CACHE:

        entry = _PRODUCTS_CACHE[cache_key]

        if now - entry["timestamp"] < _PRODUCTS_CACHE_TTL:

            return entry["data"]



    stmt = select(Product).options(

        selectinload(Product.listings).selectinload(StoreProduct.store),

        selectinload(Product.listings).selectinload(StoreProduct.price_histories)

    )



    if q:

        search_term = f"%{q.strip()}%"

        stmt = stmt.where(or_(Product.title.ilike(search_term), Product.brand.ilike(search_term)))



    if category and category != "All":

        stmt = stmt.where(Product.category.ilike(category.strip()))



    stmt = stmt.offset(offset).limit(limit)

    res = await db.execute(stmt)

    products = res.scalars().all()



    output = []

    for p in products:

        valid_listings = [l for l in p.listings if l.current_price and l.current_price > 0 and l.in_stock]

        if not valid_listings:

            valid_listings = [l for l in p.listings if l.current_price and l.current_price > 0]

        new_only = [l for l in valid_listings if (l.condition or "new") not in ("used", "refurbished")]

        if new_only:

            valid_listings = new_only        # a used or refurbished copy is never "the lowest price" while a new one is on sale

        # The catalog card names the same store the product page does: a price only a search card showed, a row whose last read failed, or one that missed the latest
        # reads by a day or more is not "the price" while a current reading exists (a stale Alternate Germany row headlined the iPhone at $322).
        def _read_at(l):
            t_ = l.last_scraped_at
            return t_.replace(tzinfo=None) if t_ is not None else None
        _times = [_read_at(l) for l in p.listings if _read_at(l) is not None]
        _newest = max(_times) if _times else None
        trusted = [l for l in valid_listings
                   if l.price_source not in ("THIRD_PARTY_READER", "SEARCH_CARD") and not (l.scrape_error or "").strip()
                   and (_newest is None or (_read_at(l) is not None and (_newest - _read_at(l)).total_seconds() <= 6 * 3600))]
        if trusted:
            valid_listings = trusted

        confirmed = [l for l in valid_listings if getattr(l, "availability_detail", None) != "conflicting"]

        if confirmed:

            valid_listings = confirmed       # a store whose own data disagrees on stock is not the reference price (the detail page applies the same rule)

        best_price = None

        best_listing = None



        for l in valid_listings:

            norm_price = convert_currency(l.current_price, l.currency, currency)

            if norm_price is None:      # no exchange rate to the display currency: cannot be ranked against the others

                continue

            if best_price is None or norm_price < best_price:

                best_price = norm_price

                best_listing = l



        if best_listing is None and valid_listings:

            # Nothing converts to the display currency (e.g. a RUB-only product): show the cheapest listing quoted in one currency as its

            # native price. `best_price` stays None so no converted figure is implied; `native_price` / `native_currency` carry the amount.

            first_currency = valid_listings[0].currency

            best_listing = min((l for l in valid_listings if l.currency == first_currency), key=lambda l: l.current_price)



        deal_metrics = None

        if best_listing:

            deal_metrics = compute_listing_deal_metrics(

                best_listing.current_price,

                best_listing.original_price,

                best_listing.currency,

                best_listing.price_histories,

                target_currency=currency

            )



        has_in_stock = any(bool(l.in_stock) for l in p.listings if l.current_price and l.current_price > 0)

        output.append({

            "id": p.id,

            "title": p.title,

            "canonical_name": p.title,

            "canonical_slug": p.canonical_slug,

            "brand": p.brand,

            "category": p.category,

            "image_url": p.image_url,

            "images": p.images_list,

            "store_count": len(p.listings),

            "stores_count": len(p.listings),

            "store_name": best_listing.store.name if (best_listing and best_listing.store) else "Retailer",

            "store_domain": best_listing.store.domain if (best_listing and best_listing.store) else "",

            "store_slug": best_listing.store.slug if (best_listing and best_listing.store) else "",

            "store_tier": best_listing.store.tier.value if (best_listing and best_listing.store) else "tier_b",

            "stock_count": 2 if has_in_stock else 0,

            "best_price": best_price,

            "currency": currency,

            "in_stock": has_in_stock,

            "formatted_best_price": (

                format_price(best_price, currency) if best_price

                else format_price(best_listing.current_price, best_listing.currency) if best_listing

                else "N/A"

            ),

            # `original_price` is in the display currency like `best_price` (None when it cannot be converted); the store's own amount is `native_original_price`.

            "original_price": convert_currency(best_listing.original_price, best_listing.currency, currency) if (best_listing and best_listing.original_price) else None,

            "original_price_converted": convert_currency(best_listing.original_price, best_listing.currency, currency) if (best_listing and best_listing.original_price) else None,

            "native_price": best_listing.current_price if best_listing else None,

            "native_original_price": best_listing.original_price if best_listing else None,

            "native_currency": best_listing.currency if best_listing else "USD",

            "display_currency": currency,

            "deal_rating": deal_metrics["deal_rating"] if deal_metrics else "UNAVAILABLE",

            "discount_percent": deal_metrics["discount_percent"] if deal_metrics else 0.0,

            "is_lowest_in_90_days": deal_metrics["is_lowest_in_90_days"] if deal_metrics else False,

            "is_all_time_low": deal_metrics["is_all_time_low"] if deal_metrics else False,

            "price_history_preview": [

                p for p in (

                    convert_currency(h.price, h.currency, currency)

                    for h in sorted(trusted_histories(best_listing.price_histories), key=lambda x: x.recorded_at)

                ) if p is not None      # a reading in a currency with no exchange rate is left out, not shown as a converted figure

            ] if (best_listing and best_listing.price_histories) else [],

        })



    response_data = {"products": output, "count": len(output), "currency": currency}

    _PRODUCTS_CACHE[cache_key] = {"data": response_data, "timestamp": now}

    return response_data







@router.get("/{product_id}")

@limiter.limit("120/minute")

async def get_product_detail(

    request: Request,

    product_id: int,

    currency: str = Query("USD", description="Display currency for pricing metrics"),

    db: AsyncSession = Depends(get_db)

):

    stmt = select(Product).options(

        selectinload(Product.listings).selectinload(StoreProduct.store),

        selectinload(Product.listings).selectinload(StoreProduct.price_histories),

        selectinload(Product.listings).selectinload(StoreProduct.reviews)

    ).where(Product.id == product_id)



    res = await db.execute(stmt)

    product = res.scalar_one_or_none()



    if not product:

        raise HTTPException(status_code=404, detail="Product not found")



    listings_out = []

    all_histories_out = []



    for idx, l in enumerate(product.listings):

        is_primary = (idx == 0 or l.scrape_layer_used != "cross_store_discovery")

        norm_price = convert_currency(l.current_price, l.currency, currency) if l.current_price else None

        

        # If original_price was not scraped as higher, default MRP to current_price

        orig_price_val = l.original_price if (l.original_price and l.original_price > 0) else l.current_price

        norm_orig_price = convert_currency(orig_price_val, l.currency, currency) if orig_price_val else norm_price

        

        deal_metrics = compute_listing_deal_metrics(

            l.current_price,

            l.original_price,

            l.currency,

            l.price_histories,

            target_currency=currency

        )



        listings_out.append({

            "id": l.id,

            "store_name": l.store.name if l.store else "Retailer",

            "store_domain": l.store.domain if l.store else "",

            "store_tier": l.store.tier.value if l.store else "tier_b",

            "url": l.url,

            "native_price": l.current_price,

            "native_original_price": orig_price_val,

            "native_currency": l.currency,

            "converted_price": norm_price,

            "converted_original_price": norm_orig_price,

            "discount_percent": (deal_metrics["discount_percent"] if deal_metrics else 0.0) if l.in_stock is not False else None,      # an unavailable row shows no discount ("—"), not a 0% next to a struck-through list price

            "display_currency": currency,

            "in_stock": l.in_stock,

            "is_primary": is_primary,

            "data_source": l.data_source.value,  # PROVENANCE INVARIANT

            "scrape_layer_used": l.scrape_layer_used,

            "scrape_error": l.scrape_error,      # set when the LATEST attempt failed; the listing still shows its last good price
            "variant_status": __import__("app.services.variant_pin", fromlist=["read_status"]).read_status(l.variants_json)[0],   # confirmed | unconfirmed | mismatch | null (no variant pinned)
            "variant_label": __import__("app.services.variant_pin", fromlist=["read_status"]).read_status(l.variants_json)[1],
            "variant_note": __import__("app.services.variant_pin", fromlist=["read_note"]).read_note(l.variants_json),
            "size_options": __import__("app.services.variant_pin", fromlist=["read_sizes"]).read_sizes(l.variants_json)[0],     # the sizes this store page offered (owner browser read)
            "pinned_size": __import__("app.services.variant_pin", fromlist=["read_sizes"]).read_sizes(l.variants_json)[1],       # the size this listing is tracked at

            "price_source": l.price_source,
            # a price only a third-party reader or a search card reported (a reader can pick up a sponsored item's price; a card is not the product page): shown, labelled, never the best price
            "price_unverified": l.price_source in ("THIRD_PARTY_READER", "SEARCH_CARD"),

            "price_corroboration": l.price_corroboration,

            "price_witness": witness_from_json(l.price_witness),

            "stock_status": effective_stock_status(l),      # a clean page price with no unavailability signal is in stock (services/stock_inference.py)

            # delivery as the page showed it in the user's own browser (null when never read there), with when; never computed

            "market": __import__("app.services.market_views", fromlist=["read_market"]).read_market(l),
            "delivery_text": l.delivery_text,

            "delivery_location_text": l.delivery_location_text,

            "delivery_observed_at": format_utc_iso(l.delivery_observed_at) if l.delivery_observed_at else None,

            "ships_to_postal": l.ships_to_postal,
            # the server read: false = the page said it cannot be delivered to location_used (not an out-of-stock statement); null = unknown
            "ships_to_location": l.ships_to_location,
            "location_used": l.location_used,
            **{k: getattr(l, k) for k in offer_details.OFFER_DETAIL_FIELDS},

            # shipping is only added when the page stated it; coupons are shown as "if the coupon applies", never folded into the price

            "landed_price": offer_details.landed_price(l.current_price, l.shipping_cost),

            "coupon_price": offer_details.coupon_price(l.current_price, l.coupon_discount_pct, l.coupon_discount_amount),

            "price_offer_expired": offer_details.is_expired(l.price_valid_until),

            "last_scraped_at": format_utc_iso(l.last_scraped_at),

            "rating": l.rating,

            "review_count": l.review_count,

            "deal_metrics": deal_metrics

        })



        if l.price_source in ("THIRD_PARTY_READER", "SEARCH_CARD") or l.availability_detail == "conflicting":
            skip_history = True   # an unverified listing (not read from the store's own page) draws no line on the chart
        else:
            skip_history = False
        for h in ([] if skip_history else trusted_histories(l.price_histories)):      # a reading held as an anomaly is not shown as a real price point (same rule as lows/highs)
            if getattr(h, "scrape_layer", None) == "L5_EDGE_READER":
                continue      # read through a third-party reader: unverified, not drawn

            all_histories_out.append({

                "id": h.id,

                "listing_id": l.id,

                "store_name": l.store.name if l.store else "Retailer",

                "price": h.price,

                "converted_price": convert_currency(h.price, h.currency, currency),

                "currency": h.currency,

                "is_primary": is_primary,

                "data_source": h.data_source.value,

                "sale_event": h.sale_event,

                "recorded_at": format_utc_iso(h.recorded_at)

            })



    # Sort histories chronologically

    all_histories_out.sort(key=lambda x: x["recorded_at"])



    # When each store became unavailable / available again (the chart cuts the line while a store cannot be bought from)

    from app.models.stock_event import StockEvent

    listing_ids = [l.id for l in product.listings]

    stock_events_out = []

    if listing_ids:

        names = {l.id: (l.store.name if l.store else "Retailer") for l in product.listings}

        for ev in (await db.execute(select(StockEvent).where(StockEvent.store_product_id.in_(listing_ids)).order_by(StockEvent.recorded_at))).scalars().all():

            stock_events_out.append({"listing_id": ev.store_product_id, "store_name": names.get(ev.store_product_id, "Retailer"), "in_stock": ev.in_stock,

                                     "stock_status": ev.stock_status, "recorded_at": format_utc_iso(ev.recorded_at)})



    # The product's price is that of a NEW copy that can be bought; a used / refurbished copy only counts when nothing else is on sale.

    is_new = lambda l: (l.get("condition") or "new") not in ("used", "refurbished")  # noqa: E731

    in_stock_prices = [l["converted_price"] for l in listings_out if l.get("in_stock") and l.get("converted_price") and is_new(l) and not l.get("price_unverified") and l.get("availability_detail") != "conflicting"]

    if not in_stock_prices:

        in_stock_prices = [l["converted_price"] for l in listings_out if l.get("in_stock") and l.get("converted_price")]

    all_prices = [l["converted_price"] for l in listings_out if l.get("converted_price")]

    best_pr = min(in_stock_prices) if in_stock_prices else (min(all_prices) if all_prices else None)

    product_in_stock = any(bool(l.get("in_stock")) for l in listings_out if l.get("native_price"))

    # When no listing converts to the display currency, the cheapest listing of the first priced currency is reported as its own native price.

    native_best = None

    if best_pr is None:

        priced_native = [l for l in listings_out if l.get("native_price")]

        if priced_native:

            native_best = min((l for l in priced_native if l["native_currency"] == priced_native[0]["native_currency"]), key=lambda l: l["native_price"])

    return {

        "id": product.id,

        "title": product.title,

        "canonical_name": product.title,

        "canonical_slug": product.canonical_slug,

        "brand": product.brand,

        "category": product.category,

        "image_url": product.image_url,

        "images": product.images_list,

        "description": product.description,

        "stores_count": len(listings_out),

        "best_price": best_pr,

        "in_stock": product_in_stock,

        "currency": currency,

        "formatted_best_price": (

            format_price(best_pr, currency) if best_pr

            else format_price(native_best["native_price"], native_best["native_currency"]) if native_best

            else "N/A"

        ),

        "native_best_price": native_best["native_price"] if native_best else None,

        "native_best_currency": native_best["native_currency"] if native_best else None,

        "listings": listings_out,

        "prices": listings_out,

        "price_history": all_histories_out,

        "stock_events": stock_events_out,

        "history": all_histories_out,

        "display_currency": currency

    }







@router.post("/scrape/stream")

@limiter.limit("20/minute")

async def scrape_product_stream(

    request: Request,

    req: AddProductByUrlSchema,

    _current_user: User = Depends(get_current_user),

):

    """

    Same as POST /scrape, but as a Server-Sent Events stream so the Track dialog can show what is really happening:

    `stage` events (a step started, emitted by the scraper itself), then exactly one `done` (the tracked product) or `error`.

    """

    url = req.url.strip()

    if not url.startswith(("http://", "https://")):

        raise HTTPException(status_code=400, detail="Invalid URL protocol. Must be HTTP/HTTPS.")



    async def events():

        from app.scraper.progress import SCRAPE_PROGRESS

        queue: asyncio.Queue = asyncio.Queue()

        started = time.monotonic()



        def push(kind: str, **data: Any) -> None:

            queue.put_nowait({"event": kind, "elapsed_ms": int((time.monotonic() - started) * 1000), **data})



        async def work() -> None:

            SCRAPE_PROGRESS.set(lambda stage, label: push("stage", stage=stage, label=label))   # set inside this task: it only affects this scrape

            try:

                push("stage", stage="started", label="Checking the link")

                async with async_session_factory() as db:

                    product, listing, layer_used = await ProductIngestionService.ingest_url(db, url)

                invalidate_products_cache()

                push("done", product_id=product.id, listing_id=listing.id, title=product.title, price=listing.current_price, currency=listing.currency,

                     image_url=product.image_url, in_stock=listing.in_stock, layer_used=layer_used)

            except ValueError as exc:

                push("error", status=422, message=_scrape_failure_message(exc))

            except Exception:

                logger.exception("[Scrape stream] unexpected failure")

                push("error", status=500, message="Something went wrong while reading the page. Nothing was saved.")

            finally:

                queue.put_nowait(None)



        task = asyncio.create_task(work())

        try:

            while True:

                try:

                    item = await asyncio.wait_for(queue.get(), timeout=15)

                except asyncio.TimeoutError:

                    yield ": keep-alive\n\n"

                    continue

                if item is None:

                    break

                yield f"data: {json.dumps(item)}\n\n"

        finally:

            if not task.done():

                task.cancel()



    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})





class CompareLinksSchema(BaseModel):

    urls: List[str] = Field(..., min_length=2, max_length=6)

    currency: str = Field("USD", max_length=10)





@router.post("/compare")

@limiter.limit("6/minute")

async def compare_store_links(request: Request, req: CompareLinksSchema, _current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):

    """

    Paste 2-6 store links for what should be the same product: each page is read with the normal verified pipeline, the matcher says whether the others are the

    same product as the first (and why not), and the cheapest same-product price is reported. A landed price (price + shipping) is given only for rows whose

    page states shipping. Nothing is saved.

    """

    urls: List[str] = []

    for raw in req.urls:

        clean = (raw or "").strip()

        if not clean.lower().startswith(("http://", "https://")):

            raise HTTPException(status_code=400, detail=f"Not a web link: {clean[:80]}")

        if not await is_safe_url_host_async(clean):

            raise HTTPException(status_code=400, detail="Links must point to public websites.")

        if clean not in urls:

            urls.append(clean)

    if len(urls) < 2:

        raise HTTPException(status_code=400, detail="Give at least two different links to compare.")

    target = (req.currency or "USD").upper().strip()

    gate = asyncio.Semaphore(3)



    # A link that is already tracked is answered from what was stored (price, stock, shipping, read time): no store page is requested for it.
    stored_rows: Dict[str, Dict[str, Any]] = {}
    tracked = (await db.execute(
        select(StoreProduct).options(selectinload(StoreProduct.product), selectinload(StoreProduct.store)).where(StoreProduct.url.in_(urls))
    )).scalars().all()
    for l in tracked:
        if not l.current_price or l.current_price <= 0 or l.url in stored_rows:
            continue
        ship = l.shipping_cost
        known_stock = l.in_stock if (l.stock_status or "") != "unknown" else None
        stored_rows[l.url] = {
            "url": l.url, "store_domain": extract_domain_from_url(l.url), "ok": True, "title": (l.product.title if l.product else None) or "",
            "currency": l.currency, "price": l.current_price, "image_url": l.product.image_url if l.product else None, "layer_used": l.scrape_layer_used or "stored",
            "price_converted": convert_currency(l.current_price, l.currency, target), "in_stock": known_stock,
            "shipping_stated": ship is not None, "shipping": ship,
            "shipping_converted": convert_currency(ship, l.currency, target) if ship is not None else None,
            "from_stored": True, "stored_at": format_utc_iso(l.last_scraped_at) if l.last_scraped_at else None,
        }
        r = stored_rows[l.url]
        r["landed_converted"] = round(r["price_converted"] + r["shipping_converted"], 2) if (ship is not None and r["price_converted"] is not None and r["shipping_converted"] is not None) else None
        r["landed"] = round(l.current_price + ship, 2) if ship is not None else None

    async def read(url: str) -> Dict[str, Any]:
        if url in stored_rows:
            return stored_rows[url]

        async with gate:

            try:

                data, layer = await asyncio.wait_for(ScraperCascade().scrape(url), 120)

            except Exception:

                data, layer = None, "FAILED"

        row: Dict[str, Any] = {"url": url, "store_domain": extract_domain_from_url(url)}

        if not data or not data.price or data.price <= 0:

            return {**row, "ok": False, "error": "A verified price could not be read from this page."}

        shipping = data.shipping_cost

        # `*_converted` is None when the page's currency has no exchange rate to the display currency; `price` / `currency` always carry the native amount.

        row.update({

            "ok": True, "title": data.title, "currency": data.currency, "price": data.price, "image_url": data.image_url, "layer_used": layer,

            "price_converted": convert_currency(data.price, data.currency, target),

            "in_stock": data.in_stock if data.in_stock_known else None,

            "shipping_stated": shipping is not None,

            "shipping": shipping,

            "shipping_converted": convert_currency(shipping, data.currency, target) if shipping is not None else None,

        })

        row["landed_converted"] = round(row["price_converted"] + row["shipping_converted"], 2) if (shipping is not None and row["price_converted"] is not None and row["shipping_converted"] is not None) else None

        row["landed"] = round(data.price + shipping, 2) if shipping is not None else None

        return row



    rows = list(await asyncio.gather(*(read(u) for u in urls)))

    good = [r for r in rows if r["ok"]]

    reference = good[0] if good else None

    for r in good:

        if r is reference:

            r["same_product"], r["difference"] = True, None

        else:

            reason = product_conflict(reference["title"] or "", r["title"] or "")

            r["same_product"], r["difference"] = reason is None, explain_conflict(reason)

    comparable = [r for r in good if r["same_product"]]

    summary: Dict[str, Any] = {"display_currency": target, "read": len(good), "failed": len(rows) - len(good), "comparable": len(comparable), "cheapest_url": None}

    if len(good) >= 2 and len(comparable) < 2:

        summary["note"] = "These pages look like different products, so no cheapest is named. Each page's own price is still shown so you can compare by hand."

    elif len(good) < 2:

        summary["note"] = "Fewer than two of the pages could be read, so there is nothing to compare yet."

    # Rank in the display currency. A page whose currency has no exchange rate cannot be ranked against the others; if the comparable pages all

    # quote the same currency they are ranked by their own prices and the summary says which currency its figures are in.

    rankable = [r for r in comparable if r["price_converted"] is not None]

    price_key, landed_key, summary_currency = "price_converted", "landed_converted", target

    if len(rankable) < 2 and len(comparable) >= 2 and len({r["currency"] for r in comparable}) == 1:

        rankable, price_key, landed_key, summary_currency = comparable, "price", "landed", comparable[0]["currency"]

    if len(rankable) >= 2:

        cheapest = min(rankable, key=lambda r: r[price_key])

        priciest = max(rankable, key=lambda r: r[price_key])

        summary.update({

            "display_currency": summary_currency, "ranked": len(rankable),

            "cheapest_url": cheapest["url"], "cheapest_price": cheapest[price_key], "spread_amount": round(priciest[price_key] - cheapest[price_key], 2),

            "spread_percent": round((priciest[price_key] - cheapest[price_key]) / priciest[price_key] * 100, 1),

            "shipping_unstated_for": sum(1 for r in rankable if not r["shipping_stated"]),

        })

        landed = [r for r in rankable if r[landed_key] is not None]

        if len(landed) == len(rankable):

            summary["cheapest_landed_url"] = min(landed, key=lambda r: r[landed_key])["url"]

    return {"rows": rows, "summary": summary}





_VARIANT_CACHE: Dict[tuple, tuple] = {}

_VARIANT_CACHE_SECONDS = 600





@router.get("/{product_id}/variants")

@limiter.limit("20/minute")

async def get_live_variants(

    request: Request,

    product_id: int,

    currency: str = Query("USD", description="Display currency"),

    stored_only: bool = Query(False, description="Answer only from a page read already made; never fetch the store (used when the product page opens)"),

    db: AsyncSession = Depends(get_db),

):

    """

    The variants (sizes, colours, ...) and offer extras (volume-discount tiers, minimum order, price-shown-only-in-cart) the store's own page declares, with per-variant price and stock where it states them.

    Fetches the tracked listing's page once (cached for 10 minutes). `has_variants` is false for a single-variant product or a page that declares none.

    """

    import time as _time

    target = (currency or "USD").upper().strip()

    hit = _VARIANT_CACHE.get((product_id, target))

    if hit and _time.time() - hit[0] < _VARIANT_CACHE_SECONDS:

        return hit[1]



    res = await db.execute(select(Product).options(selectinload(Product.listings)).where(Product.id == product_id))

    product = res.scalar_one_or_none()

    if not product:

        raise HTTPException(status_code=404, detail="Product not found")

    listing = next((l for l in product.listings if l.url and l.scrape_layer_used != "cross_store_discovery"), None) or next((l for l in product.listings if l.url), None)

    if not listing:

        raise HTTPException(status_code=409, detail="This product has no store link to read variants from.")



    # 1. What the page declared when it was last read (price scrape, re-scrape or the extension): no second fetch of a store that blocks the server.

    payload: Optional[Dict[str, Any]] = None

    if listing.variants_json:

        payload = variants_payload_from_snapshot(product_id, listing, listing.variants_json, target)

    if payload is None and stored_only:

        return {"product_id": product_id, "has_variants": False, "not_read_yet": True, "display_currency": target}

    # 2. Otherwise read the page now (plain fetch only; a walled store answers with an explanation, not a bare error).

    if payload is None:

        html, _layer = await ScraperCascade().fetch_html(listing.url)

        if not html:

            raise HTTPException(

                status_code=502,

                detail="This store does not let the server read its page, and the page has not been read in your browser yet. Open the product page with the PriceHound extension on, then try again.",

            )

        snapshot = variants_snapshot_from_html(html, listing.url)

        if snapshot:

            listing.variants_json = snapshot

            await db.commit()

            payload = variants_payload_from_snapshot(product_id, listing, snapshot, target)

        if payload is None:

            raise HTTPException(status_code=502, detail="The store page was read but its variants could not be understood.")

    if len(_VARIANT_CACHE) > 200:

        _VARIANT_CACHE.pop(min(_VARIANT_CACHE, key=lambda k: _VARIANT_CACHE[k][0]), None)

    _VARIANT_CACHE[(product_id, target)] = (_time.time(), payload)

    return payload





@router.get("/{product_id}/archive")
@limiter.limit("60/minute")
async def get_product_archive(
    request: Request,
    product_id: int,
    include_history: bool = Query(True, description="Include every stored price reading of every store"),
    _current_user: User = Depends(get_current_user),
):
    """The permanent per-product data archive (DATA_DIR/products/<id>-<slug>/), straight from disk: identity, specs, weight, images, events (stock changes,
    discovery decisions with reasons), and per store the listing, price history, delivery, reviews and the names of the stored raw pages. Never touches a store."""
    from app.services import product_archive
    data = await asyncio.to_thread(product_archive.read_product_archive, product_id, None, include_history)
    if data is None:
        raise HTTPException(status_code=404, detail="This product has no archive yet. It is written after the product's first scrape.")
    return data


@router.post("/{product_id}/discover")

@limiter.limit("15/minute")

async def discover_competitor_stores(

    request: Request,

    product_id: int,

    _current_user: User = Depends(get_current_user),

    db: AsyncSession = Depends(get_db)

):

    """

    Triggers autonomous cross-store discovery for this product across competitor retailers.

    Finds authentic live matches on Amazon US, Amazon IN, Walmart, Flipkart, Nike, etc.

    """

    from app.services.cross_store_discovery import auto_discover_competitors_for_product

    discovery_res = await auto_discover_competitors_for_product(db, product_id)

    new_listings = discovery_res.get("new_listings", []) if isinstance(discovery_res, dict) else discovery_res

    telemetry = discovery_res.get("telemetry", {}) if isinstance(discovery_res, dict) else {}



    return {

        "status": "success",

        "product_id": product_id,

        "discovered_count": len(new_listings),

        "new_listings": new_listings,

        "telemetry": telemetry,

    }





@router.delete("/{product_id}")

async def delete_product(

    product_id: int,

    _admin: User = Depends(require_admin_user),

    db: AsyncSession = Depends(get_db)

):

    """

    Permanently deletes a tracked product and its associated listings, price histories, reviews, and alerts.

    """

    from app.models.alert import PriceAlert, WatchlistItem

    from app.models.product_group import ProductGroupItem

    from app.models.wishlist import Wishlist



    stmt_p = select(Product).options(

        selectinload(Product.listings).selectinload(StoreProduct.price_histories),

        selectinload(Product.listings).selectinload(StoreProduct.reviews)

    ).where(Product.id == product_id)



    res = await db.execute(stmt_p)

    product = res.scalar_one_or_none()



    if not product:

        raise HTTPException(status_code=404, detail="Product not found")



    # Delete alerts and watchlist items for this product

    stmt_alerts = select(PriceAlert).where(PriceAlert.product_id == product_id)

    alerts = (await db.execute(stmt_alerts)).scalars().all()

    for a in alerts:

        await db.delete(a)



    stmt_watchlist = select(WatchlistItem).where(WatchlistItem.product_id == product_id)

    watchlist_items = (await db.execute(stmt_watchlist)).scalars().all()

    for w in watchlist_items:

        await db.delete(w)



    stmt_user_wishlist = select(Wishlist).where(Wishlist.product_id == product_id)

    user_wishlists = (await db.execute(stmt_user_wishlist)).scalars().all()

    for uw in user_wishlists:

        await db.delete(uw)



    stmt_group_items = select(ProductGroupItem).where(ProductGroupItem.product_id == product_id)

    group_items = (await db.execute(stmt_group_items)).scalars().all()

    for gi in group_items:

        await db.delete(gi)



    # Delete store listings and their histories/reviews

    for listing in product.listings:

        for history in listing.price_histories:

            await db.delete(history)

        for review in listing.reviews:

            await db.delete(review)

        await db.delete(listing)



    # Delete canonical product

    await db.delete(product)

    await db.commit()



    invalidate_products_cache()

    logger.info(f"Successfully deleted product #{product_id} ('{product.title}')")

    return {

        "status": "success",

        "message": f"Successfully removed product '{product.title}'",

        "product_id": product_id

    }





def _scrape_failure_message(error: Exception) -> str:

    return f"{str(error).rstrip('.')}. Nothing was saved. Check that the link opens a single product page (not a search, category or help page); some stores block automated reads, and PriceHound will not guess a price."





class LinkStoreSchema(BaseModel):

    url: str





@router.post("/{product_id}/link-store")

@limiter.limit("30/minute")

async def link_store_to_product(

    request: Request,

    product_id: int,

    req: LinkStoreSchema,

    _current_user: User = Depends(get_current_user),

    db: AsyncSession = Depends(get_db)

):

    """

    Directly links a candidate store URL to this product.

    Used when a user reviews a rejected candidate (e.g. price outlier or subtle variant)

    and clicks 'Add anyway'.

    """

    url = req.url.strip()

    if not url.startswith(("http://", "https://")):

        raise HTTPException(status_code=400, detail="Invalid URL protocol.")



    stmt_p = select(Product).options(selectinload(Product.listings)).where(Product.id == product_id)

    product = (await db.execute(stmt_p)).scalar_one_or_none()

    if not product:

        raise HTTPException(status_code=404, detail="Product not found")



    from app.services.store_registry import extract_domain_from_url, find_store_by_domain

    domain = extract_domain_from_url(url)

    if not domain:

        raise HTTPException(status_code=400, detail="Invalid domain in URL")



    # Scrape via cascade

    data, layer = await ScraperCascade().scrape(url)

    price = data.price if (data and data.price and data.price > 0) else None

    orig_price = data.original_price if data else None

    currency = (data.currency if data and data.currency else None) or "USD"

    in_stock = data.in_stock if data else True



    # Find or create store

    stmt_st = select(Store).where(Store.domain == domain)

    store = (await db.execute(stmt_st)).scalar_one_or_none()

    if not store:

        canonical = find_store_by_domain(domain)

        name = canonical.get("name", domain) if canonical else domain

        store = Store(name=name, domain=domain, slug=domain.replace(".", "-"), tier=StoreTier.TIER_B, status=StoreStatus.SUPPORTED)

        db.add(store)

        await db.flush()



    # Find existing listing or create new

    existing = next((l for l in product.listings if (l.url and l.url.lower().strip() == url.lower()) or l.store_id == store.id), None)

    if existing:

        existing.url = url

        if price:

            existing.current_price = price

        if orig_price:

            existing.original_price = orig_price

        existing.currency = currency

        existing.in_stock = in_stock

        existing.price_source = getattr(data, "price_source", "PAGE_DOM")

        existing.scrape_layer_used = layer or "user_manual_link"

        existing.last_scraped_at = datetime.now(timezone.utc)

        listing = existing

    else:

        listing = StoreProduct(

            product_id=product.id,

            store_id=store.id,

            url=url,

            current_price=price,

            original_price=orig_price,

            currency=currency,

            in_stock=in_stock,

            data_source=DataSource.SCRAPED_LIVE,

            scrape_layer_used=layer or "user_manual_link",

            price_source=getattr(data, "price_source", "PAGE_DOM"),

            last_scraped_at=datetime.now(timezone.utc)

        )

        db.add(listing)

        await db.flush()



    if price:

        db.add(PriceHistory(

            store_product_id=listing.id,

            price=price,

            currency=currency,

            data_source=DataSource.SCRAPED_LIVE,

            scrape_layer=listing.scrape_layer_used,

            recorded_at=datetime.now(timezone.utc)

        ))



    await db.commit()

    invalidate_products_cache()

    return {"status": "success", "product_id": product_id, "listing_id": listing.id, "store": store.name, "price": price, "currency": currency}






class VariantPinBody(BaseModel):
    size: Optional[str] = Field(None, max_length=16, description="The size the person wants this product tracked at; null clears it")


@router.patch("/{product_id}/variant-pin")
async def set_variant_pin(
    product_id: int,
    body: VariantPinBody,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Sets (or clears) the size this product is tracked at. The price of a sized product depends on the size selected on the store page, so a later reading that
    shows another size is held and the price of the chosen size is kept. Applies to every store listing of the product."""
    from app.services import variant_pin

    listings = (await db.execute(select(StoreProduct).where(StoreProduct.product_id == product_id))).scalars().all()
    if not listings:
        raise HTTPException(status_code=404, detail="Product not found or it has no store listings")
    size = variant_pin.norm_size(body.size)
    for l in listings:
        l.variants_json = variant_pin.set_pinned_size(l.variants_json, size)
        if l.scrape_error and str(l.scrape_error).startswith("Variant changed"):
            l.scrape_error = None
    await db.commit()
    return {"product_id": product_id, "pinned_size": size}


@router.delete("/{product_id}/listings/{listing_id}")
async def unlink_store_listing(
    product_id: int,
    listing_id: int,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Unlinks / removes a store listing from a tracked product.
    Deletes the StoreProduct and its associated PriceHistory points.
    """
    stmt = select(StoreProduct).where(
        StoreProduct.id == listing_id,
        StoreProduct.product_id == product_id
    )
    res = await db.execute(stmt)
    listing = res.scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Store listing not found on this product")

    # Delete associated price history
    stmt_ph = select(PriceHistory).where(PriceHistory.store_product_id == listing_id)
    res_ph = await db.execute(stmt_ph)
    histories = res_ph.scalars().all()
    for h in histories:
        await db.delete(h)

    await db.delete(listing)
    await db.commit()
    invalidate_products_cache()
    logger.info(f"Unlinked store listing #{listing_id} from product #{product_id}")
    return {"status": "success", "message": f"Listing #{listing_id} removed", "product_id": product_id, "listing_id": listing_id}


@router.post("/scrape")

@limiter.limit("20/minute")

async def scrape_product_by_url(

    request: Request,

    req: AddProductByUrlSchema,

    _current_user: User = Depends(get_current_user),

    db: AsyncSession = Depends(get_db)

):

    """

    On-demand scrape and ingestion of a product by URL.

    Enforces honest error reporting: if blocked or unextractable, returns explicit error.

    """

    url = req.url.strip()

    if not url.startswith(("http://", "https://")):

        raise HTTPException(status_code=400, detail="Invalid URL protocol. Must be HTTP/HTTPS.")



    try:

        product, listing, layer_used = await ProductIngestionService.ingest_url(db, url)

    except ValueError as e:

        raise HTTPException(

            status_code=422,

            detail=_scrape_failure_message(e)

        )



    invalidate_products_cache()



    return {

        "status": "success",

        "product_id": product.id,

        "listing_id": listing.id,

        "title": product.title,

        "price": listing.current_price,

        "currency": listing.currency,

        "image_url": product.image_url,

        "in_stock": listing.in_stock,

        "data_source": listing.data_source.value,

        "layer_used": layer_used

    }





@router.post("/{product_id}/rescrape")

@limiter.limit("30/minute")

async def rescrape_product_all_stores(

    request: Request,

    product_id: int,

    _current_user: User = Depends(get_current_user),

    db: AsyncSession = Depends(get_db)

):

    """

    On-demand multi-store synchronous re-scrape of all linked listings for a product.

    Scrapes each store listing concurrently via ScraperCascade, updates prices/stock/MRP,

    appends new PriceHistory telemetry points, and returns immediate refreshed product state.

    """



    result = await rescrape_product(db, product_id)

    if result is None:

        raise HTTPException(status_code=404, detail="Product not found")

    invalidate_products_cache()

    return result





@router.post("/bulk-import")

@limiter.limit("5/minute")

async def bulk_import_urls(

    request: Request,

    req: BulkImportRequestSchema,

    _current_user: User = Depends(get_current_user),

    db: AsyncSession = Depends(get_db)

):

    """

    Bulk imports product URLs.

    CRITICAL INVARIANT: Fails honestly for blocked URLs.

    Never fabricates dummy $299.99 products or stock photos.

    """

    successful = 0

    failed = 0

    results = []



    for url in req.urls:

        url_clean = url.strip()[:2048]

        if not url_clean.startswith(("http://", "https://")):

            failed += 1

            results.append({"url": url_clean, "status": "failed", "reason": "Invalid URL protocol"})

            continue



        try:

            product, listing, layer_used = await ProductIngestionService.ingest_url(db, url_clean)

            successful += 1

            results.append({

                "url": url_clean,

                "status": "success",

                "product_id": product.id,

                "price": listing.current_price,

                "currency": listing.currency

            })

        except Exception as e:

            failed += 1

            results.append({"url": url_clean, "status": "failed", "reason": str(e)})



    invalidate_products_cache()



    return {

        "total_requested": len(req.urls),

        "successful": successful,

        "failed": failed,

        "details": results

    }


@router.post("/{product_id}/reorder-images")
@limiter.limit("20/minute")
async def reorder_product_images(request: Request, product_id: int, _current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Puts the front product shot first in the stored gallery (no network, no rescrape). The product page calls it once per product, not on every render."""
    from app.services.image_resolver import reorder_stored_product_images
    product = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    changed = reorder_stored_product_images(product)
    from app.services.image_front_pick import ensure_front_first
    changed = (await ensure_front_first(product)) or changed      # then by the pixels: a colourless, text-dense back-of-box card goes behind the real front shots
    if changed:
        await db.commit()
    return {"changed": changed, "image_url": product.image_url, "images": product.images_list}



@router.get("/{product_id}/ghost-pricing")
async def get_ghost_pricing(product_id: int, db: AsyncSession = Depends(get_db), _current_user: User = Depends(get_current_user)):
    """Audits dynamic device/channel price discrimination across Desktop, Mobile iOS Safari, and Clean Incognito."""
    product = (await db.execute(select(Product).options(selectinload(Product.listings)).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    from app.services.ghost_pricing import probe_multi_persona_live, analyze_ghost_pricing
    primary_url = product.listings[0].url if product.listings else ""
    live_persona = await probe_multi_persona_live(primary_url) if primary_url else {}
    report = analyze_ghost_pricing(
        product_title=product.title,
        base_price=float(product.current_price or 0.0),
        currency=product.currency or "USD",
        store_name=product.listings[0].store_name if product.listings else "Store",
        pdp_url=primary_url,
        live_persona_prices=live_persona
    )
    return report


@router.get("/{product_id}/geo-arbitrage")
async def get_geo_arbitrage(product_id: int, target_currency: str = "USD", _current_user: User = Depends(get_current_user)):
    """Disabled on purpose. The ported calculator builds "import quotes" for markets with no stored listing from fixed shipping and tariff tables, i.e. estimates
    presented as a deal. The stores actually tracked in each country are listed on the product page (market views and the landed-cost estimate)."""
    raise HTTPException(status_code=501, detail="Modelled import quotes are not offered: only prices read from stores are shown. See the product page market views.")


@router.get("/{product_id}/depreciation")
async def get_depreciation(product_id: int, db: AsyncSession = Depends(get_db), _current_user: User = Depends(get_current_user)):
    """A MODELLED resale-retention estimate (typical curves by product type, is_estimate=true with its own disclaimer) from the cheapest in-stock stored price. Not shown on the product page."""
    product = (await db.execute(select(Product).options(selectinload(Product.listings)).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    from app.antigravity_port.depreciation import calculate_tco_and_depreciation
    priced = [l for l in product.listings if l.current_price and l.current_price > 0 and l.in_stock is not False and (l.condition or "new") not in ("used", "refurbished")]
    if not priced:
        return {"error": "No in-stock new-condition price is stored for this product"}
    best = min(priced, key=lambda l: convert_currency(l.current_price, l.currency or "USD", "USD") or 1e18)
    return calculate_tco_and_depreciation(product.title, product.brand or "", float(best.current_price), best.currency or "USD", product.category or "")


@router.get("/{product_id}/price-match")
async def get_price_match(product_id: int, currency: str = "USD", db: AsyncSession = Depends(get_db), _current_user: User = Depends(get_current_user)):
    """Evidence for a retailer price-match claim, from stored listings only (services/price_match_dossier.py; markdown export: /insights/product/{id}/price-match)."""
    product = (await db.execute(select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    from app.services.price_match_dossier import build_dossier
    return build_dossier(product, list(product.listings), currency)
