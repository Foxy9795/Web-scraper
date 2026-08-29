from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.audit import audit_engine
from app.services.scrape_health import compute_scrape_health_report

router = APIRouter(tags=["Self-Audit Health Engine"])


@router.get("/audit/health")
async def get_system_audit_health(db: AsyncSession = Depends(get_db)):
    """
    Runs the comprehensive 8-check SQL self-audit health engine on the live database.
    Evaluates duplicate products, currency mismatches, rating coverage, price outliers,
    duplicate domains, zero-price items, data provenance, and guardrail fallback constants.
    """
    report = await audit_engine.run_full_audit(db)
    return report


@router.get("/admin/scrape-health")
@router.get("/audit/scrape-health")
async def get_scrape_health_telemetry(db: AsyncSession = Depends(get_db)):
    """
    Returns forensic scraper visibility:
    - Per-store success rate over last N attempts
    - Last successful scrape timestamp
    - Winning selector match frequencies
    - Root cause failure categories and error samples
    """
    return await compute_scrape_health_report(db)

