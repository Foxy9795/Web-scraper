import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
import httpx
from app.core.config import settings

logger = logging.getLogger("pricehound.notify")


async def send_email_alert(
    to_email: str,
    product_title: str,
    target_price: float,
    current_price: float,
    store_name: str,
    url: str,
    currency: str = "USD"
) -> bool:
    """Dispatches email alert via SMTP."""
    if not settings.SMTP_HOST or not settings.SMTP_USER:
        logger.info(f"[Mock SMTP Email] To: {to_email} | Product: '{product_title}' hit {currency} {current_price:,.2f} on {store_name}")
        return True

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"🔔 Price Drop: {product_title} hit {currency} {current_price:,.2f}!"
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = to_email

        html = f"""
        <div style="font-family: sans-serif; max-width: 600px; margin: 0 auto; background: #090d16; color: #f8fafc; padding: 24px; border-radius: 12px; border: 1px solid #1f293d;">
            <h2 style="color: #10b981; margin-top: 0;">🐕 PriceHound Price Drop Alert</h2>
            <p style="color: #94a3b8;">A product you are tracking reached your target price threshold:</p>
            <div style="background: #111827; padding: 16px; border-radius: 8px; border: 1px solid #1f293d; margin: 16px 0;">
                <h3 style="margin: 0 0 8px 0; color: #ffffff;">{product_title}</h3>
                <p style="font-size: 28px; font-weight: 900; color: #10b981; margin: 4px 0;">
                    {currency} {current_price:,.2f}
                </p>
                <p style="color: #64748b; font-size: 12px; margin: 0;">Target: {currency} {target_price:,.2f} | Store: {store_name}</p>
            </div>
            <a href="{url}" style="display: inline-block; background: #10b981; color: #090d16; font-weight: bold; padding: 12px 24px; text-decoration: none; border-radius: 8px;">
                Buy on {store_name} &rarr;
            </a>
        </div>
        """
        msg.attach(MIMEText(html, "html"))

        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
        server.starttls()
        if settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.EMAIL_FROM, [to_email], msg.as_string())
        server.quit()
        logger.info(f"Email alert successfully sent to {to_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email alert to {to_email}: {e}")
        return False


async def send_telegram_alert(
    chat_id: str,
    product_title: str,
    target_price: float,
    current_price: float,
    store_name: str,
    url: str,
    currency: str = "USD"
) -> bool:
    """Dispatches Telegram alert via Telegram Bot API."""
    bot_token = settings.TELEGRAM_BOT_TOKEN
    if not bot_token or not chat_id:
        logger.warning(f"Telegram alert NOT sent (no TELEGRAM_BOT_TOKEN or chat id) for '{product_title}' at {currency} {current_price} on {store_name}")
        return False

    text = (
        f"🐕 *PriceHound Price Drop Alert*\n\n"
        f"*{product_title}*\n"
        f"💰 *Current Price:* `{currency} {current_price:,.2f}` (Target: `{currency} {target_price:,.2f}`)\n"
        f"🏬 *Store:* {store_name}\n\n"
        f"[View Product on {store_name}]({url})"
    )

    api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(api_url, json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "Markdown",
                "disable_web_page_preview": False
            })
            if resp.status_code == 200:
                logger.info(f"Telegram alert sent to chat {chat_id}")
                return True
            else:
                logger.warning(f"Telegram API responded with {resp.status_code}: {resp.text}")
    except Exception as e:
        logger.error(f"Telegram alert delivery failed: {e}")
    return False


async def send_webhook_alert(
    webhook_url: str,
    product_title: str,
    target_price: float,
    current_price: float,
    store_name: str,
    url: str,
    currency: str = "USD"
) -> bool:
    """Dispatches JSON payload to custom user webhook (Discord, Slack, IFTTT) with SSRF defense-in-depth."""
    if not webhook_url:
        return False

    from app.services.image_resolver import is_safe_url_host
    if not is_safe_url_host(webhook_url):
        logger.warning(f"[SSRF Guard] Blocked webhook dispatch to unsafe/private URL: {webhook_url}")
        return False

    payload = {
        "event": "price_alert_triggered",
        "product_title": product_title,
        "current_price": current_price,
        "target_price": target_price,
        "currency": currency,
        "store_name": store_name,
        "url": url
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(webhook_url, json=payload)
            if resp.status_code in [200, 201, 204]:
                logger.info(f"Webhook alert delivered to {webhook_url}")
                return True
            else:
                logger.warning(f"Webhook responded with {resp.status_code}")
    except Exception as e:
        logger.error(f"Webhook alert failed: {e}")
    return False


async def send_digest_webhook(webhook_url: str, subject: str, text: str, items: list) -> bool:
    """Posts one digest (many alerts in one message) to the user's own webhook. True only when the receiving end answered with a success status."""
    if not webhook_url:
        return False
    from app.services.image_resolver import is_safe_url_host
    if not is_safe_url_host(webhook_url):
        logger.warning("[SSRF Guard] Blocked digest dispatch to an unsafe/private webhook address")
        return False
    payload = {"event": "price_alert_digest", "subject": subject, "text": text, "content": text, "items": items}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(webhook_url, json=payload)
            if 200 <= resp.status_code < 300:
                return True
            logger.warning(f"Digest webhook responded with {resp.status_code}")
    except Exception as e:
        logger.error(f"Digest webhook failed: {e}")
    return False


async def _dispatch_once(
    channel: str,
    product_title: str,
    target_price: float,
    current_price: float,
    store_name: str,
    url: str,
    currency: str = "USD",
    user_email: Optional[str] = None,
    telegram_chat_id: Optional[str] = None,
    webhook_url: Optional[str] = None
) -> bool:
    """Master router dispatching alert to user's selected channel."""
    chan = channel.lower() if channel else "email"

    if chan == "telegram" and telegram_chat_id:
        return await send_telegram_alert(
            chat_id=telegram_chat_id,
            product_title=product_title,
            target_price=target_price,
            current_price=current_price,
            store_name=store_name,
            url=url,
            currency=currency
        )
    elif chan == "webhook" and webhook_url:
        return await send_webhook_alert(
            webhook_url=webhook_url,
            product_title=product_title,
            target_price=target_price,
            current_price=current_price,
            store_name=store_name,
            url=url,
            currency=currency
        )
    else:
        # Default Email
        email = user_email or settings.EMAIL_FROM
        return await send_email_alert(
            to_email=email,
            product_title=product_title,
            target_price=target_price,
            current_price=current_price,
            store_name=store_name,
            url=url,
            currency=currency
        )


ALERT_RETRY_WAITS = (2.0, 10.0)      # seconds before the 2nd and 3rd attempt


def log_alert_delivery(channel: str, product_title: str, store_name: str, attempt: int, ok: bool, error: str = "") -> None:
    """One dated line per delivery attempt (data/alert_log/<YYYY-MM>.jsonl): channel, product, store, attempt, outcome. No address, chat id or webhook is ever written."""
    try:
        import json
        import os
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        folder = os.path.dirname(settings.data_path("alert_log", "x"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, f"{now:%Y-%m}.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": now.isoformat(), "channel": (channel or "email").lower(), "product": (product_title or "")[:120], "store": (store_name or "")[:60],
                                 "attempt": attempt, "ok": ok, "error": error[:200]}) + "\n")
    except Exception:
        logger.debug("could not log an alert delivery", exc_info=True)


async def dispatch_alert(
    channel: str,
    product_title: str,
    target_price: float,
    current_price: float,
    store_name: str,
    url: str,
    currency: str = "USD",
    user_email: Optional[str] = None,
    telegram_chat_id: Optional[str] = None,
    webhook_url: Optional[str] = None
) -> bool:
    """Master router: sends the alert on the user's channel, retries a failed delivery (3 attempts), and logs every attempt."""
    import asyncio
    waits = (0.0,) + tuple(ALERT_RETRY_WAITS)
    for attempt, wait in enumerate(waits, start=1):
        if wait:
            await asyncio.sleep(wait)
        error = ""
        try:
            ok = await _dispatch_once(channel, product_title, target_price, current_price, store_name, url, currency, user_email, telegram_chat_id, webhook_url)
        except Exception as exc:      # a channel that raises is a failed attempt, never a crash of the scheduler
            ok, error = False, f"{type(exc).__name__}: {exc}"
        log_alert_delivery(channel, product_title, store_name, attempt, bool(ok), error)
        if ok:
            return True
    return False
