"""
purchase_retrospective.py — Post-Purchase Retrospective Price Intelligence.

Evaluates user purchases against current market prices to compute post-purchase
savings, price trajectory, and detect price-protection refund opportunities.
"""

from typing import Dict, Any, Optional
from datetime import datetime, timezone
from app.models.purchase import UserPurchase
from app.models.product import Product
from app.services.currency import convert_currency, format_currency_amount


def compute_purchase_retrospective(
    purchase: UserPurchase,
    product: Optional[Product] = None
) -> Dict[str, Any]:
    """
    Computes price movement since purchase, elapsed days, and determines whether
    the user beat the market or has an active price-protection opportunity.
    """
    p_price = purchase.purchase_price
    p_curr = purchase.currency or "USD"
    purchased_at = purchase.purchased_at
    if purchased_at.tzinfo is None:
        purchased_at = purchased_at.replace(tzinfo=timezone.utc)
    
    elapsed_days = max(0, (datetime.now(timezone.utc) - purchased_at).days)

    # Determine current lowest valid market price across all listings
    current_lowest = None
    lowest_store_name = "N/A"
    lowest_url = ""

    if product and product.listings:
        valid = [
            l for l in product.listings
            if l.current_price and l.current_price > 0 and l.in_stock
        ]
        if valid:
            converted = []
            for l in valid:
                c_price = convert_currency(l.current_price, l.currency, p_curr)
                if c_price is not None:      # a listing in a currency with no exchange rate to the purchase currency cannot be compared
                    converted.append((c_price, l))
            if converted:
                converted.sort(key=lambda x: x[0])
                current_lowest = converted[0][0]
                best_l = converted[0][1]
                lowest_store_name = best_l.store.name if best_l.store else "Retailer"
                lowest_url = best_l.url

    # If no in-stock listing found, use purchase price as baseline
    if current_lowest is None:
        current_lowest = p_price

    delta_amount = round(current_lowest - p_price, 2)
    delta_pct = round((delta_amount / p_price * 100), 1) if p_price > 0 else 0.0

    # The window is the one the STORE states (store_products.return_days, from its own structured data) for the store the item was bought from; when the store states none, none is assumed.
    window_days: Optional[int] = None
    bought_from = (purchase.store_name or "").strip().lower()
    if product and product.listings and bought_from:
        for l in product.listings:
            name = getattr(getattr(l, "store", None), "name", "") or ""
            domain = getattr(getattr(l, "store", None), "domain", "") or ""
            if bought_from in (name.lower(), domain.lower()) and getattr(l, "return_days", None):
                window_days = int(l.return_days)
                break

    # Categorize Retrospective Verdict
    if delta_amount < -1.0:
        if window_days is not None and elapsed_days <= window_days:
            status = "PRICE_PROTECTION_OPPORTUNITY"
            headline = f"Price dropped by {format_currency_amount(abs(delta_amount), p_curr)} {elapsed_days} days after you bought, inside the {window_days}-day window the store states."
            badge_color = "amber"
            advice = f"The store states a {window_days}-day window; whether it adjusts prices is in its own policy. Ask it before the window ends."
        elif window_days is not None:
            status = "PRICE_DROPPED_POST_WINDOW"
            headline = f"Price dropped by {format_currency_amount(abs(delta_amount), p_curr)} ({abs(delta_pct)}%), after the store's stated {window_days}-day window."
            badge_color = "zinc"
            advice = "The window the store states has passed."
        else:
            status = "PRICE_DROPPED"
            headline = f"Price dropped by {format_currency_amount(abs(delta_amount), p_curr)} ({abs(delta_pct)}%) since you bought."
            badge_color = "zinc"
            advice = "This store states no return or adjustment window on its page, so none is assumed. Check its policy."
    elif delta_amount > 1.0:
        status = "BEAT_THE_MARKET"
        headline = f"You beat the market! Currently selling for {format_currency_amount(abs(delta_amount), p_curr)} more."
        badge_color = "emerald"
        advice = f"Great timing. You saved {format_currency_amount(abs(delta_amount), p_curr)} ({delta_pct}% value gain)."
    else:
        status = "FAIR_PRICE"
        headline = "Price has remained steady since your purchase."
        badge_color = "blue"
        advice = "No significant price fluctuation detected."

    return {
        "purchase_id": purchase.id,
        "product_id": purchase.product_id,
        "product_title": product.title if product else f"Product #{purchase.product_id}",
        "image_url": product.image_url if product else None,
        "store_name": purchase.store_name,
        "purchase_price": round(p_price, 2),
        "current_lowest_price": round(current_lowest, 2),
        "currency": p_curr,
        "formatted_purchase_price": format_currency_amount(p_price, p_curr),
        "formatted_current_price": format_currency_amount(current_lowest, p_curr),
        "delta_amount": delta_amount,
        "delta_percent": delta_pct,
        "elapsed_days": elapsed_days,
        "window_days": window_days,
        "status": status,
        "headline": headline,
        "advice": advice,
        "badge_color": badge_color,
        "lowest_store_name": lowest_store_name,
        "lowest_url": lowest_url,
        "purchased_at": purchase.purchased_at.isoformat(),
        "notes": purchase.notes
    }
