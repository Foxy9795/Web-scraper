from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.currency import convert_currency

router = APIRouter(prefix="/deals", tags=["Deals"])


@router.get("/")
@router.get("/feed")
@limiter.limit("60/minute")
async def get_best_deals_right_now(
    request: Request,
    category: Optional[str] = Query(None, description="Filter deals by category"),
    currency: str = Query("USD", description="Target currency"),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns authentic, real-world deals calculated exclusively from stored PriceHistory
    and real StoreProduct rows. Zero hardcoded lists.
    """
    return await compute_best_deals(db, category, currency, limit)


def deal_price_and_currency(d: Dict[str, Any]) -> tuple:
    """(price, currency) to print for a deal: the converted price in the display currency, or - when the listing's currency has no exchange rate - its native price in its own currency."""
    if d.get("converted_price") is not None:
        return d["converted_price"], d.get("display_currency", "USD")
    return d.get("native_price"), d.get("native_currency") or "USD"


async def compute_best_deals(db: AsyncSession, category: Optional[str], currency: str, limit: int) -> Dict[str, Any]:
    """The deals calculation shared by the JSON/RSS feeds and the CSV export."""
    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.store),
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    )

    if category and category != "All":
        stmt = stmt.where(Product.category.ilike(category.strip()))

    res = await db.execute(stmt)
    products = res.scalars().all()

    deals = []
    for p in products:
        valid_listings = [l for l in p.listings if l.current_price and l.current_price > 0 and l.in_stock]
        for l in valid_listings:
            metrics = compute_listing_deal_metrics(
                l.current_price,
                l.original_price,
                l.currency,
                l.price_histories,
                target_currency=currency
            )

            # Only include if there is a genuine deal (discount >= 5% or lowest in 90 days)
            if metrics["is_lowest_in_90_days"] or metrics["discount_percent"] >= 5.0 or metrics["is_all_time_low"]:
                deals.append({
                    "product_id": p.id,
                    "product_title": p.title,
                    "image_url": p.image_url,
                    "category": p.category,
                    "store_name": l.store.name if l.store else "Store",
                    "store_domain": l.store.domain if l.store else "",
                    "url": l.url,
                    "native_price": l.current_price,
                    "native_original_price": l.original_price,
                    "native_currency": l.currency,
                    "converted_price": metrics["target_currency_price"],
                    "original_price": l.original_price,
                    "converted_original_price": convert_currency(l.original_price, l.currency, currency) if l.original_price else None,
                    "display_currency": currency,
                    "discount_percent": metrics["discount_percent"],
                    "is_lowest_in_90_days": metrics["is_lowest_in_90_days"],
                    "is_all_time_low": metrics["is_all_time_low"],
                    "deal_rating": metrics["deal_rating"],
                    "data_source": l.data_source.value,
                    # when this price was actually read, so the UI can show a true age instead of inventing one
                    "last_scraped_at": l.last_scraped_at.isoformat() if getattr(l, "last_scraped_at", None) else None,
                })

    # Sort deals by discount percentage and deal rating
    deals.sort(
        key=lambda d: (
            bool(d.get("is_all_time_low")),
            bool(d.get("is_lowest_in_90_days")),
            float(d.get("discount_percent") or 0.0)
        ),
        reverse=True
    )

    return {
        "deals": deals[:limit],
        "total_deals_found": len(deals),
        "currency": currency
    }


from datetime import datetime, timezone
from email.utils import format_datetime
from fastapi import Response


@router.get("/feed.xml")
@limiter.limit("60/minute")
async def get_deals_rss_feed(
    request: Request,
    category: Optional[str] = Query(None, description="Filter deals by category"),
    currency: str = Query("USD", description="Target currency"),
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns authentic, real-time RSS 2.0 XML feed of price drops and steals.
    Compatible with Feedly, Slack RSS, Discord webhooks, and automation bots.
    """
    data = await get_best_deals_right_now(request, category, currency, limit, db)
    deals = data.get("deals", [])

    now_rfc822 = format_datetime(datetime.now(timezone.utc))

    items_xml = []
    for d in deals:
        rating_badge = d.get("deal_rating", "DEAL")
        disc = d.get("discount_percent", 0.0)
        p_title = d.get("product_title", "Product")
        p_price, p_curr = deal_price_and_currency(d)
        store = d.get("store_name", "Retailer")
        link = d.get("url", "https://pricehound.local")
        guid = f"pricehound-deal-{d.get('product_id')}-{d.get('store_domain')}-{p_price}"

        item_title = f"[{rating_badge} -{disc:.0f}%] {p_title} — {p_curr} {p_price:.2f} at {store}"
        
        desc = (
            f"<![CDATA["
            f"<p><strong>{p_title}</strong> is on sale for <strong>{p_curr} {p_price:.2f}</strong> at {store} (-{disc:.1f}% discount).</p>"
            f"<p>Deal Rating: {rating_badge} | Lowest in 90 Days: {d.get('is_lowest_in_90_days')} | All-Time Low: {d.get('is_all_time_low')}</p>"
            f"<p><a href='{link}'>View Deal on {store}</a></p>"
            f"]]>"
        )

        items_xml.append(f"""    <item>
      <title>{item_title}</title>
      <link>{link}</link>
      <guid isPermaLink="false">{guid}</guid>
      <pubDate>{now_rfc822}</pubDate>
      <description>{desc}</description>
    </item>""")

    xml_content = f"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>PriceHound Deals &amp; Steals Radar</title>
    <link>https://pricehound.local/deals</link>
    <description>Authentic real-time price drops and historical lows across verified retailers (25 dedicated + 826 Schema.org-enabled)</description>
    <lastBuildDate>{now_rfc822}</lastBuildDate>
    <atom:link href="https://pricehound.local/api/v1/deals/feed.xml" rel="self" type="application/rss+xml" />
{chr(10).join(items_xml)}
  </channel>
</rss>"""

    return Response(content=xml_content, media_type="application/rss+xml; charset=utf-8")


@router.get("/feed.json")
@limiter.limit("60/minute")
async def get_deals_json_feed(
    request: Request,
    category: Optional[str] = Query(None, description="Filter deals by category"),
    currency: str = Query("USD", description="Target currency"),
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns authentic real-time JSON Feed 1.1 compliant deals syndication.
    """
    data = await get_best_deals_right_now(request, category, currency, limit, db)
    deals = data.get("deals", [])

    items_json = []
    for d in deals:
        rating_badge = d.get("deal_rating", "DEAL")
        disc = d.get("discount_percent", 0.0)
        p_title = d.get("product_title", "Product")
        p_price, p_curr = deal_price_and_currency(d)
        store = d.get("store_name", "Retailer")
        link = d.get("url", "https://pricehound.local")
        guid = f"pricehound-deal-{d.get('product_id')}-{d.get('store_domain')}-{p_price}"

        items_json.append({
            "id": guid,
            "url": link,
            "title": f"[{rating_badge} -{disc:.0f}%] {p_title} — {p_curr} {p_price:.2f} at {store}",
            "content_text": f"{p_title} dropped to {p_curr} {p_price:.2f} at {store} (-{disc:.1f}% discount).",
            "image": d.get("image_url"),
            "date_published": datetime.now(timezone.utc).isoformat(),
            "_pricehound_meta": d
        })

    return {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "PriceHound Deals & Steals Radar",
        "home_page_url": "https://pricehound.local/deals",
        "feed_url": "https://pricehound.local/api/v1/deals/feed.json",
        "description": "Authentic real-time price drops and historical lows across verified retailers (25 dedicated + 826 Schema.org-enabled)",
        "items": items_json
    }

