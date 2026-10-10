"""
spec_alerts.py — Spec-Based Saved-Search & Deal Radar API.

Enables users to track category hardware specifications (e.g., "16GB RAM, RTX 4060, under $900")
and discover all matching products across the catalog.
"""

from typing import List, Dict, Any, Optional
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
from app.models.spec_alert import SpecAlert
from app.services.spec_matcher import evaluate_spec_criteria
from app.services.currency import format_currency_amount

router = APIRouter(prefix="/spec-alerts", tags=["Spec Radar Alerts"])


class CreateSpecAlertSchema(BaseModel):
    title: str
    target_price: float
    currency: str = "USD"
    category: Optional[str] = None
    spec_criteria: Dict[str, Any] = {}


@router.get("", response_model=List[Dict[str, Any]])
@limiter.limit("60/minute")
async def list_user_spec_alerts(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all active spec radar alerts for the current user."""
    stmt = (
        select(SpecAlert)
        .where(SpecAlert.user_id == current_user.id)
        .order_by(SpecAlert.id.desc())
    )
    alerts = (await db.execute(stmt)).scalars().all()

    return [
        {
            "id": a.id,
            "title": a.title,
            "category": a.category,
            "target_price": a.target_price,
            "currency": a.currency,
            "formatted_target_price": format_currency_amount(a.target_price, a.currency),
            "spec_criteria": a.spec_criteria,
            "is_active": a.is_active,
            "last_triggered_at": a.last_triggered_at.isoformat() if a.last_triggered_at else None,
            "created_at": a.created_at.isoformat() if hasattr(a.created_at, "isoformat") else str(a.created_at)
        }
        for a in alerts
    ]


@router.post("", status_code=status.HTTP_201_CREATED, response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def create_spec_alert(
    request: Request,
    req: CreateSpecAlertSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new spec-based saved search alert / deal radar."""
    alert = SpecAlert(
        user_id=current_user.id,
        title=req.title.strip(),
        target_price=req.target_price,
        currency=req.currency.upper(),
        category=req.category,
        spec_criteria=req.spec_criteria,
        is_active=True
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)

    return {
        "success": True,
        "id": alert.id,
        "title": alert.title,
        "target_price": alert.target_price,
        "currency": alert.currency,
        "spec_criteria": alert.spec_criteria
    }


@router.get("/{alert_id}/matches", response_model=Dict[str, Any])
@limiter.limit("60/minute")
async def get_spec_alert_matches(
    request: Request,
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Scans the product catalog and returns all currently matching in-stock listings."""
    stmt_alert = select(SpecAlert).where(SpecAlert.id == alert_id, SpecAlert.user_id == current_user.id)
    alert = (await db.execute(stmt_alert)).scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Spec alert not found.")

    # Load products with listings
    stmt_products = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store)
    )
    if alert.category:
        stmt_products = stmt_products.where(Product.category.ilike(f"%{alert.category}%"))

    products = (await db.execute(stmt_products)).scalars().all()
    matches = []

    for p in products:
        for l in p.listings:
            if not l.current_price or l.current_price <= 0 or not l.in_stock:
                continue

            matched, details = evaluate_spec_criteria(
                criteria=alert.spec_criteria,
                title=p.title,
                description=p.description or "",
                price=l.current_price,
                currency=l.currency or "USD",
                target_price=alert.target_price,
                target_currency=alert.currency
            )

            if matched:
                matches.append({
                    "product_id": p.id,
                    "title": p.title,
                    "image_url": p.image_url,
                    "store_name": l.store.name if l.store else "Store",
                    "store_domain": l.store.domain if l.store else "",
                    "price": l.current_price,
                    "currency": l.currency or "USD",
                    "normalized_price": details.get("normalized_price"),
                    # no exchange rate for the listing's currency: show its own price in its own currency, never "$0.00"
                    "formatted_price": (
                        format_currency_amount(details["normalized_price"], alert.currency)
                        if details.get("normalized_price") is not None
                        else format_currency_amount(l.current_price, l.currency or "USD")
                    ),
                    "url": l.url,
                    "extracted_specs": details.get("extracted_specs", {})
                })

    # Sort matches by lowest normalized price
    matches.sort(key=lambda x: x["normalized_price"] if x["normalized_price"] is not None else 999999)

    return {
        "alert_id": alert.id,
        "alert_title": alert.title,
        "target_price": alert.target_price,
        "currency": alert.currency,
        "match_count": len(matches),
        "matches": matches
    }


@router.delete("/{alert_id}", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def delete_spec_alert(
    request: Request,
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a spec radar alert."""
    stmt = delete(SpecAlert).where(SpecAlert.id == alert_id, SpecAlert.user_id == current_user.id)
    res = await db.execute(stmt)
    await db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Spec alert not found.")
    return {"success": True, "message": "Spec alert deleted."}
