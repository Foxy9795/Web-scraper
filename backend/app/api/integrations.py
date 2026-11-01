"""
integrations.py — Cloud & Autonomous Automation Endpoints for PriceHound Gen 5.

Provides API routes for:
  - Google Sheets Real-Time Synchronization
  - Google Drive Automated Database Backups
  - APScheduler Runtime Status, 6-Hour Scraping Interval Management & On-Demand Triggers
"""

import asyncio
import logging
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user, require_admin_user
from app.models.user import User
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.sheets_sync import (
    credentials_exist as sheets_creds_exist,
    get_sheets_settings,
    save_sheets_settings,
    sync_all_catalog_to_sheet
)
from app.services.drive_backup import (
    credentials_exist as drive_creds_exist,
    get_drive_settings,
    save_drive_settings,
    backup_database_to_drive,
    get_drive_backup_status
)
from app.services.scheduler import (
    get_scheduler_status,
    check_single_product,
    scrape_all_active_catalog,
    set_global_interval,
    set_auto_scrape,
)

router = APIRouter(prefix="/integrations", tags=["Cloud Integrations & Scheduler"])

logger = logging.getLogger(__name__)

# asyncio keeps only a weak reference to a running task. A fire-and-forget create_task() whose result is dropped can be garbage-collected
# in the middle of its work, so hold a strong reference until it finishes, and log its failure instead of losing it.
_BACKGROUND_TASKS: set = set()


def _spawn_background(coro) -> "asyncio.Task":
    task = asyncio.ensure_future(coro)
    _BACKGROUND_TASKS.add(task)

    def _finished(finished: "asyncio.Task") -> None:
        _BACKGROUND_TASKS.discard(finished)
        if not finished.cancelled() and finished.exception() is not None:
            logger.error("Background job failed", exc_info=finished.exception())

    task.add_done_callback(_finished)
    return task



class SheetsSettingsSchema(BaseModel):
    enabled: bool = True
    spreadsheet_url: str


class DriveSettingsSchema(BaseModel):
    enabled: bool = True
    folder_id: str


class SchedulerIntervalSchema(BaseModel):
    interval_hours: Optional[float] = None
    interval_seconds: Optional[int] = None
    mode: Optional[str] = None          # "auto" (default) or "manual" (no automatic scraping)


# ─────────────────────────────────────────────────────────────────────────────
# Google Sheets Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/sheets/status")
@limiter.limit("30/minute")
async def get_sheets_status(
    request: Request,
    _current_user: User = Depends(get_current_user),
):
    settings = get_sheets_settings()
    has_creds = sheets_creds_exist()
    return {
        "credentials_configured": has_creds,
        "enabled": settings.get("enabled", False),
        "spreadsheet_url": settings.get("spreadsheet_url", ""),
        "last_sync": settings.get("last_sync")
    }


@router.post("/sheets/settings")
@limiter.limit("20/minute")
async def update_sheets_settings(
    request: Request,
    req: SheetsSettingsSchema,
    _current_user: User = Depends(get_current_user),
):
    saved = save_sheets_settings(req.model_dump())
    return {"status": "success", "settings": saved}


@router.post("/sheets/sync")
@limiter.limit("10/minute")
async def trigger_sheets_sync(
    request: Request,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not sheets_creds_exist():
        raise HTTPException(
            status_code=400,
            detail="credentials.json not found in backend directory. Please configure service account credentials."
        )

    settings = get_sheets_settings()
    spreadsheet_url = settings.get("spreadsheet_url", "").strip()
    if not spreadsheet_url:
        raise HTTPException(status_code=400, detail="No Google Spreadsheet URL configured in settings.")

    stmt = select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store))
    products = (await db.execute(stmt)).scalars().all()

    catalog_data = []
    for p in products:
        listing = p.listings[0] if p.listings else None
        store_name = listing.store.name if listing and listing.store else "Store"
        price = listing.current_price if listing else None
        mrp = listing.original_price if listing else None
        discount_pct = round(((mrp - price) / mrp) * 100, 1) if (mrp and price and mrp > price) else 0.0

        catalog_data.append({
            "id": p.id,
            "title": p.title,
            "store_name": store_name,
            "price": price,
            "mrp": mrp,
            "discount_pct": discount_pct,
            "currency": listing.currency if listing else "USD",
            "status": "ACTIVE",
            "url": listing.url if listing else ""
        })

    result = sync_all_catalog_to_sheet(catalog_data, spreadsheet_url)
    if not result.get("ok"):
        raise HTTPException(status_code=500, detail=result.get("message", "Sync failed"))

    return {"status": "success", "result": result}


# ─────────────────────────────────────────────────────────────────────────────
# Google Drive Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/drive/status")
@limiter.limit("30/minute")
async def get_drive_status(
    request: Request,
    _current_user: User = Depends(get_current_user),
):
    settings = get_drive_settings()
    has_creds = drive_creds_exist()
    folder_id = settings.get("folder_id", "")
    remote_meta = get_drive_backup_status(folder_id) if (has_creds and folder_id) else {"exists": False}

    return {
        "credentials_configured": has_creds,
        "enabled": settings.get("enabled", False),
        "folder_id": folder_id,
        "last_backup": settings.get("last_backup"),
        "remote_file": remote_meta
    }


@router.post("/drive/settings")
@limiter.limit("20/minute")
async def update_drive_settings(
    request: Request,
    req: DriveSettingsSchema,
    _current_user: User = Depends(get_current_user),
):
    saved = save_drive_settings(req.model_dump())
    return {"status": "success", "settings": saved}


@router.post("/drive/backup")
@limiter.limit("10/minute")
async def trigger_drive_backup(
    request: Request,
    _current_user: User = Depends(get_current_user),
):
    if not drive_creds_exist():
        raise HTTPException(
            status_code=400,
            detail="credentials.json not found in backend directory. Please configure Google Cloud service account."
        )

    res = backup_database_to_drive()
    if not res.get("ok"):
        raise HTTPException(status_code=500, detail=res.get("message", "Drive backup failed"))

    return {"status": "success", "backup": res}


# ─────────────────────────────────────────────────────────────────────────────
# APScheduler 6-Hour Scraping Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/scheduler/status")
@limiter.limit("60/minute")
async def get_scheduler_runtime_status(
    request: Request,
    _current_user: User = Depends(get_current_user),
):
    return get_scheduler_status()


@router.post("/scheduler/interval")
@limiter.limit("20/minute")
async def update_scheduler_interval(
    request: Request,
    req: SchedulerIntervalSchema,
    _current_user: User = Depends(get_current_user),
):
    seconds = req.interval_seconds
    if req.interval_hours is not None:
        seconds = int(req.interval_hours * 3600)
    
    if req.mode == "manual":
        return {"status": "success", "scheduler_status": set_auto_scrape("manual")}
    if not seconds or seconds < 7200:
        raise HTTPException(status_code=400, detail="Automatic checks cannot run more often than every 2 hours")

    status = set_auto_scrape("auto", seconds / 3600)
    return {
        "status": "success",
        "interval_seconds": seconds,
        "interval_hours": round(seconds / 3600, 2),
        "scheduler_status": status
    }


@router.post("/scheduler/trigger-all")
@limiter.limit("10/minute")
async def trigger_all_products_scrape_now(
    request: Request,
    _admin: User = Depends(require_admin_user),   # scrapes every product in the catalog: admin only
):
    """Trigger an immediate 6-hour scrape cycle across all products in background."""
    _spawn_background(scrape_all_active_catalog())
    return {
        "status": "dispatched",
        "message": "6-Hour catalog scraping cycle initiated in background"
    }


@router.post("/scheduler/trigger/{product_id}")
@limiter.limit("30/minute")
async def trigger_product_scrape_now(
    request: Request,
    product_id: int,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    product_exists = await db.scalar(select(Product.id).where(Product.id == product_id))
    if product_exists is None:
        raise HTTPException(status_code=404, detail=f"Product {product_id} was not found")
    from app.services import scheduler as _scheduler
    running = _scheduler._PRODUCT_LOCKS.get(product_id)
    if running is not None and running.locked():
        return {"status": "already_running", "product_id": product_id, "message": "A price check of this product is already running; it will not be started twice"}
    try:
        task = _spawn_background(check_single_product(product_id))
    except Exception as exc:
        logger.exception("Could not dispatch product scrape for %s", product_id)
        raise HTTPException(status_code=503, detail="The product scrape could not be dispatched") from exc
    return {
        "status": "dispatched",
        "product_id": product_id,
        "task_id": id(task),
        "message": "Price check running in background"
    }


# ─────────────────────────────────────────────────────────────────────────────
# Telegram Bot Webhook Endpoint
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/telegram/webhook")
@limiter.limit("60/minute")
async def handle_telegram_bot_webhook(
    request: Request,
    req: Dict[str, Any],
    db: AsyncSession = Depends(get_db)
):
    """
    Receives Telegram Bot updates, processes commands (/deals, /price, /track),
    and sends responses back via Telegram Bot API.
    """
    from app.services.telegram_bot import handle_telegram_command, send_telegram_message
    from app.core.config import settings
    import hmac

    # Anyone on the internet can POST here, so the caller must prove it is Telegram. When a secret is configured it
    # must match; with no secret configured the endpoint is only open in non-production (local testing).
    configured_secret = settings.TELEGRAM_WEBHOOK_SECRET
    supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if configured_secret:
        if not hmac.compare_digest(supplied_secret.encode("utf-8"), configured_secret.encode("utf-8")):
            raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret.")
    elif settings.is_production:
        raise HTTPException(status_code=403, detail="Telegram webhook is disabled until TELEGRAM_WEBHOOK_SECRET is configured.")

    message = req.get("message") or req.get("edited_message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text", "")

    if not chat_id or not text:
        return {"status": "ignored", "reason": "No message text or chat ID found"}

    reply_text = await handle_telegram_command(text, chat_id, db)
    
    bot_token = settings.TELEGRAM_BOT_TOKEN
    if bot_token:
        await send_telegram_message(bot_token, chat_id, reply_text)

    return {"status": "processed", "reply": reply_text, "chat_id": chat_id}

