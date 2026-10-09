from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import require_admin_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.services.audit import audit_engine
from app.services.scrape_health import compute_scrape_health_report

# Operational telemetry (error samples, URLs, store health) is for administrators only.
router = APIRouter(tags=["Self-Audit Health Engine"], dependencies=[Depends(require_admin_user)])


@router.get("/audit/health")
@limiter.limit("30/minute")
async def get_system_audit_health(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Runs the comprehensive 8-check SQL self-audit health engine on the live database.
    Evaluates duplicate products, currency mismatches, rating coverage, price outliers,
    duplicate domains, zero-price items, data provenance, and guardrail fallback constants.
    """
    report = await audit_engine.run_full_audit(db)
    return report


@router.get("/admin/scrape-health")
@router.get("/audit/scrape-health")
@limiter.limit("30/minute")
async def get_scrape_health_telemetry(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Returns forensic scraper visibility:
    - Per-store success rate over last N attempts
    - Last successful scrape timestamp
    - Winning selector match frequencies
    - Root cause failure categories and error samples
    """
    return await compute_scrape_health_report(db)

