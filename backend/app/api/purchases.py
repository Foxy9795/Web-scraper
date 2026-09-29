"""
purchases.py — Post-Purchase Retrospective & Price Trajectory API.

Allows users to record bought products and tracks subsequent price trajectory,
calculating savings vs market price and flagging price-protection refund opportunities.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user
from app.models.user import User
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.purchase import UserPurchase
from app.services.purchase_retrospective import compute_purchase_retrospective

router = APIRouter(prefix="/purchases", tags=["Post-Purchase Retrospective"])


class CreatePurchaseSchema(BaseModel):
    product_id: int
    purchase_price: float
    currency: str = "USD"
    store_name: Optional[str] = "Retailer"
    store_product_id: Optional[int] = None
    purchased_at: Optional[datetime] = None
    notes: Optional[str] = None


@router.get("", response_model=List[Dict[str, Any]])
@limiter.limit("60/minute")
async def list_user_purchases(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all purchases logged by the user with post-purchase price movements and badges."""
    stmt = (
        select(UserPurchase)
        .options(
            selectinload(UserPurchase.product)
            .selectinload(Product.listings)
            .selectinload(StoreProduct.store)
        )
        .where(UserPurchase.user_id == current_user.id)
        .order_by(UserPurchase.purchased_at.desc())
    )
    purchases = (await db.execute(stmt)).scalars().all()

    return [
        compute_purchase_retrospective(p, p.product)
        for p in purchases
    ]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def record_purchase(
    request: Request,
    req: CreatePurchaseSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Log a purchase to track its future price trajectory and price protection eligibility."""
    product = await db.get(Product, req.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    p_time = req.purchased_at or datetime.now(timezone.utc)

    purchase = UserPurchase(
        user_id=current_user.id,
        product_id=req.product_id,
        store_product_id=req.store_product_id,
        store_name=req.store_name or "Retailer",
        purchase_price=req.purchase_price,
        currency=req.currency.upper(),
        purchased_at=p_time,
        notes=req.notes
    )
    db.add(purchase)
    await db.commit()
    await db.refresh(purchase)

    return {
        "success": True,
        "id": purchase.id,
        "product_id": purchase.product_id,
        "purchase_price": purchase.purchase_price,
        "currency": purchase.currency,
        "purchased_at": purchase.purchased_at.isoformat()
    }


@router.delete("/{purchase_id}", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def delete_purchase_record(
    request: Request,
    purchase_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a recorded purchase."""
    stmt = delete(UserPurchase).where(
        UserPurchase.id == purchase_id,
        UserPurchase.user_id == current_user.id
    )
    res = await db.execute(stmt)
    await db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Purchase record not found.")
    return {"success": True, "message": "Purchase record deleted."}
