"""
personal_api.py — Personal Read-Only Data API for Scripts & Notebooks.

Provides:
  - Personal API key generation, inspection, and revocation
  - Read-only historical price and catalog exports in JSON or CSV
    authenticated via X-API-Key header or ?api_key= query parameter.
"""

import io
import csv
import secrets
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.services.exporter import safe_cell
from app.api.auth import get_current_user, get_current_user_or_api_key
from app.core.security import hash_api_key
from app.models.user import User
from app.models.product import Product
from app.models.alert import PriceAlert
from app.models.wishlist import Wishlist
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory

router = APIRouter(tags=["Personal Data API"])


# ─────────────────────────────────────────────────────────────────────────────
# Key Management
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/user/api-key", response_model=Dict[str, Any])
@limiter.limit("10/minute")
async def generate_personal_api_key(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Generates a new cryptographically secure personal API key."""
    raw_key = f"ph_live_{secrets.token_urlsafe(32)}"
    # Only a one-way digest is persisted; the raw key is shown to the user exactly once.
    current_user.api_key = hash_api_key(raw_key)
    current_user.api_key_created_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(current_user)

    return {
        "success": True,
        "api_key": raw_key,
        "created_at": current_user.api_key_created_at.isoformat(),
        "warning": "Make sure to copy your personal API key now. You will not be able to see it in plain text again."
    }


@router.get("/user/api-key", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def get_personal_api_key_status(
    request: Request,
    current_user: User = Depends(get_current_user)
):
    """Inspect status of the user's personal API key."""
    if not current_user.api_key:
        return {
            "has_key": False,
            "masked_key": None,
            "created_at": None
        }

    # The raw key is not recoverable (only its digest is stored), so show a fixed mask.
    return {
        "has_key": True,
        "masked_key": "ph_live_••••••••",
        "created_at": current_user.api_key_created_at.isoformat() if current_user.api_key_created_at else None
    }


@router.delete("/user/api-key", response_model=Dict[str, Any])
@limiter.limit("10/minute")
async def revoke_personal_api_key(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Revoke active personal API key immediately."""
    current_user.api_key = None
    current_user.api_key_created_at = None
    await db.commit()

    return {
        "success": True,
        "message": "Personal API key revoked."
    }


# ─────────────────────────────────────────────────────────────────────────────
# Personal Data Feed (JSON & CSV)
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/data/history")
@limiter.limit("60/minute")
async def get_personal_tracked_history(
    request: Request,
    format: str = "json",
    current_user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db)
):
    """
    Export all tracked products, current store listings, and historical price points.
    Accepts Authentication via X-API-Key header, ?api_key= query parameter, or Bearer JWT.
    Supports format=json (default) and format=csv.
    """
    # 1. Fetch user's tracked product IDs from Alerts & Wishlist
    stmt_alerts = select(PriceAlert.product_id).where(PriceAlert.user_id == current_user.id)
    alert_prod_ids = (await db.execute(stmt_alerts)).scalars().all()

    stmt_wl = select(Wishlist.product_id).where(Wishlist.user_id == current_user.id)
    wl_prod_ids = (await db.execute(stmt_wl)).scalars().all()

    all_prod_ids = list(set(alert_prod_ids) | set(wl_prod_ids))
    if not all_prod_ids:
        if format.lower() == "csv":
            return Response(
                content="product_id,product_title,store_name,price,currency,recorded_at\n",
                media_type="text/csv",
                headers={"Content-Disposition": "attachment; filename=pricehound_history.csv"}
            )
        return {
            "user_id": current_user.id,
            "tracked_count": 0,
            "products": []
        }

    # 2. Fetch products with listings and store details
    stmt = (
        select(Product)
        .options(
            selectinload(Product.listings).selectinload(StoreProduct.store),
            selectinload(Product.listings).selectinload(StoreProduct.price_histories)
        )
        .where(Product.id.in_(all_prod_ids))
    )
    products = (await db.execute(stmt)).scalars().all()

    # If CSV requested
    if format.lower() == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "product_id", "product_title", "category", "store_name",
            "store_domain", "current_price", "currency", "in_stock",
            "history_price", "history_recorded_at"
        ])

        for p in products:
            for l in p.listings:
                store_name = l.store.name if l.store else "Store"
                store_dom = l.store.domain if l.store else ""
                curr = l.currency or "USD"
                
                if l.price_histories:
                    for ph in l.price_histories:
                        rec_str = ph.recorded_at.isoformat() if hasattr(ph.recorded_at, "isoformat") else str(ph.recorded_at)
                        writer.writerow([
                            p.id, safe_cell(p.title), safe_cell(p.category or ""), safe_cell(store_name),
                            safe_cell(store_dom), l.current_price, curr, l.in_stock,
                            ph.price, rec_str
                        ])
                else:
                    writer.writerow([
                        p.id, safe_cell(p.title), safe_cell(p.category or ""), safe_cell(store_name),
                        safe_cell(store_dom), l.current_price, curr, l.in_stock,
                        l.current_price, ""
                    ])

        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=pricehound_history.csv"}
        )

    # Return JSON
    records = []
    for p in products:
        p_listings = []
        for l in p.listings:
            history_points = [
                {
                    "price": ph.price,
                    "currency": ph.currency,
                    "recorded_at": ph.recorded_at.isoformat() if hasattr(ph.recorded_at, "isoformat") else str(ph.recorded_at)
                }
                for ph in (l.price_histories or [])
            ]

            p_listings.append({
                "listing_id": l.id,
                "store_name": l.store.name if l.store else "Store",
                "store_domain": l.store.domain if l.store else "",
                "current_price": l.current_price,
                "original_price": l.original_price,
                "currency": l.currency or "USD",
                "in_stock": l.in_stock,
                "url": l.url,
                "history_points_count": len(history_points),
                "history": history_points
            })

        records.append({
            "product_id": p.id,
            "title": p.title,
            "canonical_name": p.canonical_name,
            "category": p.category,
            "image_url": p.image_url,
            "stores_count": len(p.listings),
            "listings": p_listings
        })

    return {
        "user_id": current_user.id,
        "tracked_count": len(records),
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "products": records
    }
