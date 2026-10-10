"""
cross_store_arbitrage.py — Cross-Store Real-Time Price Arbitrage Engine.

Scans multi-store listings for the exact same tracked product to identify
immediate price differences between retailers (e.g. "Same item is $40 cheaper at Best Buy right now").
Generates actionable arbitrage opportunities with authentic pricing and direct store links.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import logging
from app.services.currency import convert_currency

logger = logging.getLogger("pricehound.cross_store_arbitrage")


def detect_cross_store_arbitrage(
    product_title: str,
    listings: List[Dict[str, Any]],
    user_currency: str = "USD",
    min_savings_amount: float = 5.0,
    min_savings_percent: float = 5.0
) -> Optional[Dict[str, Any]]:
    """
    Detects cross-store price arbitrage opportunities across multiple store listings for a product.
    Returns None if fewer than 2 valid in-stock store listings exist or if no significant arbitrage exists.
    """
    if not listings or len(listings) < 2:
        return None

    # Filter in-stock listings with valid numeric prices
    valid_listings = []
    for l in listings:
        price = l.get("current_price") or l.get("price") or l.get("converted_price")
        if price is None:
            continue
        try:
            price_f = float(price)
        except (ValueError, TypeError):
            continue

        if price_f <= 0:
            continue

        curr = l.get("currency") or "USD"
        norm_price = convert_currency(price_f, curr, user_currency)
        if norm_price is None:
            continue    # no exchange rate between this store's currency and the display currency: it cannot be compared
        store_name = l.get("store_name") or l.get("store", {}).get("name") or "Retailer"
        store_domain = l.get("store_domain") or l.get("store", {}).get("domain") or ""
        url = l.get("url") or ""
        in_stock = l.get("in_stock", True)

        if in_stock:
            valid_listings.append({
                "store_name": store_name,
                "store_domain": store_domain,
                "raw_price": price_f,
                "raw_currency": curr,
                "normalized_price": round(norm_price, 2),
                "url": url
            })

    if len(valid_listings) < 2:
        return None

    # Sort by normalized price ascending
    valid_listings.sort(key=lambda x: x["normalized_price"])
    lowest = valid_listings[0]
    highest = valid_listings[-1]

    # Find highest savings compared to other stores
    arbitrage_pairs = []
    for comp in valid_listings[1:]:
        diff_amount = round(comp["normalized_price"] - lowest["normalized_price"], 2)
        diff_pct = round((diff_amount / comp["normalized_price"]) * 100.0, 1) if comp["normalized_price"] > 0 else 0.0

        if diff_amount >= min_savings_amount and diff_pct >= min_savings_percent:
            arbitrage_pairs.append({
                "cheaper_store": lowest["store_name"],
                "cheaper_price": lowest["normalized_price"],
                "cheaper_url": lowest["url"],
                "higher_store": comp["store_name"],
                "higher_price": comp["normalized_price"],
                "higher_url": comp["url"],
                "savings_amount": diff_amount,
                "savings_percent": diff_pct,
                "currency": user_currency
            })

    if not arbitrage_pairs:
        return None

    best_pair = max(arbitrage_pairs, key=lambda x: x["savings_amount"])

    headline = (
        f"Same item is {user_currency} {best_pair['savings_amount']:.2f} ({best_pair['savings_percent']}%) "
        f"cheaper at {best_pair['cheaper_store']} vs {best_pair['higher_store']} right now!"
    )

    return {
        "has_arbitrage": True,
        "product_title": product_title,
        "user_currency": user_currency,
        "lowest_price": lowest["normalized_price"],
        "lowest_store": lowest["store_name"],
        "lowest_store_url": lowest["url"],
        "highest_price": highest["normalized_price"],
        "highest_store": highest["store_name"],
        "max_savings_amount": best_pair["savings_amount"],
        "max_savings_percent": best_pair["savings_percent"],
        "headline": headline,
        "all_opportunities": arbitrage_pairs,
        "detected_at": datetime.now(timezone.utc).isoformat()
    }
