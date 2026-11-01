from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.user import User
from app.models.product import Product
from app.models.alert import PriceAlert
from app.api.auth import get_current_user

router = APIRouter(prefix="/alerts", tags=["Alerts & Watchlist"])


class CreateAlertSchema(BaseModel):
    product_id: int
    target_price: Optional[float] = 0.0
    currency: str = "USD"
    alert_type: Optional[str] = "TARGET_PRICE"
    threshold_value: Optional[float] = None
    notify_on_restock: Optional[bool] = False



@router.get("/")
@limiter.limit("60/minute")
async def get_my_alerts(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(PriceAlert).options(
        selectinload(PriceAlert.product)
    ).where(PriceAlert.user_id == current_user.id)

    res = await db.execute(stmt)
    alerts = res.scalars().all()

    output = []
    for a in alerts:
        output.append({
            "id": a.id,
            "product_id": a.product_id,
            "product_title": a.product.title if a.product else "Item",
            "target_price": a.target_price,
            "currency": a.currency,
            "alert_type": a.alert_type,
            "threshold_value": a.threshold_value,
            "notify_on_restock": a.notify_on_restock,
            "is_active": a.is_active,
            "last_triggered_at": a.last_triggered_at.isoformat() if a.last_triggered_at else None,
            "created_at": a.created_at.isoformat()
        })

    return {"alerts": output}


@router.post("/", status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
async def create_price_alert(
    request: Request,
    req: CreateAlertSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    product = await db.get(Product, req.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    stmt = select(PriceAlert).where(
        PriceAlert.user_id == current_user.id,
        PriceAlert.product_id == req.product_id
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()

    is_restock = bool(req.notify_on_restock or (req.alert_type and req.alert_type.upper() == "RESTOCK"))
    final_alert_type = "RESTOCK" if (req.alert_type and req.alert_type.upper() == "RESTOCK") else (req.alert_type or "TARGET_PRICE")

    if existing:
        existing.target_price = req.target_price or 0.0
        existing.currency = req.currency.upper()
        existing.alert_type = final_alert_type
        existing.threshold_value = req.threshold_value
        existing.notify_on_restock = is_restock
        existing.is_active = True
        alert = existing
    else:
        alert = PriceAlert(
            user_id=current_user.id,
            product_id=req.product_id,
            target_price=req.target_price or 0.0,
            currency=req.currency.upper(),
            alert_type=final_alert_type,
            threshold_value=req.threshold_value,
            notify_on_restock=is_restock
        )
        db.add(alert)


    await db.commit()
    await db.refresh(alert)

    return {
        "status": "success",
        "alert_id": alert.id,
        "product_id": alert.product_id,
        "target_price": alert.target_price,
        "currency": alert.currency,
        "alert_type": alert.alert_type,
        "threshold_value": alert.threshold_value,
        "notify_on_restock": alert.notify_on_restock
    }


@router.delete("/{alert_id}")
async def delete_price_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    alert = await db.get(PriceAlert, alert_id)
    if not alert or alert.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Alert not found")

    await db.delete(alert)
    await db.commit()
    return {"status": "success", "message": "Alert deleted"}


# ─────────────────────────────────────────────────────────────────────────────
# Notification Settings & Test Trigger
# ─────────────────────────────────────────────────────────────────────────────

from app.services.notifications import (
    load_alert_settings,
    save_alert_settings,
    send_webhook_alert,
    send_desktop_toast
)


class AlertSettingsSchema(BaseModel):
    desktop_notifications: bool = True
    webhook_url: str = ""
    min_drop_pct: float = 5.0
    alert_cooldown_hours: int = 6
    notify_on_target: bool = True
    notify_on_back_in_stock: bool = True


@router.get("/settings")
@router.get("/settings/config")
async def get_notification_settings(
    _current_user: User = Depends(get_current_user),
):
    return load_alert_settings()


@router.post("/settings")
@router.post("/settings/config")
async def update_notification_settings(
    req: AlertSettingsSchema,
    _current_user: User = Depends(get_current_user),
):
    try:
        saved = save_alert_settings(req.model_dump(exclude_unset=True))      # only what the page sent: a save of two fields used to reset the webhook and the cooldown
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"status": "success", "settings": saved}


@router.post("/test")
async def test_notification_dispatch(
    current_user: User = Depends(get_current_user),
):
    """Sends a test alert to the webhook saved on the user's own account (the one real alerts use) and reports what really happened."""
    from app.services.notify import send_webhook_alert as send_user_webhook
    if not current_user.webhook_url:
        return {"status": "error", "webhook_dispatched": False, "message": "No webhook address is saved yet. Paste one, press Save, then test again."}
    ok = await send_user_webhook(
        webhook_url=current_user.webhook_url,
        product_title="PriceHound test alert",
        target_price=100.0,
        current_price=89.0,
        store_name="PriceHound",
        url="https://example.com/test",
        currency="USD",
    )
    return {
        "status": "success" if ok else "error",
        "webhook_dispatched": ok,
        "message": "Test alert delivered to your webhook." if ok else "Your webhook did not accept the test (wrong address, blocked address, or the receiver answered with an error).",
    }
