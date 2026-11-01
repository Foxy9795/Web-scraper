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
from app.services import unconfirmed_verifier
from app.scraper import offer_details
from app.scraper.provenance import witness_to_json
from typing import Optional, Dict, Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger


def _as_utc(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes for DateTime(timezone=True) columns; they were stored as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


from app.services import variant_pin
from app.services.price_readings import record_price_reading

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None
MIN_INTERVAL_SECONDS = 7200          # automatic checks never run more often than every 2 hours (a store should not see us hourly)
DEFAULT_INTERVAL_SECONDS = 21600     # 6-Hour default (6 * 3600)
GLOBAL_CATALOG_JOB_ID = "global_catalog_scrape_job"
ALLOWED_INTERVAL_HOURS = (2, 6, 12, 24)

_global_interval = DEFAULT_INTERVAL_SECONDS
_auto_enabled = True                 # False = "manual only": no automatic scraping, the Refresh buttons still work


def _settings_file() -> str:
    from app.core.config import settings as app_settings
    return app_settings.data_file("scheduler_settings.json")


def load_scheduler_settings() -> Dict[str, Any]:
    """{"mode": "auto"|"manual", "interval_hours": 2|6|12|24} from disk (defaults: auto, 6)."""
    import json
    import os
    out: Dict[str, Any] = {"mode": "auto", "interval_hours": DEFAULT_INTERVAL_SECONDS // 3600}
    try:
        path = _settings_file()
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("mode") in ("auto", "manual"):
                out["mode"] = saved["mode"]
            hours = saved.get("interval_hours")
            if isinstance(hours, (int, float)) and hours >= MIN_INTERVAL_SECONDS / 3600:
                out["interval_hours"] = hours
    except Exception:  # noqa: BLE001
        logger.debug("scheduler: settings file unreadable, using defaults", exc_info=True)
    return out


def save_scheduler_settings(mode: str, interval_hours: float) -> None:
    import json
    try:
        with open(_settings_file(), "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "interval_hours": interval_hours}, f)
    except Exception:  # noqa: BLE001
        logger.warning("scheduler: could not save settings", exc_info=True)


def set_auto_scrape(mode: str, interval_hours: Optional[float] = None, persist: bool = True) -> Dict[str, Any]:
    """'manual' stops automatic scraping; 'auto' needs an interval of at least 2 hours. Raises ValueError below the floor."""
    global _auto_enabled
    if mode not in ("auto", "manual"):
        raise ValueError("mode must be 'auto' or 'manual'")
    hours = interval_hours if interval_hours is not None else _global_interval / 3600
    if mode == "auto" and hours * 3600 < MIN_INTERVAL_SECONDS:
        raise ValueError(f"Automatic checks cannot run more often than every {MIN_INTERVAL_SECONDS // 3600} hours")
    _auto_enabled = mode == "auto"
    if mode == "auto":
        set_global_interval(int(hours * 3600))
    if persist:
        save_scheduler_settings(mode, hours if mode == "auto" else _global_interval / 3600)
    return get_scheduler_status()


def effective_interval_floor() -> int:
    """Shortest gap between two automatic checks of one listing: the 2-hour floor, or the chosen interval when that is longer."""
    return max(MIN_INTERVAL_SECONDS, _global_interval)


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


_PRODUCT_LOCKS: dict = {}


async def check_single_product(product_id: int):
    """One check of one product at a time: the 6-hour catalog job, the 15-minute dispatcher and the trigger endpoints used to overlap, and two overlapping checks each read the cooldown
    before either wrote it (two emails for one drop) and overwrote each other's readings. A second call while one runs is skipped (the running check already reads the page)."""
    lock = _PRODUCT_LOCKS.setdefault(product_id, asyncio.Lock())
    if lock.locked():
        logger.info("[Scheduler] Product #%s is already being checked; this call is skipped", product_id)
        return
    async with lock:
        await _check_single_product_unlocked(product_id)


async def _check_single_product_unlocked(product_id: int):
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
                    required_interval = max(await _required_interval_for(session, listing, product.id, now_utc), effective_interval_floor())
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
                    from app.scraper.cascade import ScraperCascade
                    scrape_res = await scraper_cascade.scrape(listing.url)
                finally:
                    FORCE_FRESH.reset(fresh_token)
                    SELECTOR_HINT.reset(hint_token)
                duration_ms = int((datetime.now(timezone.utc) - start_time).total_seconds() * 1000)
                try:        # the browser may have written this listing while the server was reading it: look again, and let the newer browser reading stand
                    await session.refresh(listing)
                except Exception:
                    logger.debug("listing refresh after the scrape failed", exc_info=True)
                if _owned_by_browser(listing, datetime.now(timezone.utc)) and (listing.last_scraped_at and _as_utc(listing.last_scraped_at) > start_time):
                    logger.info("[Scheduler] Listing %s was read by the browser while the server was reading it; the browser reading is kept", listing.id)
                    continue

                archive_page_html = ""
                try:      # additive archive hook: the page this reading came from (task-local), kept only if the reading is accepted below
                    from app.services import archive_hooks
                    if archive_hooks.enabled():
                        archive_page_html = archive_hooks.current_scrape_page(scrape_res[0] if isinstance(scrape_res, tuple) else None)
                except Exception:
                    logger.debug("archive page capture failed", exc_info=True)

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
                # An Amazon page that was read from its own DOM at the tracked ASIN is proven by the address, not by words: the Dutch / Portuguese
                # page title shares few words with the English tracked title (amazon.nl, amazon.com.br readings were thrown away for that reason).
                import re as _re
                _asin = _re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", listing.url or "", _re.I)
                id_proven = bool(_asin and "amazon." in (listing.url or "").lower()
                                 and getattr(scrape_data, "price_source", None) in ("PAGE_DOM", "PAGE_STRUCTURED")
                                 and (scrape_data.price or 0) > 0)
                if scrape_data and scrape_data.title and product.title and not id_proven:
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

                # A refresh never downgrades a reading taken from the store's own page: a search-card or third-party-reader price for the same listing is not a new
                # reading of it, so the stored (verified) price is kept and the attempt is recorded as failed.
                if scrape_data and listing.price_source in ("PAGE_DOM", "PAGE_STRUCTURED", "OFFICIAL_API") and getattr(scrape_data, "price_source", None) in ("SEARCH_CARD", "THIRD_PARTY_READER"):
                    logger.info(f"[Scheduler] Listing {listing.id}: the refresh only reached an unverified source ({scrape_data.price_source}); the stored page-read price is kept.")
                    scrape_data = None
                    layer_used = "UNVERIFIED_SOURCE_ONLY"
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
                price_stated = bool(scrape_data.price and scrape_data.price > 0)
                # A reading in ANOTHER currency (INR 72,754 re-read as USD 765.99) is a new baseline, not a price move: no sanity hold against the old numbers, no drop alert (same rule as
                # persist_scraped).
                currency_changed = bool(scrape_data.currency and listing.currency and scrape_data.currency.upper() != listing.currency.upper())
                mrp = float(scrape_data.original_price) if scrape_data.original_price else None
                discount_pct = round(((mrp - new_price) / mrp * 100), 1) if mrp and new_price and mrp > new_price else None

                # The listing stays on the variant (colour / capacity / size) it was tracked with: a page that now shows another one is held (no price,
                # no history row, no alert), one that no longer states it is kept but labelled "variant unconfirmed". A listing tracked before pins
                # existed is pinned from its own URL only (never guessed from titles). Same rule as rescrape.py / product_ingestion.py.
                variant_state, variant_why = "confirmed", ""
                if scrape_data.price and scrape_data.price > 0:
                    pin = variant_pin.read_pin(listing.variants_json)
                    if pin is None:
                        legacy = variant_pin.identity(None, listing.url)
                        if legacy["params"] or legacy["asin"]:
                            listing.variants_json = variant_pin.with_pin(listing.variants_json, None, listing.url)
                            pin = variant_pin.read_pin(listing.variants_json)
                    variant_state, variant_why = variant_pin.verdict(pin, scrape_data.title, getattr(scrape_data, "resolved_url", None) or listing.url)
                    if variant_state == "mismatch":
                        logger.warning(f"[Scheduler Variant] Listing {listing.id}: {variant_why}; reading held, tracked variant's price kept.")
                        listing.variants_json = variant_pin.set_status(listing.variants_json, "mismatch", variant_why)
                        listing.scrape_error = f"Variant changed: {variant_why}. The price of the tracked variant is kept."
                        session.add(ScrapeAttempt(
                            store_id=listing.store_id, store_product_id=listing.id, url=listing.url, success=False, layer_used=layer_used,
                            error_message=listing.scrape_error, error_category="VARIANT_MISMATCH", duration_ms=duration_ms,
                            attempted_at=datetime.now(timezone.utc),
                        ))
                        await session.commit()
                        continue

                # Price sanity gate: an implausible jump is held back until a second, consistent reading
                # confirms it, so a parsing slip never overwrites the price, triggers alerts, or becomes the
                # permanent "all-time low".
                # A reading that the page's own meta/microdata contradict is treated like an anomaly *when it changes the price*.
                corroboration_conflict = (
                    getattr(scrape_data, "price_corroboration", None) == "conflict"
                    and old_price and new_price and abs(new_price - old_price) / old_price > 0.01
                )
                recent_prices = await recent_trusted_prices(session, listing.id)
                if not currency_changed and price_stated and (is_price_anomalous(old_price, new_price, recent_prices) or corroboration_conflict):
                    stmt_prev = (
                        select(PriceHistory)
                        .where(PriceHistory.store_product_id == listing.id)
                        .order_by(PriceHistory.recorded_at.desc(), PriceHistory.id.desc())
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
                            currency=scrape_data.currency or listing.currency or "USD",
                            data_source=DataSource.FLAGGED_ANOMALY,
                            scrape_layer=layer_used,
                            recorded_at=datetime.now(timezone.utc)
                        ))
                        listing.scrape_error = "Price change held for confirmation (implausible jump)"
                        listing.scrape_layer_used = layer_used
                        await session.commit()
                        continue

                # Check restock transition
                if not old_in_stock and new_in_stock and new_price and price_stated and stock_known:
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
                # A read that shows a price but states nothing about stock supersedes the old status without confirming it: "unknown" (the last known in_stock flag is kept). A read with NO price
                # never reaches this line (it is a failed read), so a known out-of-stock is not erased by a silent page.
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
                # where the page was rendered for, and whether it said it cannot be delivered there (a priced reading with no such notice clears an older one)
                listing.ships_to_location = getattr(scrape_data, "ships_to_location", None)
                listing.location_used = getattr(scrape_data, "location_used", None) or listing.location_used
                # a confirmed reading clears an earlier mismatch label; an unconfirmed one carries its reason (no-op when the listing has no pin)
                listing.variants_json = variant_pin.set_status(listing.variants_json, variant_state, variant_why if variant_state == "unconfirmed" else "")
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
                    await record_price_reading(
                        session, listing.id, new_price, listing.currency or "USD",
                        data_source=item_data_source, scrape_layer=layer_used,
                        stock_changed=(old_in_stock != new_in_stock),
                    )
                    try:      # additive archive hooks: raw page + the images this store showed (queued, never raise)
                        from app.services import archive_hooks
                        _dom = listing.store.domain if listing.store else None
                        archive_hooks.note_page(product.id, listing.url, archive_page_html, layer=layer_used, kind="scrape", domain=_dom,
                                                observed_at=listing.last_scraped_at.isoformat() if listing.last_scraped_at else None)
                        archive_hooks.note_images(product.id, getattr(scrape_data, "image_candidates", None) or ([scrape_data.image_url] if getattr(scrape_data, "image_url", None) else []),
                                                  store=_dom, source="scheduler")
                    except Exception:
                        logger.debug("archive hooks failed", exc_info=True)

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

                alert_fired = False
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

                    # A price alert needs a price the page actually stated for an item that can be bought, in the currency the listing already had. A sold-out page (no price) carries the
                    # old price forward and must not fire "new price 90"; a currency change is a new baseline, not a drop. A target alert fires when the price CROSSES the target (it was
                    # above it) or on the alert's first evaluation, not on every refresh while it stays below.
                    price_alert_ok = bool(price_stated and new_in_stock and not currency_changed)
                    norm_old_price = convert_currency(old_price, list_curr, alert_curr) if old_price else None
                    crossed = bool(alert.last_triggered_at is None or norm_old_price is None or (alert.target_price and norm_old_price > alert.target_price))
                    hit_target = bool(price_alert_ok and alert.target_price and norm_new_price is not None and norm_new_price <= alert.target_price and crossed)
                    from app.services.alert_rules import drop_threshold, hits_drop
                    hit_drop_pct = bool(price_alert_ok and hits_drop(old_price, new_price, drop_threshold(getattr(alert, "alert_type", None), getattr(alert, "threshold_value", None), min_drop_pct)))
                    is_restock_alert = bool(not old_in_stock and new_in_stock and stock_known and new_price and price_stated and (alert.notify_on_restock or getattr(alert, "alert_type", None) == "RESTOCK"))

                    if hit_target or hit_drop_pct or is_restock_alert:
                        alert_fired = True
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
                                        target_price=alert.target_price or new_price,   # a percent-drop alert has no target price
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
                if user_alerts and alert_fired:   # the desktop toast / global hook follows an alert that actually fired (cooldown and crossing rules above): one toast per alert, not one per refresh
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



async def scheduled_catalog_scrape():
    """The recurring job: does nothing in manual mode (trigger-all calls scrape_all_active_catalog directly)."""
    if not _auto_enabled:
        return
    await scrape_all_active_catalog()


async def dispatch_due_digests():
    """Sends each daily/weekly digest once its oldest queued alert is a day/week old (the queue was filled but never emptied before)."""
    try:
        from sqlalchemy import func, select
        from app.core.database import AsyncSessionLocal
        from app.models.digest import PendingDigestNotification
        from app.models.user import User
        from app.services.digest import dispatch_user_digest

        limits = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as session:
            rows = (await session.execute(
                select(PendingDigestNotification.user_id, func.min(PendingDigestNotification.created_at)).group_by(PendingDigestNotification.user_id)
            )).all()
            for user_id, oldest in rows:
                user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
                if not user or not oldest:
                    continue
                # a user switched back to "instant" has nothing left to wait for
                limit = limits.get(getattr(user, "digest_frequency", "instant") or "instant", timedelta(0))
                if now - _as_utc(oldest) >= limit:
                    await dispatch_user_digest(session, user)
    except Exception as e:  # noqa: BLE001
        logger.error(f"[Scheduler] Digest dispatcher error: {e}")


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
DISPATCH_INTERVAL_SECONDS = 900   # look for due listings every 15 minutes (a listing is never due sooner than the 2 h floor)
DISPATCH_CONCURRENCY = 2          # products checked at once; per-domain pacing is enforced by polite_scraper.rate_limiter


async def dispatch_due_listings():
    """
    Cheap periodic tick: finds products with at least one listing that is never-scraped or older than the shortest possible
    interval, and runs `check_single_product` for them with bounded concurrency (which applies the exact per-listing cadence).
    This is what makes the 1-hour tier-A cadence real; the 6-hour global job alone could never run hourly.
    """
    if not _auto_enabled:
        return
    try:
        from sqlalchemy import or_, select
        from app.core.database import AsyncSessionLocal
        from app.models.store_product import StoreProduct

        cutoff = datetime.now(timezone.utc) - timedelta(seconds=effective_interval_floor())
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
                scheduled_catalog_scrape,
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
    global _scheduler, _global_interval, _auto_enabled
    if global_interval == DEFAULT_INTERVAL_SECONDS:        # an explicit argument wins over the saved choice
        saved = load_scheduler_settings()
        global_interval = int(saved["interval_hours"] * 3600)
        _auto_enabled = saved["mode"] == "auto"
    _global_interval = max(MIN_INTERVAL_SECONDS, global_interval)

    if _scheduler is None:
        _scheduler = AsyncIOScheduler()

    if not _scheduler.running:
        _scheduler.start()
        # Add the 6-hour recurring catalog scrape job
        _scheduler.add_job(
            scheduled_catalog_scrape,
            trigger="interval",
            seconds=_global_interval,
            id=GLOBAL_CATALOG_JOB_ID,
            replace_existing=True
        )
        _scheduler.add_job(
            dispatch_due_digests,
            trigger="interval",
            hours=1,
            id="digest_dispatcher",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            next_run_time=datetime.now(timezone.utc) + timedelta(minutes=5),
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
        _scheduler.add_job(unconfirmed_verifier.tick, trigger="interval", seconds=unconfirmed_verifier.INTERVAL_SECONDS, id=unconfirmed_verifier.JOB_ID, replace_existing=True, max_instances=1, coalesce=True)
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
        from app.core.config import settings as _settings
        if _settings.ENABLE_ARCHIVE_BACKUP:
            from app.services.archive_backup import scheduled_backup
            _scheduler.add_job(
                scheduled_backup,
                trigger="interval",
                hours=max(1, int(_settings.ARCHIVE_BACKUP_INTERVAL_HOURS)),
                id="archive_backup",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
                next_run_time=datetime.now(timezone.utc) + timedelta(minutes=15),
            )
        from app.services.db_backup import scheduled_db_backup
        _scheduler.add_job(scheduled_db_backup, trigger="interval", hours=24, id="db_backup", replace_existing=True, max_instances=1, coalesce=True,
                           next_run_time=datetime.now(timezone.utc) + timedelta(minutes=20))      # a consistent copy of the database every day (7 kept)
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
        "default_schedule": "Manual only" if not _auto_enabled else ("Every 6 Hours" if _global_interval == 21600 else f"Every {_global_interval/3600:.1f} Hours"),
        "mode": "auto" if _auto_enabled else "manual",
        "min_interval_hours": MIN_INTERVAL_SECONDS // 3600,
        "allowed_interval_hours": list(ALLOWED_INTERVAL_HOURS),
    }
