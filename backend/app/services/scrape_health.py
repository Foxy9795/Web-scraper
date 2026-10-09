from datetime import datetime, timezone
from typing import Dict, Any, List
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.scrape_attempt import ScrapeAttempt


async def compute_scrape_health_report(db: AsyncSession) -> Dict[str, Any]:
    """
    Computes per-store and global scraper health telemetry.
    Surfaces success rates, failure root causes, winning selectors, and layer distributions.
    """
    # 1. Fetch all stores with listings
    stmt_stores = select(Store).options(selectinload(Store.listings)).order_by(Store.name.asc())
    stores = (await db.execute(stmt_stores)).scalars().all()

    store_metrics: List[Dict[str, Any]] = []
    global_total_attempts = 0
    global_total_success = 0
    global_total_failures = 0
    healthy_count = 0
    degraded_count = 0
    never_attempted_count = 0
    drifting_stores = 0
    attention_count = 0

    for store in stores:
        listings = store.listings or []
        listing_ids = [l.id for l in listings]

        # Query scrape_attempts for this store
        stmt_attempts = (
            select(ScrapeAttempt)
            .where(ScrapeAttempt.store_id == store.id)
            .order_by(ScrapeAttempt.attempted_at.desc())
            .limit(100)
        )
        attempts = (await db.execute(stmt_attempts)).scalars().all()

        total_attempts = len(attempts)
        successes = sum(1 for a in attempts if a.success)
        failures = total_attempts - successes
        success_rate = round((successes / total_attempts * 100), 1) if total_attempts > 0 else 0.0

        # Fallback to StoreProduct aggregate columns if no ScrapeAttempt rows logged yet
        if total_attempts == 0 and listings:
            agg_attempts = sum(l.scrape_attempt_count for l in listings)
            agg_success = sum(l.scrape_success_count for l in listings)
            if agg_attempts > 0:
                total_attempts = agg_attempts
                successes = agg_success
                failures = total_attempts - successes
                success_rate = round((successes / total_attempts * 100), 1)

        # Winning selector breakdown
        selector_counts: Dict[str, int] = {}
        for a in attempts:
            if a.success and a.winning_selector:
                selector_counts[a.winning_selector] = selector_counts.get(a.winning_selector, 0) + 1
        for l in listings:
            if l.winning_selector and l.winning_selector not in selector_counts:
                selector_counts[l.winning_selector] = selector_counts.get(l.winning_selector, 0) + (l.scrape_success_count or 1)

        # Failure reasons breakdown
        failure_reasons: Dict[str, int] = {}
        for a in attempts:
            if not a.success and a.error_message:
                failure_reasons[a.error_message] = failure_reasons.get(a.error_message, 0) + 1
        for l in listings:
            if l.scrape_error and l.scrape_error not in failure_reasons:
                failure_reasons[l.scrape_error] = failure_reasons.get(l.scrape_error, 0) + 1

        # Selector drift: scrapes that succeeded, but the selector that read the price last time no longer matched / disagreed.
        drift_events = sum(1 for a in attempts if a.success and (a.error_category or "") in ("SELECTOR_DRIFTED", "SELECTOR_CONFLICT"))
        drift_rate = round(drift_events / successes * 100, 1) if successes else 0.0
        failure_categories: Dict[str, int] = {}
        for a in attempts:
            if not a.success:
                key = a.error_category or "UNCATEGORIZED"
                failure_categories[key] = failure_categories.get(key, 0) + 1

        most_common_failure = max(failure_reasons.items(), key=lambda x: x[1])[0] if failure_reasons else None
        last_error = next((a.error_message for a in attempts if not a.success and a.error_message), None)
        if not last_error:
            last_error = next((l.scrape_error for l in listings if l.scrape_error), None)

        last_attempted_at = attempts[0].attempted_at.isoformat() if attempts else None
        last_success_at = next((a.attempted_at.isoformat() for a in attempts if a.success), None)
        if not last_success_at:
            last_success_at = max((l.last_scraped_at.isoformat() for l in listings if l.last_scraped_at and not l.scrape_error), default=None)

        last_layer = attempts[0].layer_used if attempts else None
        if not last_layer:
            last_layer = next((l.scrape_layer_used for l in listings if l.scrape_layer_used), None)

        # Store Status Health Classification
        if total_attempts == 0:
            status = "NEVER_ATTEMPTED"
            never_attempted_count += 1
        elif success_rate >= 70.0:
            status = "HEALTHY"
            healthy_count += 1
        elif success_rate > 0:
            status = "DEGRADED"
            degraded_count += 1
        else:
            status = "CRITICAL_FAIL"
            degraded_count += 1

        needs_attention = status in ("DEGRADED", "CRITICAL_FAIL") or (successes >= 3 and drift_rate >= 30.0)
        if drift_events:
            drifting_stores += 1
        if needs_attention:
            attention_count += 1
        global_total_attempts += total_attempts
        global_total_success += successes
        global_total_failures += failures

        store_metrics.append({
            "store_id": store.id,
            "store_name": store.name,
            "domain": store.domain,
            "store_domain": store.domain,
            "tier": store.tier.value if hasattr(store.tier, "value") else str(store.tier),
            "store_tier": store.tier.value if hasattr(store.tier, "value") else str(store.tier),
            "health_status": status,
            "status": status,
            "listings_count": len(listings),
            "total_attempts": total_attempts,
            "successes": successes,
            "success_count": successes,
            "failures": failures,
            "failure_count": failures,
            "success_rate": success_rate,
            "success_rate_pct": success_rate,
            "last_attempted_at": last_attempted_at,
            "last_success_at": last_success_at,
            "last_successful_scrape_at": last_success_at,
            "last_layer": last_layer,
            "last_layer_used": last_layer,
            "most_common_failure": most_common_failure,
            "most_common_failure_reason": most_common_failure,
            "last_error_sample": last_error,
            "winning_selectors": selector_counts,
            "failure_reasons": failure_reasons,
            "failure_categories": failure_categories,
            "selector_drift_events": drift_events,
            "selector_drift_rate_pct": drift_rate,
            "needs_attention": needs_attention,
        })

    global_rate = round((global_total_success / global_total_attempts * 100), 1) if global_total_attempts > 0 else 0.0

    summary_dict = {
        "total_stores": len(stores),
        "healthy_stores": healthy_count,
        "degraded_stores": degraded_count,
        "never_attempted_stores": never_attempted_count,
        "global_total_attempts": global_total_attempts,
        "global_total_success": global_total_success,
        "global_total_failures": global_total_failures,
        "global_success_rate": global_rate,
        "global_success_rate_pct": global_rate,
        "total_registered_stores": len(stores),
        "total_active_listings": sum(len(s.listings or []) for s in stores),
        "total_scrape_attempts_analyzed": global_total_attempts,
        "healthy_stores_count": healthy_count,
        "degraded_stores_count": degraded_count,
        "never_attempted_stores_count": never_attempted_count,
        "stores_with_selector_drift": drifting_stores,
        "stores_needing_attention": attention_count,
        "generated_at": datetime.now(timezone.utc).isoformat()
    }

    return {
        "summary": summary_dict,
        "global_summary": summary_dict,
        "stores": store_metrics,
        "generated_at": datetime.now(timezone.utc).isoformat()
    }
