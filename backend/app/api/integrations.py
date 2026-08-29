"""
integrations.py — Cloud & Autonomous Automation Endpoints for PriceHound Gen 5.

Provides API routes for:
  - Google Sheets Real-Time Synchronization
  - Google Drive Automated Database Backups
  - APScheduler Runtime Status, 6-Hour Scraping Interval Management & On-Demand Triggers
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.sheets_sync import (
    credentials_exist as sheets_creds_exist,
    get_sheets_settings,
    save_sheets_settings,
    sync_all_catalog_to_sheet,
    sync_product_to_sheet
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
    schedule_product_job,
    check_single_product,
    scrape_all_active_catalog,
    set_global_interval
)

router = APIRouter(prefix="/integrations", tags=["Cloud Integrations & Scheduler"])


class SheetsSettingsSchema(BaseModel):
    enabled: bool = True
    spreadsheet_url: str


class DriveSettingsSchema(BaseModel):
    enabled: bool = True
    folder_id: str


class SchedulerIntervalSchema(BaseModel):
    interval_hours: Optional[float] = None
    interval_seconds: Optional[int] = None


# ─────────────────────────────────────────────────────────────────────────────
# Google Sheets Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/sheets/status")
async def get_sheets_status():
    settings = get_sheets_settings()
    has_creds = sheets_creds_exist()
    return {
        "credentials_configured": has_creds,
        "enabled": settings.get("enabled", False),
        "spreadsheet_url": settings.get("spreadsheet_url", ""),
        "last_sync": settings.get("last_sync")
    }


@router.post("/sheets/settings")
async def update_sheets_settings(req: SheetsSettingsSchema):
    saved = save_sheets_settings(req.model_dump())
    return {"status": "success", "settings": saved}


@router.post("/sheets/sync")
async def trigger_sheets_sync(db: AsyncSession = Depends(get_db)):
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
async def get_drive_status():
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
async def update_drive_settings(req: DriveSettingsSchema):
    saved = save_drive_settings(req.model_dump())
    return {"status": "success", "settings": saved}


@router.post("/drive/backup")
async def trigger_drive_backup():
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
async def get_scheduler_runtime_status():
    return get_scheduler_status()


@router.post("/scheduler/interval")
async def update_scheduler_interval(req: SchedulerIntervalSchema):
    seconds = req.interval_seconds
    if req.interval_hours is not None:
        seconds = int(req.interval_hours * 3600)
    
    if not seconds or seconds < 120:
        raise HTTPException(status_code=400, detail="Minimum interval is 120 seconds (2 minutes)")

    set_global_interval(seconds)
    return {
        "status": "success",
        "interval_seconds": seconds,
        "interval_hours": round(seconds / 3600, 2),
        "scheduler_status": get_scheduler_status()
    }


@router.post("/scheduler/trigger-all")
async def trigger_all_products_scrape_now():
    """Trigger an immediate 6-hour scrape cycle across all products in background."""
    import asyncio
    asyncio.create_task(scrape_all_active_catalog())
    return {
        "status": "dispatched",
        "message": "6-Hour catalog scraping cycle initiated in background"
    }


@router.post("/scheduler/trigger/{product_id}")
async def trigger_product_scrape_now(product_id: int):
    import asyncio
    asyncio.create_task(check_single_product(product_id))
    return {
        "status": "dispatched",
        "product_id": product_id,
        "message": "Price check running in background"
    }
