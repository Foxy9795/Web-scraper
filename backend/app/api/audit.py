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


@router.get("/audit/store-diagnostics")
@limiter.limit("30/minute")
async def get_store_diagnostics(request: Request):
    """
    Returns store sweep coverage, banned/walled hosts, and learned per-domain fetch strategies.
    """
    import json
    import os
    from collections import Counter
    from app.core.config import settings
    from app.services.arrivals_sweep import sweep_status

    def _read_json(name: str, default):
        path = settings.data_path(name)
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return default

    banned_raw = _read_json("banned_hosts.json", {})
    banned_list = [
        {"host": k, **(v if isinstance(v, dict) else {"reason": str(v)})}
        for k, v in (banned_raw.items() if isinstance(banned_raw, dict) else [])
    ]
    strategies_raw = _read_json("domain_strategies.json", {})
    layer_counts: Counter = Counter()
    strategy_rows = []
    if isinstance(strategies_raw, dict):
        for host, info in sorted(strategies_raw.items()):
            layer = info.get("layer") or info.get("strategy") if isinstance(info, dict) else str(info)
            if layer:
                layer_counts[str(layer)] += 1
            strategy_rows.append({"host": host, "layer": layer, **(info if isinstance(info, dict) else {})})

    return {
        "sweep": sweep_status(),
        "banned_hosts": {"count": len(banned_list), "hosts": banned_list[:50]},
        "domain_strategies": {
            "count": len(strategy_rows),
            "by_layer": dict(layer_counts.most_common(12)),
            "hosts": strategy_rows[:50],
        },
    }

