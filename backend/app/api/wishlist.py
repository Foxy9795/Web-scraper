from typing import List, Dict, Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user, require_current_user_id
from app.models.user import User
from app.models.wishlist import Wishlist
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.currency import format_price

router = APIRouter(prefix="/wishlist", tags=["wishlist"])


class AddWishlistRequest(BaseModel):
    product_id: int


@router.get("", response_model=List[Dict[str, Any]])
@limiter.limit("60/minute")
async def get_user_wishlist(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Wishlist).options(
        selectinload(Wishlist.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Wishlist.user_id == current_user.id).order_by(Wishlist.id.desc())

    items = (await db.execute(stmt)).scalars().all()
    results = []

    for w in items:
        p = w.product
        if p:
            prices = [l.current_price for l in p.listings if l.current_price and l.current_price > 0]
            best_p = min(prices) if prices else None
            curr = p.listings[0].currency if p.listings else "USD"

            results.append({
                "id": w.id,
                "product_id": p.id,
                "title": p.title,
                "canonical_name": p.canonical_name,
                "category": p.category,
                "image_url": p.image_url,
                "best_price": best_p,
                "currency": curr,
                "formatted_best_price": format_price(best_p, curr) if best_p else "N/A",
                "stores_count": len(p.listings),
                "added_at": w.added_at.isoformat() if hasattr(w.added_at, "isoformat") else str(w.added_at)
            })

    return results


@router.post("", response_model=Dict[str, Any])
@limiter.limit("60/minute")
async def add_to_wishlist(
    request: Request,
    req: AddWishlistRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Verify product exists
    stmt_p = select(Product).where(Product.id == req.product_id)
    product = (await db.execute(stmt_p)).scalars().first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    # Check if already in wishlist
    stmt_w = select(Wishlist).where(
        Wishlist.user_id == current_user.id,
        Wishlist.product_id == req.product_id
    )
    existing = (await db.execute(stmt_w)).scalars().first()
    if existing:
        return {"success": True, "message": "Product is already in your wishlist."}

    entry = Wishlist(user_id=current_user.id, product_id=req.product_id)
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return {"success": True, "message": "Added to wishlist successfully.", "id": entry.id}


@router.delete("/{product_id}")
@limiter.limit("60/minute")
async def remove_from_wishlist(
    request: Request,
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = delete(Wishlist).where(
        Wishlist.user_id == current_user.id,
        Wishlist.product_id == product_id
    )
    res = await db.execute(stmt)
    await db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Product not in wishlist.")
    return {"success": True, "message": "Removed from wishlist."}


# ─────────────────────────────────────────────────────────────────────────────
# Collaborative Wishlist Sharing & Claiming (Gift Registries)
# ─────────────────────────────────────────────────────────────────────────────

class ClaimRequest(BaseModel):
    claimed_by_name: Optional[str] = "Anonymous"


@router.post("/share", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def generate_or_get_wishlist_share_link(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Enables sharing for the user's wishlist and generates a unique share token."""
    import secrets
    if not current_user.wishlist_share_token:
        current_user.wishlist_share_token = f"wl_{secrets.token_urlsafe(16)}"
    current_user.wishlist_is_shared = True
    await db.commit()
    await db.refresh(current_user)

    return {
        "share_token": current_user.wishlist_share_token,
        "is_shared": current_user.wishlist_is_shared,
        "share_path": f"/wishlist/shared/{current_user.wishlist_share_token}"
    }


@router.get("/shared/{share_token}", response_model=Dict[str, Any])
@limiter.limit("60/minute")
async def get_shared_wishlist(
    request: Request,
    share_token: str,
    db: AsyncSession = Depends(get_db)
):
    """Public read-only view of a shared wishlist for family and friends."""
    stmt_user = select(User).where(User.wishlist_share_token == share_token, User.wishlist_is_shared == True)
    owner = (await db.execute(stmt_user)).scalar_one_or_none()
    if not owner:
        raise HTTPException(status_code=404, detail="Shared wishlist not found or sharing has been disabled.")

    stmt_items = select(Wishlist).options(
        selectinload(Wishlist.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Wishlist.user_id == owner.id).order_by(Wishlist.id.desc())

    items = (await db.execute(stmt_items)).scalars().all()
    results = []

    for w in items:
        p = w.product
        if p:
            prices = [l.current_price for l in p.listings if l.current_price and l.current_price > 0 and l.in_stock]
            best_p = min(prices) if prices else None
            curr = p.listings[0].currency if p.listings else "USD"

            results.append({
                "id": w.id,
                "product_id": p.id,
                "title": p.title,
                "image_url": p.image_url,
                "best_price": best_p,
                "currency": curr,
                "formatted_best_price": format_price(best_p, curr) if best_p else "N/A",
                "is_claimed": w.is_claimed,
                "claimed_by_name": w.claimed_by_name if w.is_claimed else None,
                "added_at": w.added_at.isoformat() if hasattr(w.added_at, "isoformat") else str(w.added_at)
            })

    return {
        "owner_name": owner.full_name or "A Friend",
        "items_count": len(results),
        "items": results
    }


@router.post("/shared/{share_token}/claim/{product_id}", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def claim_shared_wishlist_item(
    request: Request,
    share_token: str,
    product_id: int,
    claim_data: Optional[ClaimRequest] = None,
    db: AsyncSession = Depends(get_db)
):
    """Guest claims an item on a shared wishlist to prevent duplicate purchasing."""
    from datetime import datetime, timezone
    stmt_user = select(User).where(User.wishlist_share_token == share_token, User.wishlist_is_shared == True)
    owner = (await db.execute(stmt_user)).scalar_one_or_none()
    if not owner:
        raise HTTPException(status_code=404, detail="Shared wishlist not found.")

    stmt_item = select(Wishlist).where(Wishlist.user_id == owner.id, Wishlist.product_id == product_id)
    item = (await db.execute(stmt_item)).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found on this wishlist.")

    if item.is_claimed:
        raise HTTPException(status_code=409, detail="This item has already been claimed by someone else!")

    buyer_name = (claim_data.claimed_by_name if claim_data and claim_data.claimed_by_name else "Anonymous").strip()
    item.is_claimed = True
    item.claimed_by_name = buyer_name
    item.claimed_at = datetime.now(timezone.utc)
    await db.commit()

    return {
        "success": True,
        "message": f"Successfully claimed! Others will see this item is taken.",
        "product_id": product_id,
        "is_claimed": True
    }


@router.post("/shared/{share_token}/unclaim/{product_id}", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def unclaim_shared_wishlist_item(
    request: Request,
    share_token: str,
    product_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Releases a claimed item back to the shared list if a buyer changes their mind."""
    stmt_user = select(User).where(User.wishlist_share_token == share_token, User.wishlist_is_shared == True)
    owner = (await db.execute(stmt_user)).scalar_one_or_none()
    if not owner:
        raise HTTPException(status_code=404, detail="Shared wishlist not found.")

    stmt_item = select(Wishlist).where(Wishlist.user_id == owner.id, Wishlist.product_id == product_id)
    item = (await db.execute(stmt_item)).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found on this wishlist.")

    item.is_claimed = False
    item.claimed_by_name = None
    item.claimed_at = None
    await db.commit()

    return {
        "success": True,
        "message": "Item unclaimed and is now available for others.",
        "product_id": product_id,
        "is_claimed": False
    }


# ─────────────────────────────────────────────────────────────────────────────
# Multi-Store Cart & Shipping Optimizer for Wishlist
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/optimize-cart", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def optimize_wishlist_cart(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Computes optimal multi-store basket distribution factoring in retailer shipping thresholds."""
    from app.services.bundle_optimizer import compute_threshold_aware_cart_split

    stmt = select(Wishlist).options(
        selectinload(Wishlist.product).selectinload(Product.listings).selectinload(StoreProduct.store)
    ).where(Wishlist.user_id == current_user.id)

    items = (await db.execute(stmt)).scalars().all()
    if not items:
        return {
            "strategy": "EMPTY",
            "explanation": "Wishlist is empty.",
            "target_currency": current_user.preferred_currency or "USD",
            "total_landed_cost": 0.0,
            "total_items_cost": 0.0,
            "total_shipping_cost": 0.0,
            "naive_split_cost": 0.0,
            "total_savings_vs_naive": 0.0,
            "stores_count": 0,
            "stores": []
        }

    target_curr = current_user.preferred_currency or "USD"
    cart_items = []

    for w in items:
        p = w.product
        if not p or not p.listings:
            continue
        valid_opts = []
        for l in p.listings:
            if l.current_price and l.current_price > 0 and l.in_stock:
                valid_opts.append({
                    "store_domain": l.store.domain if l.store else "retailer.com",
                    "store_name": l.store.name if l.store else "Retailer",
                    "price": l.current_price,
                    "currency": l.currency or "USD",
                    "url": l.url
                })
        if valid_opts:
            cart_items.append({
                "item_id": p.id,
                "title": p.title,
                "quantity": 1,
                "store_options": valid_opts
            })

    return compute_threshold_aware_cart_split(cart_items, target_currency=target_curr)


