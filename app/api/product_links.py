"""Linking two tracked products that are really one: suggestions, and a merge the PERSON confirms.

Pages read in the browser extension used to become separate products whenever a title or a barcode did not line up. PriceHound links automatically only on strong
evidence (barcode, brand + manufacturer part number); everything weaker is shown here as a suggestion with what differs between the titles, and nothing is merged
until the person says so.
"""
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.alert import PriceAlert, WatchlistItem
from app.models.product import Product
from app.models.product_group import ProductGroupItem
from app.models.store_product import StoreProduct
from app.models.user import User
from app.models.wishlist import Wishlist
from app.scraper.entity_invariants import conflict as title_conflict, explain_conflict
from app.services.matching import compute_title_similarity
from app.services.title_diff import different_brand_heads, title_differences

router = APIRouter(tags=["product links"])

SUGGEST_MIN_SIMILARITY = 0.55
MAX_SUGGESTIONS = 5


def _brand_compatible(a: Optional[str], b: Optional[str]) -> bool:
    return not a or not b or a.strip().lower() == b.strip().lower()


@router.get("/products/{product_id}/possible-matches")
@limiter.limit("60/minute")
async def possible_matches(request: Request, product_id: int, q: Optional[str] = Query(None, max_length=120), _user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Other tracked products that may be the same one, strongest first, with how similar the titles are and what differs. Never changes anything.
    With `q`, the person's own search instead: tracked products whose title contains every word typed (no similarity threshold), same fields."""
    words = [w for w in re.findall(r"[a-z0-9]+", (q or "").lower()) if w]
    product = (await db.execute(select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    mine = {l.store_id for l in product.listings}
    others = (await db.execute(select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id != product_id))).scalars().all()
    scored: List[Dict[str, Any]] = []
    for other in others:
        if words:
            low = (other.title or "").lower()
            if not all(w in low for w in words):
                continue
        else:
            if not _brand_compatible(product.brand, other.brand) or different_brand_heads(product.title, other.title):
                continue                  # another maker is another product
            if product.mpn and other.mpn and product.mpn != other.mpn:
                continue                  # two known, different part numbers are two products
        similarity = compute_title_similarity(product.title, other.title)
        if not words and similarity < SUGGEST_MIN_SIMILARITY:
            continue
        reason = title_conflict(product.title, other.title, product.brand)
        different_maker = different_brand_heads(product.title, other.title)
        shared = sorted({l.store.name for l in other.listings if l.store_id in mine and l.store})
        scored.append({
            "id": other.id, "title": other.title, "image_url": other.image_url, "similarity": similarity,
            "stores": sorted({l.store.name for l in other.listings if l.store}),
            "shares_stores": shared,
            "difference": (f"Different brand: {product.title.split()[0]} vs {other.title.split()[0]}." if different_maker else explain_conflict(reason)),
            "differing_words": title_differences(product.title, other.title),
            "same_part_number": bool(product.mpn and product.mpn == other.mpn),
        })
    scored.sort(key=lambda s: (s["difference"] is not None, -s["similarity"]))
    return {"product_id": product_id, "suggestions": scored[: (12 if words else MAX_SUGGESTIONS)]}


async def _move_rows(db: AsyncSession, model: Any, owner_col: str, source_id: int, target_id: int) -> None:
    """Moves rows that point at the source product to the target, dropping those the target already has for the same owner."""
    rows = (await db.execute(select(model).where(model.product_id == source_id))).scalars().all()
    for row in rows:
        owner = getattr(row, owner_col)
        clash = (await db.execute(select(model).where(model.product_id == target_id, getattr(model, owner_col) == owner))).scalars().first()
        if clash is not None:
            await db.delete(row)
        else:
            row.product_id = target_id


@router.post("/products/{product_id}/merge-into/{target_id}")
@limiter.limit("10/minute")
async def merge_products(request: Request, product_id: int, target_id: int, _user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Moves every store listing of `product_id` onto `target_id` and removes the emptied product. A listing from a store the target already has is NOT moved (one
    listing per store and product): it stays on the source product, which is then kept, and is reported. Alerts, wishlist, watchlist and group entries follow."""
    if product_id == target_id:
        raise HTTPException(status_code=400, detail="Choose a different product to link with.")
    source = (await db.execute(select(Product).options(selectinload(Product.listings)).where(Product.id == product_id))).scalar_one_or_none()
    target = (await db.execute(select(Product).options(selectinload(Product.listings)).where(Product.id == target_id))).scalar_one_or_none()
    if not source or not target:
        raise HTTPException(status_code=404, detail="Product not found")
    if source.mpn and target.mpn and source.mpn != target.mpn:
        raise HTTPException(status_code=409, detail="These two have different manufacturer part numbers, so they are different products.")

    taken_stores = {l.store_id for l in target.listings}
    moved, skipped = 0, []
    for listing in list(source.listings):
        if listing.store_id in taken_stores:
            skipped.append({"listing_id": listing.id, "url": listing.url, "reason": "the target product already has a listing from this store"})
            continue
        listing.product_id = target.id
        taken_stores.add(listing.store_id)
        moved += 1
    # the target keeps what it has and learns the identifiers the source carried
    if not target.gtin and source.gtin:
        target.gtin = source.gtin
    if not target.mpn and source.mpn:
        target.mpn = source.mpn
    if not target.brand and source.brand:
        target.brand = source.brand
    await db.flush()

    await _move_rows(db, PriceAlert, "user_id", source.id, target.id)
    await _move_rows(db, WatchlistItem, "user_id", source.id, target.id)
    await _move_rows(db, Wishlist, "user_id", source.id, target.id)
    await _move_rows(db, ProductGroupItem, "group_id", source.id, target.id)
    await db.flush()

    kept_source = bool(skipped)
    if not kept_source:
        await db.refresh(source, attribute_names=["listings"])      # the in-memory list still holds the moved listings: deleting with it would delete them
        assert not source.listings
        await db.delete(source)
    await db.commit()
    try:
        from app.api.products import invalidate_products_cache
        invalidate_products_cache()
    except Exception:
        pass
    return {"target_id": target.id, "moved_listings": moved, "skipped": skipped, "source_removed": not kept_source}
