import asyncio
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.api.auth import get_current_user
from app.models.user import User
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.currency import convert_currency
from app.scraper.search_scrapers import discover_cross_store_listings

router = APIRouter(prefix="/compare", tags=["Comparison"])


@router.get("/discover")
@limiter.limit("30/minute")
async def live_cross_store_search(
    request: Request,
    q: str = Query(..., min_length=2, description="Product search term (e.g. Nike Vomero 18, Sony WH-1000XM5)"),
    currency: str = Query("USD", description="Target normalized currency")
):
    """
    Executes live cross-store discovery across Amazon US, Amazon IN, Walmart, Flipkart, Nike,
    and returns genuine competitor prices normalized to the requested currency.
    """
    candidates = await discover_cross_store_listings(query=q, min_similarity=0.35)

    normalized_results = []
    for item in candidates:
        price = item.get("price") or 0.0   # a candidate found on a store's search page has no price until its product page is read
        curr = item.get("currency", "USD")
        norm_price = convert_currency(price, curr, currency) if price > 0 else None

        normalized_results.append({
            "title": item.get("title", ""),
            "store_name": item.get("store_name", ""),
            "domain": item.get("domain", ""),
            "native_price": price,
            "native_currency": curr,
            "converted_price": norm_price,
            "display_currency": currency,
            "url": item.get("url", ""),
            "image_url": item.get("image_url", None),
            "similarity_score": item.get("similarity_score", 0.0),
        })

    return {
        "query": q,
        "results_count": len(normalized_results),
        "currency": currency,
        "results": normalized_results
    }


@router.get("/")
@limiter.limit("60/minute")
async def compare_products(
    request: Request,
    ids: str = Query(..., description="Comma-separated product IDs to compare (e.g. 1,2,3)"),
    currency: str = Query("USD", description="Target comparison currency"),
    db: AsyncSession = Depends(get_db)
):
    try:
        id_list = [int(i.strip()) for i in ids.split(",") if i.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid product ID list format")

    if len(id_list) < 2 or len(id_list) > 4:
        raise HTTPException(status_code=400, detail="Comparison requires between 2 and 4 product IDs.")

    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Product.id.in_(id_list))

    res = await db.execute(stmt)
    products = res.scalars().all()

    comparison_out = []
    for p in products:
        listings_out = []
        best_price = None
        for l in p.listings:
            norm_price = convert_currency(l.current_price, l.currency, currency) if l.current_price else None
            if l.in_stock is False or (l.condition or "new") in ("used", "refurbished"):
                norm_price_for_best = None      # unavailable or used: not the product's price
            else:
                norm_price_for_best = norm_price
            if norm_price_for_best and (best_price is None or norm_price_for_best < best_price):
                best_price = norm_price_for_best

            listings_out.append({
                "store_name": l.store.name if l.store else "Store",
                "store_tier": l.store.tier.value if l.store else "tier_b",
                "native_price": l.current_price,
                "native_currency": l.currency,
                "converted_price": norm_price,
                "in_stock": l.in_stock,
                "url": l.url,
                "data_source": l.data_source.value
            })

        comparison_out.append({
            "id": p.id,
            "title": p.title,
            "brand": p.brand,
            "category": p.category,
            "image_url": p.image_url,
            "best_price": best_price,
            "display_currency": currency,
            "listings": listings_out
        })

    return {"comparison": comparison_out, "currency": currency}


def _product_card(product: Product, currency: str) -> dict:
    """Title, picture and what the tracked stores charge for one product, in the display currency (an out-of-stock listing is never the 'best' price)."""
    stores = []
    for l in product.listings:
        if not l.current_price or l.current_price <= 0:
            continue
        converted = convert_currency(l.current_price, l.currency or "USD", currency)
        stores.append({"store": l.store.name if getattr(l, "store", None) else "Store", "url": l.url, "price": converted, "native_price": l.current_price, "native_currency": l.currency,
                       "in_stock": l.in_stock})
    buyable = [s for s in stores if s["in_stock"] is not False and s["price"] is not None]
    best = min(buyable, key=lambda s: s["price"]) if buyable else None
    return {"id": product.id, "title": product.title, "brand": product.brand, "category": product.category, "image_url": product.image_url,
            "best_price": best["price"] if best else None, "best_store": best["store"] if best else None, "currency": currency, "stores": stores,
            # cost per TB / unit / 100 g from the figures the TITLE states, at the best price; empty when the title states none (services/insights.unit_costs)
            "unit_costs": __import__("app.services.insights", fromlist=["unit_costs"]).unit_costs(product.title, best["price"], currency) if best else []}


def _stored_info(entry: dict) -> dict:
    """What the UI needs to say 'Stored on <date>' and to decide whether to offer 'Refresh from stores'."""
    at = entry.get("at")
    stored_at = datetime.fromtimestamp(at, tz=timezone.utc).isoformat() if isinstance(at, (int, float)) and at > 0 else None
    return {"stored_at": stored_at, "from_stored": bool(entry.get("from_stored")), "stale": bool(entry.get("stale")), "needs_fetch": bool(entry.get("needs_fetch"))}


def _alt_by_name(specs: list) -> dict:
    from app.services.product_specs import compact_key
    return {compact_key(x["name"]): x["alt"] for x in specs if x.get("alt")}


@router.get("/specs")
@limiter.limit("20/minute")
async def compare_two_products(
    request: Request,
    a: int = Query(..., description="First tracked product id"),
    b: int = Query(..., description="Second tracked product id"),
    currency: str = Query("USD", description="Display currency for the prices"),
    refresh: bool = Query(False, description="Read the store pages again (network) instead of using the stored specifications"),
    _user: User = Depends(get_current_user),   # a refresh reads store pages on request: not for anonymous callers
    db: AsyncSession = Depends(get_db),
):
    """Two different products side by side: every specification either one states, differences first, plus what each costs.
    Specifications come from what is already stored; only `refresh=true` reads the store pages."""
    from app.services.product_specs import align_specs, compact_key, get_product_specs
    if a == b:
        raise HTTPException(status_code=422, detail="Pick two different products.")
    found = {}
    for pid in (a, b):
        product = (await db.execute(select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id == pid))).scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {pid} not found")
        found[pid] = product
    specs_a, specs_b = await asyncio.gather(get_product_specs(found[a], refresh=refresh), get_product_specs(found[b], refresh=refresh))
    rows = align_specs(specs_a["specs"], specs_b["specs"])
    alt_a, alt_b = _alt_by_name(specs_a["specs"]), _alt_by_name(specs_b["specs"])
    for r in rows:
        key = compact_key(r["name"])
        r["a_alt"] = alt_a.get(key) or []
        r["b_alt"] = alt_b.get(key) or []
    return {
        "a": {**_product_card(found[a], currency.upper()), "spec_sources": specs_a["sources"], "spec_count": len(specs_a["specs"]), **_stored_info(specs_a)},
        "b": {**_product_card(found[b], currency.upper()), "spec_sources": specs_b["sources"], "spec_count": len(specs_b["specs"]), **_stored_info(specs_b)},
        "specs": rows,
        "needs_fetch": bool(specs_a.get("needs_fetch") or specs_b.get("needs_fetch")),
        "stale": bool(specs_a.get("stale") or specs_b.get("stale")),
        "summary": {"compared": sum(1 for r in rows if r["a"] is not None and r["b"] is not None), "different": sum(1 for r in rows if r["same"] is False),
                    "same": sum(1 for r in rows if r["same"] is True), "only_a": sum(1 for r in rows if r["b"] is None), "only_b": sum(1 for r in rows if r["a"] is None)},
    }
