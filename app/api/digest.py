"""
digest.py — Consolidated Alert Digest API Endpoints.

Allows users to manage alert batching preferences, preview pending notifications,
and manually trigger on-demand digest dispatches.
"""

from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user
from app.models.user import User
from app.services.digest import (
    get_pending_user_digest_items,
    build_digest_summary,
    dispatch_user_digest
)

router = APIRouter(prefix="/digest", tags=["Alert Digest"])


class DigestPreferenceSchema(BaseModel):
    frequency: str  # "instant", "daily", "weekly"


@router.get("/pending", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def get_pending_digest(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """View un-dispatched alerts currently waiting in the user's digest queue."""
    items = await get_pending_user_digest_items(db, current_user.id)
    summary = build_digest_summary(items, current_user.full_name or "Shopper")

    return {
        "digest_frequency": current_user.digest_frequency,
        "pending_count": len(items),
        "summary": summary,
        "items": [
            {
                "id": i.id,
                "product_id": i.product_id,
                "product_title": i.product_title,
                "old_price": i.old_price,
                "new_price": i.new_price,
                "target_price": i.target_price,
                "currency": i.currency,
                "store_name": i.store_name,
                "url": i.url,
                "event_type": i.event_type,
                "queued_at": i.created_at.isoformat() if hasattr(i.created_at, "isoformat") else str(i.created_at)
            }
            for i in items
        ]
    }


@router.put("/preferences", response_model=Dict[str, Any])
@limiter.limit("60/minute")
async def update_digest_frequency(
    request: Request,
    req: DigestPreferenceSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update alert batching frequency ('instant', 'daily', 'weekly')."""
    freq = req.frequency.lower().strip()
    if freq not in ("instant", "daily", "weekly"):
        raise HTTPException(status_code=400, detail="Invalid frequency. Must be 'instant', 'daily', or 'weekly'.")

    current_user.digest_frequency = freq
    await db.commit()
    await db.refresh(current_user)

    return {
        "success": True,
        "digest_frequency": current_user.digest_frequency,
        "message": f"Alert cadence set to {freq} digest."
    }


@router.post("/send-now", response_model=Dict[str, Any])
@limiter.limit("10/minute")
async def trigger_send_digest_now(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Manually compiles and flushes all pending alerts for the current user into an immediate digest."""
    items = await get_pending_user_digest_items(db, current_user.id)
    if not items:
        return {
            "success": True,
            "dispatched": False,
            "message": "No pending alerts in your digest queue to send."
        }

    ok = await dispatch_user_digest(db, current_user)
    return {
        "success": ok,
        "dispatched": ok,
        "items_count": len(items),
        "message": (f"Sent a digest of {len(items)} alerts to your webhook." if ok
                    else "Could not send: set a webhook address under Price Alerts & Webhooks first, or check that it accepts requests. The alerts stay queued."),
    }
