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
from datetime import datetime, timedelta, timezone

from app.services.currency import convert_currency
from app.scraper import offer_details
from app.scraper.provenance import witness_to_json
from typing import Optional, Dict, Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger


def _as_utc(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes for DateTime(timezone=True) columns; they were stored as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None
MIN_INTERVAL_SECONDS = 120           # 2-minute safety floor
DEFAULT_INTERVAL_SECONDS = 21600     # 6-Hour default (6 * 3600)
GLOBAL_CATALOG_JOB_ID = "global_catalog_scrape_job"

_global_interval = DEFAULT_INTERVAL_SECONDS


def _job_id(product_id: int) -> str:
    return f"product_check_{product_id}"


BROWSER_OWNED_HOURS = 24


def _owned_by_browser(listing, now: datetime) -> bool:
    """
    A listing whose latest reading came from the user's own browser (the store refuses the server) and is under a day old is kept fresh by the
    browser extension. A server scrape of it would only be blocked again, so the scheduler leaves it alone until the browser reading is a day old.
    """
    if getattr(listing, "scrape_layer_used", None) != "BROWSER_EXTENSION" or not listing.last_scraped_at:
        return False
    return (now - _as_utc(listing.last_scraped_at)).total_seconds() < BROWSER_OWNED_HOURS * 3600


async def _required_interval_for(session, listing, product_id: int, now: datetime) -> int:
    """Loads the cadence inputs for one listing (30 days of trusted history, active alert targets, recent attempts)."""
    from sqlalchemy import select
    from app.models.alert import PriceAlert
    from app.models.enums import DataSource
    from app.models.price_history import PriceHistory
    from app.models.scrape_attempt import ScrapeAttempt
    from app.services.scrape_cadence import consecutive_failures, failure_kind, required_interval_seconds

    hist_rows = (await session.execute(
        select(PriceHistory.recorded_at, PriceHistory.price, PriceHistory.data_source)
        .where(PriceHistory.store_product_id == listing.id, PriceHistory.recorded_at >= now - timedelta(days=30))
    )).all()
    history = [(r.recorded_at, r.price) for r in hist_rows if r.data_source != DataSource.FLAGGED_ANOMALY]
    alerts = (await session.execute(
        select(PriceAlert.target_price, PriceAlert.currency).where(PriceAlert.product_id == product_id, PriceAlert.is_active == True)  # noqa: E712
    )).all()
    attempts = (await session.execute(
        select(ScrapeAttempt.success, ScrapeAttempt.error_category).where(ScrapeAttempt.store_product_id == listing.id).order_by(ScrapeAttempt.attempted_at.desc()).limit(8)
    )).all()
    return required_interval_seconds(
        tier=listing.store.tier if listing.store else None,
        history=history,
        now=now,
        current_price=listing.current_price,
        currency=listing.currency,
        alert_targets=[(t, c) for t, c in alerts],
        consecutive_failures=consecutive_failures([a.success for a in attempts]),
        failure_kind=failure_kind(next((a.error_category for a in attempts if not a.success), None)),
    )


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
        from app.services.price_sanity import is_price_anomalous, is_confirmed_by_previous_reading, recent_trusted_prices, reference_price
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

                if _owned_by_browser(listing, datetime.now(timezone.utc)):
                    logger.debug(f"[Scheduler] Skipping {listing.url}: read by the browser extension in the last {BROWSER_OWNED_HOURS} h")
                    continue

                # Adaptive re-scrape cadence (services/scrape_cadence.py): store tier, price volatility, closeness to an alert
                # target and consecutive failures decide when THIS listing is due again.
                if listing.last_scraped_at:
                    now_utc = datetime.now(timezone.utc)
                    required_interval = await _required_interval_for(session, listing, product.id, now_utc)
                    elapsed_seconds = (now_utc - _as_utc(listing.last_scraped_at)).total_seconds()
                    if elapsed_seconds < required_interval:
                        logger.debug(f"[Scheduler] Skipping {listing.url} - not due ({int(elapsed_seconds)}s since last scrape, adaptive interval {required_interval}s)")
                        continue

                from urllib.parse import urlparse
                domain = (urlparse(listing.url).netloc or "").lower().removeprefix("www.").strip()
                from app.scraper.polite_scraper import rate_limiter
                await rate_limiter.acquire_slot(domain)

                logger.info(f"[Scheduler] Re-checking #{product.id} ({product.title[:30]}) at {listing.url} (domain: {domain})")
                start_time = datetime.now(timezone.utc)
                from app.scraper.cascade import FORCE_FRESH, LAST_FAILURE_REASON, SELECTOR_HINT
                hint_token = SELECTOR_HINT.set(listing.winning_selector)  # task-local: lets the cascade replay last time's selector
                fresh_token = FORCE_FRESH.set(True)                         # a scheduled check must see the live page, not the dedupe cache
                LAST_FAILURE_REASON.set("")
                try:
                    scrape_res = await scraper_cascade.scrape(listing.url)
                finally:
                    FORCE_FRESH.reset(fresh_token)
                    SELECTOR_HINT.reset(hint_token)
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

                # Identity check: a redirect, a search fallback or a re-used URL can hand back a *different* product.
                # Never let that overwrite this listing's price.
                if scrape_data and scrape_data.title and product.title:
                    from app.scraper.dedup import calculate_token_similarity
                    if calculate_token_similarity(product.title, scrape_data.title) < 0.15:
                        logger.warning(
                            f"[Scheduler Identity] Listing {listing.id}: scraped title {scrape_data.title[:50]!r} does not match "
                            f"tracked product {product.title[:50]!r}; reading discarded."
                        )
                        scrape_data = None
                        layer_used = "IDENTITY_MISMATCH"

                # Condition guard: a "new" listing must never be repriced from a used / refurbished offer (or the reverse).
                if scrape_data and scrape_data.condition and listing.condition and scrape_data.condition != listing.condition:
                    logger.warning(
                        f"[Scheduler Condition] Listing {listing.id}: tracked as {listing.condition!r} but the page now offers {scrape_data.condition!r}; reading discarded."
                    )
                    scrape_data = None
                    layer_used = "CONDITION_MISMATCH"

                # If scrape failed entirely (no data, or in-stock but price extraction failed)
                if not scrape_data or (scrape_data.in_stock and (not scrape_data.price or scrape_data.price <= 0)):
                    failure_category = LAST_FAILURE_REASON.get() or "PRICE_EXTRACTION_FAILED"   # why the cascade gave up: decides how soon to retry
                    err_msg = f"Failed to extract valid price via {layer_used}" + (f" ({failure_category})" if failure_category != "PRICE_EXTRACTION_FAILED" else "")
                    listing.scrape_error = err_msg    # `scrape_layer_used` keeps naming the layer behind the last good price, never "FAILED"

                    attempt = ScrapeAttempt(
                        store_id=listing.store_id,
                        store_product_id=listing.id,
                        url=listing.url,
                        success=False,
                        layer_used=layer_used,
                        error_message=err_msg,
                        error_category=failure_category,
                        duration_ms=duration_ms,
                        attempted_at=datetime.now(timezone.utc)
                    )
                    session.add(attempt)
                    await session.commit()
                    logger.warning(f"[Scheduler] Scrape failed for #{product.id} listing {listing.id}: {err_msg}")
                    continue

                old_price = listing.current_price
                old_in_stock = bool(listing.in_stock)
                # Stock is only updated when the page actually said something: a default True is not "back in stock".
                stock_known = bool(getattr(scrape_data, "in_stock_known", True))
                new_in_stock = bool(scrape_data.in_stock) if stock_known else old_in_stock
                new_price = float(scrape_data.price) if scrape_data.price and scrape_data.price > 0 else old_price
                mrp = float(scrape_data.original_price) if scrape_data.original_price else None
                discount_pct = round(((mrp - new_price) / mrp * 100), 1) if mrp and new_price and mrp > new_price else None

                # Price sanity gate: an implausible jump is held back until a second, consistent reading
                # confirms it, so a parsing slip never overwrites the price, triggers alerts, or becomes the
                # permanent "all-time low".
                # A reading that the page's own meta/microdata contradict is treated like an anomaly *when it changes the price*.
                corroboration_conflict = (
                    getattr(scrape_data, "price_corroboration", None) == "conflict"
                    and old_price and new_price and abs(new_price - old_price) / old_price > 0.01
                )
                recent_prices = await recent_trusted_prices(session, listing.id)
                if is_price_anomalous(old_price, new_price, recent_prices) or corroboration_conflict:
                    stmt_prev = (
                        select(PriceHistory)
                        .where(PriceHistory.store_product_id == listing.id)
                        .order_by(PriceHistory.recorded_at.desc())
                        .limit(2)
                    )
                    last_two = (await session.execute(stmt_prev)).scalars().all()
                    previous_reading = last_two[0] if last_two else None
                    # A jump away from the listing's median needs three consistent readings in a row, not two.
                    median_ref = reference_price(recent_prices)
                    far_from_median = bool(median_ref) and not (0.5 <= new_price / median_ref <= 2.5)
                    earlier_reading = (last_two[1] if len(last_two) > 1 else None) if far_from_median else None
                    if far_from_median and earlier_reading is None:
                        confirmed = False
                    else:
                        confirmed = is_confirmed_by_previous_reading(previous_reading, new_price, earlier_reading)
                    if not confirmed:
                        logger.warning(
                            f"[Scheduler PriceSanity] Listing {listing.id}: {old_price} -> {new_price} held for confirmation "
                            f"(no alert, listing price unchanged)."
                        )
                        session.add(PriceHistory(
                            store_product_id=listing.id,
                            price=new_price,
                            currency=listing.currency or "USD",
                            data_source=DataSource.FLAGGED_ANOMALY,
                            scrape_layer=layer_used,
                            recorded_at=datetime.now(timezone.utc)
                        ))
                        listing.scrape_error = "Price change held for confirmation (implausible jump)"
                        listing.scrape_layer_used = layer_used
                        await session.commit()
                        continue

                # Check restock transition
                if not old_in_stock and new_in_stock and new_price:
                    store_name = listing.store.name if listing.store else "Store"
                    await asyncio.to_thread(
                        trigger_restock_alert,
                        product_title=product.title,
                        store_name=store_name,
                        price=new_price,
                        currency_code=listing.currency or "USD",
                        product_url=listing.url,
                        image_url=product.image_url or ""
                    )
                # Anything reaching this point passed the sanity gate above (normal move or confirmed change).
                item_data_source = DataSource.SCRAPED_LIVE

                # Update listing on success
                if new_price and new_price > 0:
                    listing.current_price = new_price
                if mrp:
                    listing.original_price = mrp
                if discount_pct is not None:
                    listing.discount_percent = discount_pct
                listing.in_stock = new_in_stock
                listing.stock_status = ("in_stock" if new_in_stock else "out_of_stock") if stock_known else "unknown"
                if stock_known:
                    from app.services.stock_events import note_stock
                    await note_stock(session, listing.id, new_in_stock, getattr(scrape_data, "availability_detail", None) if not new_in_stock else None)
                # Persist what the page actually reported (previously these were extracted and then dropped).
                if scrape_data.currency and scrape_data.currency != listing.currency:
                    listing.currency = scrape_data.currency
                if scrape_data.rating is not None:
                    listing.rating = scrape_data.rating
                if scrape_data.review_count is not None:
                    listing.review_count = scrape_data.review_count
                listing.data_source = item_data_source
                listing.scrape_layer_used = layer_used
                listing.price_source = getattr(scrape_data, "price_source", None)
                listing.price_corroboration = getattr(scrape_data, "price_corroboration", None)
                listing.price_witness = witness_to_json(getattr(scrape_data, "price_witness", None))
                offer_details.copy_to_listing(listing, scrape_data)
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
                    error_category="SELECTOR_" + scrape_data.selector_status.upper() if getattr(scrape_data, "selector_status", None) in ("drifted", "conflict") else None,
                    error_message=f"remembered selector {listing.winning_selector!r} is {scrape_data.selector_status}" if getattr(scrape_data, "selector_status", None) in ("drifted", "conflict") else None,
                    extracted_price=float(scrape_data.price) if scrape_data.price and scrape_data.price > 0 else None,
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
                    elif (datetime.now(timezone.utc) - _as_utc(last_ph.recorded_at)).total_seconds() >= 86400:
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
                    # The target is in the alert's currency, so the new price is converted to it. With no exchange rate for the pair the target
                    # cannot be checked (unknown is not a hit). A drop percentage does not depend on the currency, so it uses the listing's own prices.
                    norm_new_price = convert_currency(new_price, list_curr, alert_curr)

                    hit_target = bool(alert.target_price and norm_new_price is not None and norm_new_price <= alert.target_price)
                    hit_drop_pct = bool(old_price and old_price > new_price and (((old_price - new_price) / old_price * 100.0) >= min_drop_pct))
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
                            elif (getattr(alert.user, "notification_channel", None) or "email").lower() in ("telegram", "webhook") and (
                                alert.user.telegram_chat_id or alert.user.webhook_url
                            ):
                                # The user chose Telegram or a webhook in Settings: deliver there (these channels were never wired to the scheduler before).
                                from app.services.notify import dispatch_alert
                                delivered = await dispatch_alert(
                                    channel=alert.user.notification_channel,
                                    product_title=("Back in stock: " if is_restock_alert else "") + product.title,
                                    target_price=alert.target_price or new_price,
                                    current_price=new_price,
                                    store_name=store_name,
                                    url=listing.url,
                                    currency=listing.currency or "USD",
                                    user_email=alert.user.email,
                                    telegram_chat_id=alert.user.telegram_chat_id,
                                    webhook_url=alert.user.webhook_url,
                                )
                                if not delivered:
                                    logger.warning(f"[Scheduler] Alert #{alert.id}: delivery via {alert.user.notification_channel} failed")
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
                norm_targets = [t for t in norm_targets if t is not None]   # a target with no exchange rate to the listing's currency is left out
                lowest_target = min(norm_targets, default=None)
                await asyncio.to_thread(
                    trigger_price_alert,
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
                    await asyncio.to_thread(trigger_cross_store_arbitrage_alert, arb)

            await session.commit()

    except Exception as e:
        logger.error(f"[Scheduler] Error executing background check for product #{product_id}: {e}")



async def scrape_all_active_catalog():
    """
    Periodic job: Scrapes all active products every 6 hours with randomized delays.
    """
    logger.info("[Scheduler] Starting periodic 6-hour catalog scrape run...")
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


DISPATCH_JOB_ID = "due_listing_dispatcher"
DISPATCH_INTERVAL_SECONDS = 900   # look for due listings every 15 minutes (the tier-A cadence is 1 h)
DISPATCH_CONCURRENCY = 2          # products checked at once; per-domain pacing is enforced by polite_scraper.rate_limiter


async def dispatch_due_listings():
    """
    Cheap periodic tick: finds products with at least one listing that is never-scraped or older than the shortest possible
    interval, and runs `check_single_product` for them with bounded concurrency (which applies the exact per-listing cadence).
    This is what makes the 1-hour tier-A cadence real; the 6-hour global job alone could never run hourly.
    """
    try:
        from sqlalchemy import or_, select
        from app.core.database import AsyncSessionLocal
        from app.models.store_product import StoreProduct

        cutoff = datetime.now(timezone.utc) - timedelta(seconds=900)
        async with AsyncSessionLocal() as session:
            ids = (await session.execute(
                select(StoreProduct.product_id)
                .where(or_(StoreProduct.last_scraped_at.is_(None), StoreProduct.last_scraped_at < cutoff))
                .distinct()
            )).scalars().all()
        if not ids:
            return
        sem = asyncio.Semaphore(DISPATCH_CONCURRENCY)

        async def _one(pid: int):
            async with sem:
                await check_single_product(pid)

        await asyncio.gather(*(_one(pid) for pid in ids), return_exceptions=True)
    except Exception as e:  # noqa: BLE001
        logger.error(f"[Scheduler] Dispatcher error: {e}")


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
            logger.debug("scheduler.remove_product_job: ignored error", exc_info=True)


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
        _scheduler.add_job(
            dispatch_due_listings,
            trigger="interval",
            seconds=DISPATCH_INTERVAL_SECONDS,
            id=DISPATCH_JOB_ID,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        from app.services.arrivals_sweep import sweep_tick
        _scheduler.add_job(
            sweep_tick,
            trigger="interval",
            seconds=60,
            id="arrivals_sweep",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            next_run_time=datetime.now(timezone.utc) + timedelta(seconds=30),
        )
        from app.services.currency import load_saved_exchange_rates, refresh_exchange_rates
        load_saved_exchange_rates()
        _scheduler.add_job(
            refresh_exchange_rates,
            trigger="interval",
            hours=6,
            id="refresh_exchange_rates",
            replace_existing=True,
            next_run_time=datetime.now(timezone.utc),
            max_instances=1,
            coalesce=True,
        )
        logger.info(f"[Scheduler] APScheduler started (global interval: {_global_interval}s, due-listing dispatcher every {DISPATCH_INTERVAL_SECONDS}s)")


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
