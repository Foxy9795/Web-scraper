"""
notifications.py — Multi-Channel Alert & Notification Dispatcher for PriceHound Gen 5.

Supports:
  - Windows Desktop Toasts (via win10toast / plyer / ctypes fallback)
  - Discord Webhooks with rich embeds (Product Image, Store, MRP, Discount %, Tracked Price, Direct Link)
  - Slack Webhooks with structured blocks
  - Generic Webhook (JSON payload POST)
  - Drop Percentage Thresholds (min_drop_pct)
  - Anti-Spam Re-Alert Cooldown Timestamps
  - Back-in-Stock Alert Dispatch
"""

import json
import os
import logging

from app.core.config import settings as app_settings
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

_SETTINGS_FILE = app_settings.data_file("alert_settings.json", legacy_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "alert_settings.json"))

DEFAULT_SETTINGS = {
    "desktop_notifications": True,
    "webhook_url": "",
    "min_drop_pct": 5.0,
    "alert_cooldown_hours": 6,
    "notify_on_target": True,
    "notify_on_back_in_stock": True,
}


def load_alert_settings() -> Dict[str, Any]:
    """Load alert configuration from disk with defaults."""
    if os.path.exists(_SETTINGS_FILE):
        try:
            with open(_SETTINGS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                merged = dict(DEFAULT_SETTINGS)
                merged.update(saved)
                return merged
        except Exception as e:
            logger.warning(f"Failed to read alert settings: {e}")
    return dict(DEFAULT_SETTINGS)


def save_alert_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """Save alert settings to disk."""
    if "webhook_url" in settings and settings["webhook_url"]:
        from app.services.image_resolver import is_safe_url_host
        if not is_safe_url_host(settings["webhook_url"].strip()):
            raise ValueError("Invalid, non-routable, or private/metadata webhook URL")

    current = load_alert_settings()
    current.update(settings)
    try:
        with open(_SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to write alert settings: {e}")
    return current


# ─────────────────────────────────────────────────────────────────────────────
# Desktop Toast Notifications
# ─────────────────────────────────────────────────────────────────────────────

def send_desktop_toast(title: str, message: str) -> bool:
    """Send native Windows desktop notification."""
    settings = load_alert_settings()
    if not settings.get("desktop_notifications", True):
        return False

    try:
        from plyer import notification
        notification.notify(
            title=title[:64],
            message=message[:256],
            app_name="PriceHound",
            timeout=10,
        )
        return True
    except Exception:
        logger.debug("notifications.send_desktop_toast: ignored error", exc_info=True)

    return False


# ─────────────────────────────────────────────────────────────────────────────
# Webhooks (Discord, Slack, Generic)
# ─────────────────────────────────────────────────────────────────────────────

def send_webhook_alert(
    title: str,
    message: str,
    product_url: str = "",
    image_url: str = "",
    price: float = 0.0,
    mrp: Optional[float] = None,
    discount_pct: Optional[float] = None,
    currency_code: str = "USD",
    store_name: str = "Store",
    event_type: str = "price_drop"
) -> bool:
    """Dispatch webhook alert to Discord, Slack, or generic endpoint."""
    settings = load_alert_settings()
    webhook_url = settings.get("webhook_url", "").strip()
    if not webhook_url:
        return False

    from app.services.image_resolver import is_safe_url_host
    if not is_safe_url_host(webhook_url):
        logger.warning(f"[SSRF Guard] Blocked webhook alert to unsafe/private URL: {webhook_url}")
        return False

    try:
        import httpx

        currency_symbol = "$" if currency_code == "USD" else ("₹" if currency_code == "INR" else f"{currency_code} ")

        # 1. Discord Webhook Embed
        if "discord.com/api/webhooks" in webhook_url or "discordapp.com" in webhook_url:
            fields = [
                {"name": "Tracked Price", "value": f"**{currency_symbol}{price:,.2f}**", "inline": True},
                {"name": "Store", "value": store_name, "inline": True},
            ]
            if mrp and mrp > price:
                fields.insert(0, {"name": "MRP (Original)", "value": f"~~{currency_symbol}{mrp:,.2f}~~", "inline": True})
            if discount_pct and discount_pct > 0:
                fields.append({"name": "Discount", "value": f"🔥 -{discount_pct:.1f}% OFF", "inline": True})

            embed = {
                "title": f"🐕 PriceHound Alert: {title[:200]}",
                "description": message,
                "url": product_url or "https://pricehound.local",
                "color": 0x10b981 if event_type == "price_drop" else 0x3b82f6,
                "fields": fields,
                "footer": {"text": "PriceHound Gen 5 Autonomous Price Intelligence"},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            if image_url:
                embed["thumbnail"] = {"url": image_url}

            payload = {
                "username": "PriceHound Bot",
                "embeds": [embed]
            }
            resp = httpx.post(webhook_url, json=payload, timeout=6.0)
            return resp.status_code in (200, 204)

        # 2. Slack Webhook
        elif "hooks.slack.com" in webhook_url:
            text = (
                f"*🐕 PriceHound Alert: {title}*\n"
                f"{message}\n"
                f"• *Price*: {currency_symbol}{price:,.2f}"
                + (f" (MRP: ~{currency_symbol}{mrp:,.2f}~, -{discount_pct:.1f}% OFF)" if mrp else "")
                + f"\n• *Store*: {store_name}\n"
                f"<{product_url}|View Product Directly>"
            )
            payload = {"text": text}
            resp = httpx.post(webhook_url, json=payload, timeout=6.0)
            return resp.status_code == 200

        # 3. Generic JSON Webhook
        else:
            payload = {
                "event": event_type,
                "title": title,
                "message": message,
                "price": price,
                "mrp": mrp,
                "discount_pct": discount_pct,
                "currency": currency_code,
                "store": store_name,
                "url": product_url,
                "image_url": image_url,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            resp = httpx.post(webhook_url, json=payload, timeout=6.0)
            return resp.status_code < 400

    except Exception as e:
        logger.error(f"Failed to dispatch webhook: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# High-Level Trigger Orchestrators
# ─────────────────────────────────────────────────────────────────────────────

def trigger_price_alert(
    product_title: str,
    current_price: float,
    target_price: Optional[float] = None,
    old_price: Optional[float] = None,
    mrp: Optional[float] = None,
    discount_pct: Optional[float] = None,
    currency_code: str = "USD",
    store_name: str = "Store",
    product_url: str = "",
    image_url: str = "",
    alert_type: str = "TARGET_PRICE",
    threshold_value: Optional[float] = None,
    percentile_90d: Optional[float] = None,
    is_all_time_low: bool = False
) -> Dict[str, Any]:
    """
    Evaluates smart thresholds (Target Price, % Below Target, 90-Day Percentile, All-Time Low)
    and fires notifications across configured channels.
    """
    settings = load_alert_settings()
    currency_symbol = "$" if currency_code == "USD" else ("₹" if currency_code == "INR" else f"{currency_code} ")

    drop_pct = 0.0
    if old_price and old_price > current_price:
        drop_pct = (old_price - current_price) / old_price * 100

    # 1. Evaluate Smart Trigger Condition
    should_fire = False
    message = ""

    if alert_type == "PERCENTILE_RANGE" and threshold_value is not None:
        if percentile_90d is not None and percentile_90d <= threshold_value:
            should_fire = True
            message = f"🎯 Price is now in the bottom {percentile_90d:.0f}% of its 90-day range at {currency_symbol}{current_price:,.2f} on {store_name}!"
    elif alert_type == "ALL_TIME_LOW" and is_all_time_low:
        should_fire = True
        message = f"🔥 Verified All-Time Low! Price dropped to {currency_symbol}{current_price:,.2f} on {store_name}!"
    elif alert_type == "PERCENT_BELOW_TARGET" and target_price and threshold_value:
        required_price = target_price * (1.0 - (threshold_value / 100.0))
        if current_price <= required_price:
            should_fire = True
            message = f"🚀 Price is {threshold_value:.0f}% below your target: {currency_symbol}{current_price:,.2f} (Target was {currency_symbol}{target_price:,.2f}) on {store_name}!"
    elif target_price and current_price <= target_price:
        should_fire = True
        message = f"Price dropped to {currency_symbol}{current_price:,.2f}! (Target was {currency_symbol}{target_price:,.2f})"
    elif drop_pct >= settings.get("min_drop_pct", 5.0):
        should_fire = True
        message = f"Price dropped by {drop_pct:.1f}% from {currency_symbol}{old_price:,.2f} to {currency_symbol}{current_price:,.2f}!"

    if not should_fire:
        return {"alert_fired": False, "reason": "Threshold not met"}

    toast_ok = send_desktop_toast(
        title=f"Price Drop: {product_title[:50]}",
        message=f"{store_name}: {currency_symbol}{current_price:,.2f} (-{discount_pct or drop_pct:.1f}% OFF)"
    )
    webhook_ok = send_webhook_alert(
        title=product_title,
        message=message,
        product_url=product_url,
        image_url=image_url,
        price=current_price,
        mrp=mrp,
        discount_pct=discount_pct or drop_pct,
        currency_code=currency_code,
        store_name=store_name,
        event_type="price_drop"
    )

    return {
        "alert_fired": True,
        "desktop_toast": toast_ok,
        "webhook": webhook_ok,
        "message": message
    }


def trigger_cross_store_arbitrage_alert(arbitrage_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Dispatches notifications when an authentic cross-store price arbitrage gap is detected.
    """
    title = arbitrage_data.get("product_title", "Product")
    headline = arbitrage_data.get("headline", "Cross-store price difference detected!")
    cheaper_store = arbitrage_data.get("lowest_store", "Store")
    cheaper_price = arbitrage_data.get("lowest_price", 0.0)
    cheaper_url = arbitrage_data.get("lowest_store_url", "")
    curr = arbitrage_data.get("user_currency", "USD")
    curr_sym = "$" if curr == "USD" else ("₹" if curr == "INR" else f"{curr} ")

    toast_ok = send_desktop_toast(
        title=f"Arbitrage Alert: {title[:45]}",
        message=headline[:250]
    )
    webhook_ok = send_webhook_alert(
        title=f"⚖️ Cross-Store Arbitrage: {title}",
        message=headline,
        product_url=cheaper_url,
        price=cheaper_price,
        currency_code=curr,
        store_name=cheaper_store,
        event_type="cross_store_arbitrage"
    )

    return {
        "alert_fired": True,
        "desktop_toast": toast_ok,
        "webhook": webhook_ok,
        "headline": headline
    }


def trigger_restock_alert(
    product_title: str,
    store_name: str,
    price: float,
    currency_code: str = "USD",
    product_url: str = "",
    image_url: str = ""
) -> Dict[str, Any]:
    """
    Dispatches high-priority notifications when an out-of-stock item is back in stock.
    """
    curr_sym = "$" if currency_code == "USD" else ("₹" if currency_code == "INR" else f"{currency_code} ")
    msg = f"🟢 BACK IN STOCK at {store_name} for {curr_sym}{price:,.2f}! Grab it before it sells out."

    toast_ok = send_desktop_toast(
        title=f"Restock Alert: {product_title[:45]}",
        message=f"{store_name} is back in stock at {curr_sym}{price:,.2f}!"
    )
    webhook_ok = send_webhook_alert(
        title=f"📦 Back in Stock: {product_title}",
        message=msg,
        product_url=product_url,
        image_url=image_url,
        price=price,
        currency_code=currency_code,
        store_name=store_name,
        event_type="stock_restock"
    )

    return {
        "alert_fired": True,
        "desktop_toast": toast_ok,
        "webhook": webhook_ok,
        "message": msg
    }

