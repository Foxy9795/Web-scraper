import asyncio
import json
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
from app.services.price_sanity import is_price_anomalous
from app.api.auth import get_current_user, require_admin_user
from app.models.user import User

logger = logging.getLogger("pricehound.api.products")
RESCRAPE_TIMEOUT_SECONDS = 90.0   # per store; the cascade can take a minute when it has to fall back to a browser layer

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


def infer_category_and_brand(title: str, domain: str = "") -> tuple[str, Optional[str]]:
    """
    Intelligently infers product category and brand from title and retailer domain.
    """
    t_lower = (title or "").lower()
    d_lower = (domain or "").lower()

    # 1. Category Inference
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

    # 2. Brand Inference
    KNOWN_BRANDS = [
        "Nike", "Adidas", "Puma", "Apple", "Samsung", "Sony", "Dell", "HP", "Lenovo",
        "Asus", "Acer", "boAt", "Noise", "Logitech", "Razer", "Bose", "Sennheiser",
        "JBL", "OnePlus", "Xiaomi", "Realme", "Canon", "Nikon", "Microsoft", "LG"
    ]
    brand = None
    for b in KNOWN_BRANDS:
        if b.lower() in t_lower or b.lower() in d_lower:
            brand = b
            break

    return category, brand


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
            "original_price": best_listing.original_price if best_listing else None,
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
                    for h in sorted(best_listing.price_histories, key=lambda x: x.recorded_at)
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
            "discount_percent": deal_metrics["discount_percent"] if deal_metrics else 0.0,
            "display_currency": currency,
            "in_stock": l.in_stock,
            "is_primary": is_primary,
            "data_source": l.data_source.value,  # PROVENANCE INVARIANT
            "scrape_layer_used": l.scrape_layer_used,
            "scrape_error": l.scrape_error,      # set when the LATEST attempt failed; the listing still shows its last good price
            "price_source": l.price_source,
            "price_corroboration": l.price_corroboration,
            "price_witness": witness_from_json(l.price_witness),
            "stock_status": l.stock_status or ("in_stock" if l.in_stock else "out_of_stock"),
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

        for h in l.price_histories:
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
async def compare_store_links(request: Request, req: CompareLinksSchema, _current_user: User = Depends(get_current_user)):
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

    async def read(url: str) -> Dict[str, Any]:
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

    html, _layer = await ScraperCascade().fetch_html(listing.url)
    if not html:
        raise HTTPException(status_code=502, detail="Could not read the store page right now. Try again in a moment.")

    matrix = extract_variant_matrix(html, listing.url)
    payload: Dict[str, Any] = {"product_id": product_id, "url": listing.url, "checked_at": datetime.now(timezone.utc).isoformat(), "display_currency": target, "has_variants": False}
    if matrix:
        summary = matrix.summary()
        source_currency = summary["currency"] or listing.currency
        for variant in summary["variants"]:
            for field in ("price", "original_price"):
                value = variant.get(field)
                variant[f"{field}_converted"] = convert_currency(value, variant.get("currency") or source_currency, target) if value is not None and (variant.get("currency") or source_currency) else None
        for key in ("min_price", "max_price"):
            summary[f"{key}_converted"] = convert_currency(summary[key], source_currency, target) if summary[key] is not None and source_currency else None
        summary["currency"] = source_currency
        summary["currency_from_listing"] = bool(not matrix.currency)
        payload.update(summary)
        payload["has_variants"] = True
    extras = extract_offer_extras(html)
    for tier in extras["volume_tiers"]:
        tier["unit_price_converted"] = convert_currency(tier["unit_price"], listing.currency, target) if listing.currency else None
    payload["extras"] = extras
    payload["listing_currency"] = listing.currency
    if len(_VARIANT_CACHE) > 200:
        _VARIANT_CACHE.pop(min(_VARIANT_CACHE, key=lambda k: _VARIANT_CACHE[k][0]), None)
    _VARIANT_CACHE[(product_id, target)] = (_time.time(), payload)
    return payload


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

    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store),
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    ).where(Product.id == product_id)
    res = await db.execute(stmt)
    product = res.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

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
        except Exception as err_exc:
            return listing_obj, None, "FAILED", (str(err_exc) or type(err_exc).__name__)

    tasks = [scrape_single_listing(l) for l in product.listings]
    scrape_results = await asyncio.gather(*tasks)

    refreshed_count = 0
    failed_count = 0
    results_detail = []

    for listing, scraped_data, layer_used, err in scrape_results:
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
                product.images_list = scraped_data.image_candidates
            elif scraped_data.image_url and is_valid_product_image_url(scraped_data.image_url):
                if not product.image_url or "productimage" in scraped_data.image_url.lower() or "media-amazon" in scraped_data.image_url.lower():
                    product.image_url = scraped_data.image_url
                    if not product.images_list:
                        product.images_list = [scraped_data.image_url]

            if scraped_data.price and scraped_data.price > 0 and is_price_anomalous(listing.current_price, scraped_data.price):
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
                listing.stock_status = getattr(scraped_data, "stock_status", None) or listing.stock_status
                offer_details.copy_to_listing(listing, scraped_data)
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
                listing.scrape_layer_used = layer_used
                listing.in_stock = False
                listing.stock_status = "out_of_stock"
                listing.scrape_error = None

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
    invalidate_products_cache()

    return {
        "status": "success",
        "product_id": product_id,
        "refreshed_count": refreshed_count,
        "failed_count": failed_count,
        "details": results_detail
    }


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
