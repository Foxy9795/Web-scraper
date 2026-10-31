"""
digest.py — Consolidated Alert Digest Service for PriceHound.

Batches price drop, restock, and deal notifications for users who prefer
daily or weekly summaries instead of instant high-frequency alerts.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.digest import PendingDigestNotification
from app.models.user import User
from app.services.currency import format_currency_amount
from app.services.notifications import send_webhook_alert

logger = logging.getLogger("pricehound.service.digest")


async def queue_digest_notification(
    session: AsyncSession,
    user_id: int,
    product_id: int,
    product_title: str,
    new_price: float,
    old_price: Optional[float] = None,
    target_price: Optional[float] = None,
    currency: str = "USD",
    store_name: str = "Store",
    url: str = "",
    event_type: str = "price_drop"
) -> PendingDigestNotification:
    """Queues an alert notification into the user's pending digest queue."""
    item = PendingDigestNotification(
        user_id=user_id,
        product_id=product_id,
        product_title=product_title,
        old_price=old_price,
        new_price=new_price,
        target_price=target_price,
        currency=currency,
        store_name=store_name,
        url=url,
        event_type=event_type,
        created_at=datetime.now(timezone.utc)
    )
    session.add(item)
    return item


async def get_pending_user_digest_items(
    session: AsyncSession,
    user_id: int
) -> List[PendingDigestNotification]:
    """Retrieves all pending notifications queued for a specific user."""
    stmt = (
        select(PendingDigestNotification)
        .where(PendingDigestNotification.user_id == user_id)
        .order_by(PendingDigestNotification.created_at.desc())
    )
    res = await session.execute(stmt)
    return list(res.scalars().all())


def build_digest_summary(items: List[PendingDigestNotification], user_name: str = "Shopper") -> Dict[str, Any]:
    """Compiles queued alert items into a structured digest summary."""
    if not items:
        return {
            "total_items": 0,
            "drops_count": 0,
            "restocks_count": 0,
            "subject": "🐕 Your PriceHound Deal Digest: No new changes",
            "html": "<p>No recent deal activity.</p>",
            "markdown": "No recent deal activity."
        }

    drops = [i for i in items if i.event_type == "price_drop"]
    restocks = [i for i in items if i.event_type == "restock"]

    subject = f"🐕 Your PriceHound Digest: {len(items)} price & inventory updates"

    rows_html = []
    rows_md = []

    for item in items:
        curr = item.currency or "USD"
        new_p_str = format_currency_amount(item.new_price, curr)
        old_p_str = format_currency_amount(item.old_price, curr) if item.old_price else None

        if item.event_type == "restock":
            badge = "<span style='color: #3b82f6; font-weight: bold;'>[RESTOCKED]</span>"
            badge_md = "🟢 **RESTOCKED**"
            detail = f"Back in stock at <strong>{item.store_name}</strong> for <strong>{new_p_str}</strong>"
            detail_md = f"Back in stock at **{item.store_name}** for **{new_p_str}**"
        else:
            badge = "<span style='color: #10b981; font-weight: bold;'>[PRICE DROP]</span>"
            badge_md = "🔥 **PRICE DROP**"
            detail = f"Dropped to <strong>{new_p_str}</strong>" + (f" (was {old_p_str})" if old_p_str else "") + f" on {item.store_name}"
            detail_md = f"Dropped to **{new_p_str}**" + (f" (was {old_p_str})" if old_p_str else "") + f" on {item.store_name}"

        rows_html.append(f"""
        <div style="border-bottom: 1px solid #374151; padding: 12px 0;">
          <div>{badge} <a href="{item.url or '#'}" style="color: #60a5fa; text-decoration: none; font-weight: bold;">{item.product_title}</a></div>
          <div style="color: #9ca3af; font-size: 14px; margin-top: 4px;">{detail}</div>
        </div>
        """)
        rows_md.append(f"- {badge_md} [{item.product_title}]({item.url or '#'}): {detail_md}")

    full_html = f"""
    <!DOCTYPE html>
    <html>
      <body style="font-family: Arial, sans-serif; background-color: #090d16; color: #f3f4f6; padding: 20px; margin: 0;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #111827; border-radius: 16px; padding: 24px; border: 1px solid rgba(255,255,255,0.1);">
          <h2 style="color: #10b981; margin-top: 0;">🐕 PriceHound Deal Digest</h2>
          <p>Hi {user_name},</p>
          <p>Here is your batched summary of recent price drops and stock changes across your tracked products:</p>
          <div style="background-color: #1f2937; border-radius: 12px; padding: 16px; margin: 20px 0;">
            {''.join(rows_html)}
          </div>
          <p style="font-size: 12px; color: #6b7280; text-align: center;">PriceHound Gen 5 Autonomous Intelligence</p>
        </div>
      </body>
    </html>
    """

    return {
        "total_items": len(items),
        "drops_count": len(drops),
        "restocks_count": len(restocks),
        "subject": subject,
        "html": full_html,
        "markdown": "\n".join(rows_md)
    }


async def dispatch_user_digest(session: AsyncSession, user: User) -> bool:
    """Dispatches the pending digest to the user and clears the queue on success."""
    items = await get_pending_user_digest_items(session, user.id)
    if not items:
        return False

    summary = build_digest_summary(items, user.full_name or "Shopper")

    # Send to the user's own webhook; the queue is only cleared after the receiving end confirmed it.
    if not user.webhook_url:
        logger.info(f"[Digest] User #{user.id} has no webhook address set: digest kept in the queue")
        return False
    from app.services.notify import send_digest_webhook
    sent = await send_digest_webhook(
        user.webhook_url, summary["subject"], summary["markdown"],
        [{"product_title": i.product_title, "old_price": i.old_price, "new_price": i.new_price, "currency": i.currency, "store_name": i.store_name, "url": i.url, "event_type": i.event_type} for i in items],
    )
    if not sent:
        logger.warning(f"[Digest] Delivery to user #{user.id} failed: digest kept in the queue")
        return False

    # Purge dispatched queue
    del_stmt = delete(PendingDigestNotification).where(PendingDigestNotification.user_id == user.id)
    await session.execute(del_stmt)
    await session.commit()
    logger.info(f"[Digest] Successfully dispatched digest with {len(items)} items to user #{user.id}")
    return True
