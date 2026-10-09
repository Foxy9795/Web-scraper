"""
telegram_bot.py — Interactive Telegram Bot Command Handler & Instant Push Alert Dispatcher.
Inspired by automated-price-tracking on GitHub.

Supports:
  - Interactive chat commands: /start, /help, /deals, /price <query>, /track <url>
  - Rich Markdown formatting with price drop badges and direct retailer links
  - SSRF-safe webhook dispatch to Telegram Bot API
"""

import logging
from typing import Dict, Any, Optional
import httpx
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.deal_metrics import compute_listing_deal_metrics
from app.scraper.cascade import ScraperCascade
from app.services.matching import resolve_or_create_product

logger = logging.getLogger("pricehound.telegram")


async def send_telegram_message(
    bot_token: str,
    chat_id: str | int,
    text: str,
    parse_mode: str = "Markdown"
) -> bool:
    """Dispatches a message to a Telegram chat using official Telegram Bot API."""
    if not bot_token or not chat_id or not text:
        return False

    api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": False
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(api_url, json=payload)
            return resp.status_code == 200
    except Exception as e:
        logger.error(f"Failed to dispatch Telegram message to chat {chat_id}: {e}")
        return False


async def handle_telegram_command(
    message_text: str,
    chat_id: str | int,
    db: AsyncSession
) -> str:
    """
    Processes an incoming Telegram message text and returns the formatted Markdown reply.
    """
    raw = message_text.strip()
    parts = raw.split(maxsplit=1)
    command = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if command in ["/start", "/help"]:
        return (
            "🐕 *Welcome to PriceHound Autonomous Price Intelligence Bot!*\n\n"
            "Track prices, catch historical lows, and compare across 850+ stores.\n\n"
            "*Available Commands:*\n"
            "• `/deals` — View top active price drops & historical lows\n"
            "• `/price <query or ID>` — Look up price matrix across stores\n"
            "• `/track <url>` — Add & scrape any product URL instantly\n"
            "• `/help` — Show this guide"
        )

    elif command == "/deals":
        stmt = (
            select(Product)
            .options(
                selectinload(Product.listings).selectinload(StoreProduct.store),
                selectinload(Product.listings).selectinload(StoreProduct.price_histories)
            )
            .limit(20)
        )
        products = (await db.execute(stmt)).scalars().all()
        
        deals_list = []
        for p in products:
            for l in (p.listings or []):
                if l.current_price and l.current_price > 0 and l.in_stock:
                    metrics = compute_listing_deal_metrics(
                        l.current_price,
                        l.original_price,
                        l.currency,
                        l.price_histories,
                        target_currency="USD"
                    )
                    if metrics["is_lowest_in_90_days"] or metrics["discount_percent"] >= 5.0:
                        deals_list.append({
                            "title": p.title,
                            "price": metrics["target_currency_price"],
                            "store": l.store.name if l.store else "Store",
                            "discount": metrics["discount_percent"],
                            "rating": metrics["deal_rating"],
                            "url": l.url
                        })

        if not deals_list:
            return "🔍 *No active steep discounts found right now.* Check back as scheduled scrapers run!"

        deals_list.sort(key=lambda x: x["discount"], reverse=True)
        top5 = deals_list[:5]

        lines = ["🔥 *Top Price Drops & Steals Right Now:*\n"]
        for idx, d in enumerate(top5, 1):
            disc_text = f" (-{d['discount']:.0f}% OFF)" if d['discount'] > 0 else ""
            lines.append(
                f"*{idx}. {d['title'][:55]}*\n"
                f"   💰 *${d['price']:.2f}*{disc_text} on *{d['store']}*\n"
                f"   🏷️ Rating: `{d['rating']}`\n"
                f"   🔗 [View on {d['store']}]({d['url']})\n"
            )
        return "\n".join(lines)

    elif command == "/price":
        if not arg:
            return "❌ *Please provide a product title or ID.* Example: `/price Sony WH-1000XM5`"

        stmt = (
            select(Product)
            .where(or_(Product.title.ilike(f"%{arg}%"), Product.canonical_slug.ilike(f"%{arg}%")))
            .options(
                selectinload(Product.listings).selectinload(StoreProduct.store),
                selectinload(Product.listings).selectinload(StoreProduct.price_histories)
            )
            .limit(3)
        )
        res = await db.execute(stmt)
        products = res.scalars().all()

        if not products:
            return f"❌ *No tracked products found matching '{arg}'.* Try `/track <url>` to add it!"

        p = products[0]
        lines = [f"📊 *Price Comparison for {p.title[:60]}:*\n"]
        for l in (p.listings or []):
            store_name = l.store.name if l.store else "Retailer"
            status = "In Stock" if l.in_stock else "Out of Stock"
            orig = f" ~${l.original_price:.2f}~" if l.original_price and l.original_price > l.current_price else ""
            lines.append(
                f"• *{store_name}*: *${l.current_price:.2f}*{orig} ({status})\n"
                f"  🔗 [Open Store]({l.url})"
            )
        return "\n".join(lines)

    elif command == "/track":
        if not arg or not (arg.startswith("http://") or arg.startswith("https://")):
            return "❌ *Please provide a valid product URL.* Example: `/track https://www.amazon.com/dp/B0...`"

        cascade = ScraperCascade()
        scrape_res, _ = await cascade.scrape(arg)
        if not scrape_res or not scrape_res.price:
            return "⚠️ *Scraper unable to parse URL automatically.* Try using the Custom Visual Rule Extractor on the Web UI!"

        if not scrape_res.title or len(scrape_res.title.strip()) < 3:
            return "⚠️ *The page has a price but no readable product title, so I did not track it.* Try the Web UI to name it."

        prod, _ = await resolve_or_create_product(
            db=db,
            scraped_title=scrape_res.title,
            category="Electronics",
            brand=getattr(scrape_res, "brand", None),
            image_url=getattr(scrape_res, "image_url", None)
        )

        return (
            f"✅ *Successfully Tracked Product!*\n\n"
            f"📦 *{prod.title[:65]}*\n"
            f"💰 *Current Price*: ${scrape_res.price:.2f} {scrape_res.currency}\n"
            f"🏬 *Store*: {scrape_res.store_name}\n"
            f"✨ *Layer Used*: `{getattr(scrape_res, 'layer_used', 'cascade')}`\n"
        )

    return "❓ *Unknown command.* Type `/help` for available options."

