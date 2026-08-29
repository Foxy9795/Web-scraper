from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.user import User
from app.models.product import Product
from app.models.alert import PriceAlert, WatchlistItem
from app.api.auth import get_current_user

router = APIRouter(prefix="/alerts", tags=["Alerts & Watchlist"])


class CreateAlertSchema(BaseModel):
    product_id: int
    target_price: float
    currency: str = "USD"
    alert_type: Optional[str] = "TARGET_PRICE"
    threshold_value: Optional[float] = None
    notify_on_restock: Optional[bool] = False


@router.get("/")
async def get_my_alerts(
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
async def create_price_alert(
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

    if existing:
        existing.target_price = req.target_price
        existing.currency = req.currency.upper()
        existing.alert_type = req.alert_type or "TARGET_PRICE"
        existing.threshold_value = req.threshold_value
        existing.notify_on_restock = bool(req.notify_on_restock)
        existing.is_active = True
        alert = existing
    else:
        alert = PriceAlert(
            user_id=current_user.id,
            product_id=req.product_id,
            target_price=req.target_price,
            currency=req.currency.upper(),
            alert_type=req.alert_type or "TARGET_PRICE",
            threshold_value=req.threshold_value,
            notify_on_restock=bool(req.notify_on_restock)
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
    saved = save_alert_settings(req.model_dump())
    return {"status": "success", "settings": saved}


@router.post("/test")
async def test_notification_dispatch(
    _current_user: User = Depends(get_current_user),
):
    toast_ok = send_desktop_toast(
        title="PriceHound Notification Test",
        message="Your PriceHound alert system is active and functioning properly!"
    )
    webhook_ok = send_webhook_alert(
        title="PriceHound Test Product",
        message="This is a test notification from PriceHound Gen 6 Autonomous Price Intelligence.",
        product_url="https://pricehound.local/test",
        price=149.99,
        mrp=199.99,
        discount_pct=25.0,
        currency_code="USD",
        store_name="PriceHound Store",
        event_type="test"
    )
    return {
        "status": "success",
        "desktop_toast_dispatched": toast_ok,
        "webhook_dispatched": webhook_ok,
        "message": "Test notification executed"
    }
