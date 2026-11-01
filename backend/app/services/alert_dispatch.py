"""Per-user alert evaluation and delivery for one listing, shared by every writer of a reading (scheduler, extension ingest, re-scrape).

Moved out of `scheduler.check_single_product` unchanged: only a price the page stated, for an item that can be bought, in the currency the listing already had, fires a price alert; a target
alert fires when the price CROSSES the target (or on the alert's first evaluation); cooldown per alert; the desktop toast / global hook follows an alert that actually fired.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger("pricehound.alert_dispatch")


ALERT_LOCK = asyncio.Lock()


async def evaluate_and_commit(session, product, listing, **kwargs) -> bool:
    """The way every writer of a reading evaluates alerts. One evaluation at a time in the whole process (the scheduler and the extension ingest both read an alert's cooldown, then wrote it:
    two writers meant two emails for one drop), the claim of the alert is COMMITTED before the next evaluation can read it, and the whole step sits in a savepoint: a failure in an alert
    (a mail server error, a bad webhook) rolls back only the alert, never the reading that was just saved. Returns True when an alert fired; never raises."""
    async with ALERT_LOCK:
        try:
            async with session.begin_nested():
                fired = await evaluate_alerts(session, product, listing, **kwargs)
            await session.commit()
            return fired
        except Exception:
            logger.warning("alert evaluation failed for product %s; the reading is kept", getattr(product, "id", "?"), exc_info=True)
            return False


async def evaluate_alerts(session, product, listing, *, old_price: Optional[float], old_in_stock: bool, new_price: Optional[float], new_in_stock: bool, stock_known: bool,
                          price_stated: bool, currency_changed: bool, mrp: Optional[float] = None, discount_pct: Optional[float] = None) -> bool:
    """Evaluates the product's active alerts against one new reading of `listing`; True when at least one fired. The caller commits."""
    from sqlalchemy import func, select
    from sqlalchemy.orm import selectinload

    from app.models.alert import PriceAlert
    from app.models.enums import DataSource
    from app.models.price_history import PriceHistory
    from app.services.currency import convert_currency
    from app.services.email import email_service
    from app.services.notifications import load_alert_settings, trigger_price_alert

    # The store's name, without a lazy load (the extension path does not load `listing.store`; touching it there raises MissingGreenlet).
    store_name = "Store"
    try:
        from sqlalchemy import inspect as _inspect
        from app.models.store import Store
        store = listing.store if "store" not in _inspect(listing).unloaded else await session.get(Store, listing.store_id)
        store_name = store.name if store else "Store"
    except Exception:
        logger.debug("store name not loaded for the alert", exc_info=True)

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
        if not crossed and alert.target_price and alert.last_triggered_at is not None:
            # The price rose above the target at some point AFTER the last alert (inside the cooldown, so nothing could fire then) and is below it again now: that is a new crossing.
            target_in_listing_currency = convert_currency(alert.target_price, alert_curr, list_curr)
            if target_in_listing_currency is not None:
                rows_above = (await session.execute(
                    select(func.count(PriceHistory.id)).where(
                        PriceHistory.store_product_id == listing.id, PriceHistory.recorded_at > alert.last_triggered_at,
                        PriceHistory.price > target_in_listing_currency, PriceHistory.data_source != DataSource.FLAGGED_ANOMALY)
                )).scalar() or 0
                crossed = rows_above > 0
        hit_target = bool(price_alert_ok and alert.target_price and norm_new_price is not None and norm_new_price <= alert.target_price and crossed)
        from app.services.alert_rules import drop_threshold, hits_drop
        hit_drop_pct = bool(price_alert_ok and hits_drop(old_price, new_price, drop_threshold(getattr(alert, "alert_type", None), getattr(alert, "threshold_value", None), min_drop_pct)))
        is_restock_alert = bool(not old_in_stock and new_in_stock and stock_known and new_price and price_stated and (alert.notify_on_restock or getattr(alert, "alert_type", None) == "RESTOCK"))

        if hit_target or hit_drop_pct or is_restock_alert:
            alert_fired = True
            alert.last_triggered_at = now_utc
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

    return alert_fired
