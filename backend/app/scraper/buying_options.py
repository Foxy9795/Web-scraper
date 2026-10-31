"""Amazon "See All Buying Options" pages: no featured offer, so the extension (an ordinary shopper click) opens the offers panel and sends what it shows.

The cheapest offer that STATES it is new, and whose amount does not name another currency, is the price a shopper can pay. Anything else (used, refurbished,
condition not stated, an unreadable amount, a dollar sign on a store whose currency is not a dollar one) is never a price: unknown beats a guess."""
from __future__ import annotations

import re
from typing import Optional

_DOLLAR_CURRENCIES = ("USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN", "ARS", "CLP", "COP")


def lowest_new_offer(offers: list, currency: Optional[str]) -> Optional[dict]:
    from app.scraper.base_parser import parse_numeric_price
    from app.services.currency import explicit_currency
    best = None
    for o in offers or []:
        if not isinstance(o, dict) or str(o.get("condition") or "").lower() != "new":
            continue
        text = str(o.get("price_text") or "")[:40]
        stated = explicit_currency(text)
        if stated and currency and stated != currency:
            continue
        if "$" in text and currency and currency not in _DOLLAR_CURRENCIES:
            continue
        price = parse_numeric_price(re.sub(r"[^\d.,]", "", text), currency=currency)
        if price and price > 0 and (best is None or price < best["price"]):
            best = {"price": price, "seller": str(o.get("seller") or "")[:80] or None}
    return best


def apply_offer_price(data, offers: list) -> bool:
    """Gives a priceless Amazon read (title, no featured offer) the cheapest new offer's price and seller. True when a price was set."""
    if data is None or not (getattr(data, "title", "") or "").strip() or (data.price and data.price > 0) or not offers:
        return False
    picked = lowest_new_offer(offers, data.currency)
    if not picked:
        return False
    data.price = picked["price"]
    if picked["seller"]:
        data.seller_name = picked["seller"]
    data.in_stock, data.in_stock_known = True, True
    data.availability_detail = None
    return True
