"""
scheduler.py — Autonomous Background Price Scraping Scheduler for PriceHound Gen 5.

Powered by APScheduler (AsyncIOScheduler).
Default Interval: 6 Hours (21,600 seconds).

Provides:
  - Periodic automated catalog re-scraping every 6 hours across all active listings
  - Per-product customizable checking intervals (e.g. 1h, 3h, 6h, 12h, 24h)
  - Dynamic on-the-fly rescheduling via REST API without server restarts
  - Polite jitter & concurrency staggering to avoid IP rate limits / blocks
  - Automatic price drop detection, notification dispatch & Sheets row sync
"""

import asyncio
import logging
import random
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None
MIN_INTERVAL_SECONDS = 120           # 2-minute safety floor
DEFAULT_INTERVAL_SECONDS = 21600     # 6-Hour default (6 * 3600)
GLOBAL_CATALOG_JOB_ID = "global_catalog_scrape_job"

_global_interval = DEFAULT_INTERVAL_SECONDS


def _job_id(product_id: int) -> str:
    return f"product_check_{product_id}"


async def check_single_product(product_id: int):
    """
    Scheduled background task to re-scrape a specific product's listings using the 8-layer cascade.
    """
    await asyncio.sleep(random.uniform(0.5, 2.0))  # Anti-synchronous polite stagger

    try:
        from app.core.database import AsyncSessionLocal
        from app.models.product import Product
        from app.models.store_product import StoreProduct
        from app.models.price_history import PriceHistory
        from app.models.alert import PriceAlert
        from app.models.enums import DataSource
        from app.scraper.cascade import scraper_cascade
        from app.services.notifications import (
            trigger_price_alert,
            trigger_restock_alert,
            trigger_cross_store_arbitrage_alert,
            load_alert_settings
        )
        from app.services.cross_store_arbitrage import detect_cross_store_arbitrage
        from app.services.email import email_service
        from datetime import timedelta
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        async with AsyncSessionLocal() as session:
            stmt = select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id == product_id)
            result = await session.execute(stmt)
            product = result.scalar_one_or_none()

            if not product or not product.listings:
                return

            refreshed_listings = []

            for listing in product.listings:
                if not listing.in_stock and listing.data_source == DataSource.UNAVAILABLE:
                    continue

                # Intelligent Re-scrape Cadence by Store Tier:
                # Tier A (Flagships e.g. Amazon, Walmart): 1-2 hours (3,600s)
                # Tier B (Specialty e.g. Best Buy, B&H): 6 hours (21,600s)
                # Tier C (Long-tail / Catalog): 24 hours (86,400s)
                if listing.last_scraped_at:
                    elapsed_seconds = (datetime.now(timezone.utc) - listing.last_scraped_at).total_seconds()
                    store_tier = listing.store.tier if listing.store else None
                    tier_val = store_tier.value if hasattr(store_tier, "value") else str(store_tier or "").lower()
                    
                    required_interval = 21600  # Default 6h
                    if "tier_a" in tier_val or tier_val == "a":
                        required_interval = 3600  # 1h for major flagships
                    elif "tier_c" in tier_val or tier_val == "c":
                        required_interval = 86400  # 24h for long-tail catalog
                    
                    if elapsed_seconds < required_interval:
                        logger.debug(f"[Scheduler] Skipping {listing.url} - recently scraped ({int(elapsed_seconds)}s ago, tier interval {required_interval}s)")
                        continue

                from urllib.parse import urlparse
                domain = (urlparse(listing.url).netloc or "").lower().removeprefix("www.").strip()
                from app.scraper.polite_scraper import rate_limiter
                await rate_limiter.acquire_slot(domain)

                logger.info(f"[Scheduler] Re-checking #{product.id} ({product.title[:30]}) at {listing.url} (domain: {domain})")
                start_time = datetime.now(timezone.utc)
                scrape_res = await scraper_cascade.scrape(listing.url)
                duration_ms = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)

                scrape_data = None
                layer_used = "cascade"
                if isinstance(scrape_res, tuple):
                    scrape_data, layer_used = scrape_res
                elif hasattr(scrape_res, "price"):
                    scrape_data = scrape_res
                elif isinstance(scrape_res, dict):
                    price_val = scrape_res.get("price")
                    if price_val:
                        from app.scraper.base_parser import ScrapedData
                        scrape_data = ScrapedData(
                            title=scrape_res.get("title", product.title),
                            price=float(price_val),
                            original_price=float(scrape_res.get("mrp")) if scrape_res.get("mrp") else None,
                            currency=scrape_res.get("currency", listing.currency or "USD"),
                            in_stock=scrape_res.get("in_stock", True),
                            image_url=scrape_res.get("image_url"),
                            winning_selector=scrape_res.get("winning_selector")
                        )

                from app.models.scrape_attempt import ScrapeAttempt
                listing.last_scraped_at = datetime.now(timezone.utc)
                listing.scrape_attempt_count = (listing.scrape_attempt_count or 0) + 1

                # If scrape failed entirely (no data, or in-stock but price extraction failed)
                if not scrape_data or (scrape_data.in_stock and (not scrape_data.price or scrape_data.price <= 0)):
                    err_msg = f"Failed to extract valid price via {layer_used}"
                    listing.scrape_error = err_msg
                    listing.scrape_layer_used = layer_used

                    attempt = ScrapeAttempt(
                        store_id=listing.store_id,
                        store_product_id=listing.id,
                        url=listing.url,
                        success=False,
                        layer_used=layer_used,
                        error_message=err_msg,
                        error_category="PRICE_EXTRACTION_FAILED",
                        duration_ms=duration_ms,
                        attempted_at=datetime.now(timezone.utc)
                    )
                    session.add(attempt)
                    await session.commit()
                    logger.warning(f"[Scheduler] Scrape failed for #{product.id} listing {listing.id}: {err_msg}")
                    continue

                old_price = listing.current_price
                old_in_stock = bool(listing.in_stock)
                new_in_stock = bool(scrape_data.in_stock)
                new_price = float(scrape_data.price) if scrape_data.price and scrape_data.price > 0 else old_price
                mrp = float(scrape_data.original_price) if scrape_data.original_price else None
                discount_pct = round(((mrp - new_price) / mrp * 100), 1) if mrp and new_price and mrp > new_price else None

                # Check restock transition
                if not old_in_stock and new_in_stock and new_price:
                    store_name = listing.store.name if listing.store else "Store"
                    trigger_restock_alert(
                        product_title=product.title,
                        store_name=store_name,
                        price=new_price,
                        currency_code=listing.currency or "USD",
                        product_url=listing.url,
                        image_url=product.image_url or ""
                    )
                # Evaluate price anomaly vs historic price
                is_anomalous = False
                if old_price and old_price > 0 and new_price and new_price > 0:
                    ratio = new_price / old_price
                    if ratio < 0.15 or ratio > 6.0:
                        is_anomalous = True
                        logger.warning(f"[Scheduler PriceSanity] Listing {listing.id} price change from {old_price} to {new_price} (ratio: {ratio:.2f}) flagged as FLAGGED_ANOMALY.")

                item_data_source = DataSource.FLAGGED_ANOMALY if is_anomalous else DataSource.SCRAPED_LIVE

                # Update listing on success
                if new_price and new_price > 0:
                    listing.current_price = new_price
                if mrp:
                    listing.original_price = mrp
                if discount_pct is not None:
                    listing.discount_percent = discount_pct
                listing.in_stock = new_in_stock
                listing.data_source = item_data_source
                listing.scrape_layer_used = layer_used
                listing.scrape_error = None
                listing.scrape_success_count = (listing.scrape_success_count or 0) + 1
                if scrape_data.winning_selector:
                    listing.winning_selector = scrape_data.winning_selector
                if scrape_data.html_snapshot:
                    listing.last_html_snapshot = scrape_data.html_snapshot

                # Record successful ScrapeAttempt row
                attempt = ScrapeAttempt(
                    store_id=listing.store_id,
                    store_product_id=listing.id,
                    url=listing.url,
                    success=True,
                    layer_used=layer_used,
                    winning_selector=scrape_data.winning_selector,
                    html_snapshot=scrape_data.html_snapshot,
                    extracted_price=new_price,
                    duration_ms=duration_ms,
                    attempted_at=datetime.now(timezone.utc)
                )
                session.add(attempt)

                # Record PriceHistory ONLY when valid numeric price was extracted
                if new_price and new_price > 0 and scrape_data.price and scrape_data.price > 0:
                    stmt_ph = (
                        select(PriceHistory)
                        .where(PriceHistory.store_product_id == listing.id)
                        .order_by(PriceHistory.recorded_at.desc())
                        .limit(1)
                    )
                    last_ph = (await session.execute(stmt_ph)).scalar_one_or_none()

                    should_record = False
                    if not last_ph:
                        should_record = True
                    elif abs((new_price or 0) - (last_ph.price or 0)) > 0.001:
                        should_record = True
                    elif (datetime.now(timezone.utc) - last_ph.recorded_at).total_seconds() >= 86400:
                        should_record = True

                    if should_record:
                        history_entry = PriceHistory(
                            store_product_id=listing.id,
                            price=new_price,
                            currency=listing.currency or "USD",
                            data_source=item_data_source,
                            scrape_layer=layer_used,
                            recorded_at=datetime.now(timezone.utc)
                        )
                        session.add(history_entry)


                logger.info(f"[Scheduler] Listing #{listing.id} updated -> Price: {new_price}, MRP: {mrp}, Discount: {discount_pct}%")

                refreshed_listings.append({
                    "store_name": listing.store.name if listing.store else "Store",
                    "store_domain": listing.store.domain if listing.store else "",
                    "current_price": new_price,
                    "currency": listing.currency or "USD",
                    "url": listing.url,
                    "in_stock": new_in_stock
                })

                # Fetch per-user alerts for this product
                stmt_alerts = (
                    select(PriceAlert)
                    .options(selectinload(PriceAlert.user))
                    .where(PriceAlert.product_id == product.id, PriceAlert.is_active == True)
                )
                user_alerts = (await session.execute(stmt_alerts)).scalars().all()

                alert_settings = load_alert_settings()
                cooldown_hours = float(alert_settings.get("alert_cooldown_hours", 6.0))
                min_drop_pct = float(alert_settings.get("min_drop_pct", 5.0))
                now_utc = datetime.now(timezone.utc)

                # Evaluate per-user alerts with cooldown enforcement
                for alert in user_alerts:
                    # Check cooldown
                    if alert.last_triggered_at:
                        last_trig = alert.last_triggered_at
                        if last_trig.tzinfo is None:
                            last_trig = last_trig.replace(tzinfo=timezone.utc)
                        if now_utc - last_trig < timedelta(hours=cooldown_hours):
                            logger.debug(f"[Scheduler] Alert #{alert.id} skipped due to active {cooldown_hours}h cooldown.")
                            continue
                    alert_curr = getattr(alert, "currency", None) or "USD"
                    list_curr = listing.currency or "USD"
                    from app.services.currency import convert_currency
                    norm_new_price = convert_currency(new_price, list_curr, alert_curr)
                    norm_old_price = convert_currency(old_price, list_curr, alert_curr) if old_price else None

                    hit_target = bool(alert.target_price and norm_new_price <= alert.target_price)
                    hit_drop_pct = bool(norm_old_price and norm_old_price > norm_new_price and (((norm_old_price - norm_new_price) / norm_old_price * 100.0) >= min_drop_pct))
                    is_restock_alert = bool(not old_in_stock and new_in_stock and new_price and (alert.notify_on_restock or getattr(alert, "alert_type", None) == "RESTOCK"))

                    if hit_target or hit_drop_pct or is_restock_alert:
                        alert.last_triggered_at = now_utc
                        store_name = listing.store.name if listing.store else "Store"
                        if alert.user:
                            digest_freq = getattr(alert.user, "digest_frequency", "instant") or "instant"
                            if digest_freq != "instant":
                                from app.services.digest import queue_digest_notification
                                await queue_digest_notification(
                                    session=session,
                                    user_id=alert.user.id,
                                    product_id=product.id,
                                    product_title=product.title,
                                    new_price=new_price,
                                    old_price=old_price,
                                    target_price=alert.target_price,
                                    currency=listing.currency or "USD",
                                    store_name=store_name,
                                    url=listing.url,
                                    event_type="restock" if is_restock_alert else "price_drop"
                                )
                            elif alert.user.email:
                                user_display = getattr(alert.user, "full_name", None) or (alert.user.email.split("@")[0] if alert.user.email else "Shopper")
                                if is_restock_alert:
                                    await asyncio.to_thread(
                                        email_service.send_restock_alert_email,
                                        to_email=alert.user.email,
                                        user_name=user_display,
                                        product_title=product.title,
                                        store_name=store_name,
                                        price=new_price,
                                        product_url=listing.url,
                                        currency=listing.currency or "USD"
                                    )
                                else:
                                    await asyncio.to_thread(
                                        email_service.send_price_alert_email,
                                        to_email=alert.user.email,
                                        user_name=user_display,
                                        product_title=product.title,
                                        old_price=old_price or new_price,
                                        new_price=new_price,
                                        target_price=alert.target_price,
                                        product_url=listing.url,
                                        currency=listing.currency or "USD"
                                    )


                # Fire global Desktop Toast and Webhooks
                store_name = listing.store.name if listing.store else "Store"
                norm_targets = [
                    convert_currency(a.target_price, getattr(a, "currency", "USD") or "USD", listing.currency or "USD")
                    for a in user_alerts
                    if a.target_price is not None
                ]
                lowest_target = min(norm_targets, default=None)
                trigger_price_alert(
                    product_title=product.title,
                    current_price=new_price,
                    target_price=lowest_target,
                    old_price=old_price,
                    mrp=mrp,
                    discount_pct=discount_pct,
                    currency_code=listing.currency or "USD",
                    store_name=store_name,
                    product_url=listing.url,
                    image_url=product.image_url or ""
                )

            # Check cross-store arbitrage across refreshed listings
            if len(refreshed_listings) >= 2:
                arb = detect_cross_store_arbitrage(
                    product_title=product.title,
                    listings=refreshed_listings,
                    user_currency="USD"
                )
                if arb and arb.get("has_arbitrage"):
                    trigger_cross_store_arbitrage_alert(arb)

            await session.commit()

    except Exception as e:
        logger.error(f"[Scheduler] Error executing background check for product #{product_id}: {e}")



async def scrape_all_active_catalog():
    """
    Periodic job: Scrapes all active products every 6 hours with randomized delays.
    """
    logger.info(f"[Scheduler] Starting periodic 6-hour catalog scrape run...")
    try:
        from app.core.database import AsyncSessionLocal
        from app.models.product import Product
        from sqlalchemy import select

        async with AsyncSessionLocal() as session:
            stmt = select(Product.id)
            product_ids = (await session.execute(stmt)).scalars().all()

        logger.info(f"[Scheduler] Found {len(product_ids)} products to re-verify.")
        for pid in product_ids:
            await check_single_product(pid)
            await asyncio.sleep(random.uniform(1.0, 3.0))

        logger.info("[Scheduler] Completed 6-hour catalog scrape cycle.")

    except Exception as e:
        logger.error(f"[Scheduler] Error in periodic catalog scrape run: {e}")


def set_global_interval(seconds: int):
    """Dynamically update the global recurring interval and reschedule the job."""
    global _global_interval, _scheduler
    _global_interval = max(MIN_INTERVAL_SECONDS, seconds)

    if _scheduler and _scheduler.running:
        try:
            _scheduler.reschedule_job(
                GLOBAL_CATALOG_JOB_ID,
                trigger=IntervalTrigger(seconds=_global_interval)
            )
            logger.info(f"[Scheduler] Rescheduled global catalog scrape every {_global_interval}s ({_global_interval/3600:.1f}h)")
        except Exception as e:
            logger.warning(f"[Scheduler] Could not reschedule job directly ({e}), re-adding job")
            _scheduler.add_job(
                scrape_all_active_catalog,
                trigger="interval",
                seconds=_global_interval,
                id=GLOBAL_CATALOG_JOB_ID,
                replace_existing=True
            )


def schedule_product_job(product_id: int, interval_seconds: Optional[int] = None):
    """Register or update scheduled job for a specific product."""
    if _scheduler is None or not _scheduler.running:
        return

    interval = max(MIN_INTERVAL_SECONDS, interval_seconds or _global_interval)
    jid = _job_id(product_id)

    _scheduler.add_job(
        check_single_product,
        trigger="interval",
        seconds=interval,
        id=jid,
        args=[product_id],
        replace_existing=True,
    )
    logger.info(f"[Scheduler] Registered product job {jid} every {interval}s")


def remove_product_job(product_id: int):
    """Remove a scheduled job when a product is deleted or deactivated."""
    if _scheduler and _scheduler.running:
        try:
            _scheduler.remove_job(_job_id(product_id))
        except Exception:
            pass


def start_scheduler(global_interval: int = DEFAULT_INTERVAL_SECONDS):
    """Initialize and start the APScheduler instance with 6-hour recurring catalog task."""
    global _scheduler, _global_interval
    _global_interval = max(MIN_INTERVAL_SECONDS, global_interval)

    if _scheduler is None:
        _scheduler = AsyncIOScheduler()

    if not _scheduler.running:
        _scheduler.start()
        # Add the 6-hour recurring catalog scrape job
        _scheduler.add_job(
            scrape_all_active_catalog,
            trigger="interval",
            seconds=_global_interval,
            id=GLOBAL_CATALOG_JOB_ID,
            replace_existing=True
        )
        logger.info(f"[Scheduler] APScheduler started (global 6h interval: {_global_interval}s)")


def stop_scheduler():
    """Gracefully shut down APScheduler."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("[Scheduler] APScheduler stopped")


def get_scheduler_status() -> Dict[str, Any]:
    """Retrieve runtime diagnostics of the scheduler."""
    is_running = bool(_scheduler and _scheduler.running)
    jobs_count = len(_scheduler.get_jobs()) if is_running else 0
    return {
        "running": is_running,
        "active_jobs_count": jobs_count,
        "global_interval_seconds": _global_interval,
        "global_interval_hours": round(_global_interval / 3600, 2),
        "default_schedule": "Every 6 Hours" if _global_interval == 21600 else f"Every {_global_interval/3600:.1f} Hours",
    }
