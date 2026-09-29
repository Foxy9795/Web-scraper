from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user, require_current_user_id
from app.models.user import User

router = APIRouter(prefix="/settings", tags=["settings"])


class UserSettingsUpdate(BaseModel):
    preferred_currency: Optional[str] = None
    notification_channel: Optional[str] = None  # email, telegram, webhook, push
    telegram_chat_id: Optional[str] = None
    webhook_url: Optional[str] = None


@router.get("", response_model=Dict[str, Any])
@limiter.limit("60/minute")
async def get_user_settings(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(User).where(User.id == current_user.id)
    user = (await db.execute(stmt)).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    return {
        "email": user.email,
        "preferred_currency": user.preferred_currency,
        "notification_channel": user.notification_channel,
        "telegram_chat_id": user.telegram_chat_id,
        "webhook_url": user.webhook_url,
    }


@router.patch("", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def update_user_settings(
    request: Request,
    req: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(User).where(User.id == current_user.id)
    user = (await db.execute(stmt)).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if req.preferred_currency:
        user.preferred_currency = req.preferred_currency.upper()
    if req.notification_channel:
        user.notification_channel = req.notification_channel.lower()
    if req.telegram_chat_id is not None:
        user.telegram_chat_id = req.telegram_chat_id
    if req.webhook_url is not None:
        w_url = req.webhook_url.strip()
        if w_url:
            from app.services.image_resolver import is_safe_url_host
            if not is_safe_url_host(w_url):
                raise HTTPException(status_code=400, detail="Invalid, non-routable, or private/metadata webhook URL")
            user.webhook_url = w_url
        else:
            user.webhook_url = None

    await db.commit()
    await db.refresh(user)

    return {
        "success": True,
        "email": user.email,
        "preferred_currency": user.preferred_currency,
        "notification_channel": user.notification_channel,
        "telegram_chat_id": user.telegram_chat_id,
        "webhook_url": user.webhook_url,
    }
