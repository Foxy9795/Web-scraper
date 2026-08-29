from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import require_current_user_id
from app.models.wishlist import Wishlist
from app.models.product import Product
from app.models.store_listing import StoreListing
from app.services.currency import format_price

router = APIRouter(prefix="/wishlist", tags=["wishlist"])


class AddWishlistRequest(BaseModel):
    product_id: int


@router.get("", response_model=List[Dict[str, Any]])
async def get_user_wishlist(
    user_id: int = Depends(require_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Wishlist).options(
        selectinload(Wishlist.product).selectinload(Product.listings)
    ).where(Wishlist.user_id == user_id).order_by(Wishlist.id.desc())

    items = (await db.execute(stmt)).scalars().all()
    results = []

    for w in items:
        p = w.product
        if p:
            prices = [l.price for l in p.listings if l.price > 0]
            best_p = min(prices) if prices else None
            curr = p.listings[0].currency if p.listings else "USD"

            results.append({
                "id": w.id,
                "product_id": p.id,
                "canonical_name": p.canonical_name,
                "category": p.category,
                "image_url": p.image_url,
                "best_price": best_p,
                "currency": curr,
                "formatted_best_price": format_price(best_p, curr) if best_p else "N/A",
                "stores_count": len(p.listings),
                "added_at": w.added_at
            })

    return results


@router.post("", response_model=Dict[str, Any])
async def add_to_wishlist(
    req: AddWishlistRequest,
    user_id: int = Depends(require_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    # Verify product exists
    stmt_p = select(Product).where(Product.id == req.product_id)
    product = (await db.execute(stmt_p)).scalars().first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    # Check if already in wishlist
    stmt_w = select(Wishlist).where(
        Wishlist.user_id == user_id,
        Wishlist.product_id == req.product_id
    )
    existing = (await db.execute(stmt_w)).scalars().first()
    if existing:
        return {"success": True, "message": "Product is already in your wishlist."}

    entry = Wishlist(user_id=user_id, product_id=req.product_id)
    db.add(entry)
    await db.commit()
    return {"success": True, "message": "Added to wishlist successfully.", "id": entry.id}


@router.delete("/{product_id}")
async def remove_from_wishlist(
    product_id: int,
    user_id: int = Depends(require_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    stmt = delete(Wishlist).where(
        Wishlist.user_id == user_id,
        Wishlist.product_id == product_id
    )
    res = await db.execute(stmt)
    await db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Product not in wishlist.")
    return {"success": True, "message": "Removed from wishlist."}
