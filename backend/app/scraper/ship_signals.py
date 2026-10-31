"""What an Amazon page says about the DELIVERY LOCATION it was rendered for, kept apart from what it says about stock.

"This item cannot be shipped to your selected delivery location" is a statement about the place the request came from (a cookieless request is given a
default New York / London address), not about the item being out of stock. Treating it as out of stock made every Amazon / Flipkart row read "Not
available" for a shopper elsewhere. These helpers read the two facts separately:

  ships_to_location : False when the page says it cannot be delivered to the location shown; None (unknown) otherwise. A page never proves True here.
  location_used     : the "Deliver to ..." text the page showed (for example "New York 10001"), so the answer is labelled with the place it is for.

Stock stays unknown (not False) when the only evidence is a can't-ship notice or "no featured offers available" (which also shows for an address-dependent
offer). Nothing here solves or evades a check.
"""
from __future__ import annotations

import re
from typing import Optional

# Statements about the location, never about stock.
CANNOT_SHIP_PHRASES = (
    "cannot be shipped to your selected delivery location",
    "can't be shipped to your selected delivery location",
    "can’t be shipped to your selected delivery location",
    "this item cannot be shipped to your selected delivery location",
    "does not ship to",
    "can't be delivered to your location",
    "cannot be delivered to your location",
)
# Wording that is address-dependent (the offer exists for some places): stock unknown, not out of stock.
NO_FEATURED_OFFER_PHRASES = ("no featured offers available",)

_CANNOT_SHIP_RE = re.compile(
    r"can(?:no|.)t be shipped to your selected delivery location|cannot be shipped to your selected|does not ship to"
    r"|can.?t be delivered to your location|cannot be delivered to your location|not available for delivery to", re.I)
_NO_OFFER_RE = re.compile(r"no featured offers? available", re.I)


def says_cannot_ship(text: str) -> bool:
    return bool(_CANNOT_SHIP_RE.search(text or ""))


def says_no_featured_offer(text: str) -> bool:
    return bool(_NO_OFFER_RE.search(text or ""))


def delivery_scope_text(soup) -> str:
    """The text of the places a location notice appears: the availability line and the buy box (not the whole page, which also carries other products)."""
    parts = []
    for sel in ("#availability", "#outOfStock", "#outOfStockBuyBox_feature_div", "#deliveryBlockMessage", "#mir-layout-DELIVERY_BLOCK", "#desktop_buybox", "#buybox",
                "#availability_feature_div"):
        for el in soup.select(sel):
            parts.append(el.get_text(" ", strip=True))
    return " ".join(parts)


def ships_to_location_from_soup(soup) -> Optional[bool]:
    """False when the buy box / availability area says it cannot be shipped to the shown location; None otherwise (never True: absence is not evidence)."""
    return False if says_cannot_ship(delivery_scope_text(soup)) else None


def location_used_from_soup(soup) -> Optional[str]:
    """The "Deliver to ..." line of the header, for example "New York 10001" or "London W1"; None when the page shows none."""
    el = soup.select_one("#glow-ingress-line2, #nav-global-location-slot #glow-ingress-line2")
    place = el.get_text(" ", strip=True) if el else ""
    if not place or place.lower() in ("update location", "select your address"):
        return None
    return re.sub(r"\s+", " ", place)[:80]


def third_party_only(soup) -> bool:
    """"No featured offers available" next to a "N options from X" buying-choices block: Amazon itself has no seller for the item, other sellers do. That is a
    statement about the item (stored as "third_party_only"), not about the delivery location."""
    if not says_no_featured_offer(delivery_scope_text(soup)) or says_cannot_ship(delivery_scope_text(soup)):
        return False
    try:
        from app.scraper.parsers.amazon_us import third_party_offer_price
        return third_party_offer_price(soup) is not None
    except Exception:
        return False


_BUYING_OPTIONS_RE = re.compile(r"see all buying options|buying choices|see all buying|other sellers|options? from", re.I)
_EXPLICIT_OOS_RE = re.compile(r"currently unavailable|out of stock|sold out|back in stock|nicht verf|indisponible|agotado|non disponibile", re.I)


def buying_options_only(el) -> bool:
    """Amazon's `outOfStockBuyBox` block that only offers "See All Buying Options" ("High price"): no featured offer here, other sellers exist. That is NOT out of
    stock: the page does not say the item is unavailable, so stock stays unknown."""
    if el is None:
        return False
    text = el.get_text(" ", strip=True)
    return bool(_BUYING_OPTIONS_RE.search(text)) and not _EXPLICIT_OOS_RE.search(text)


def location_notice_state(soup):
    """(ships_to_location, no_featured_offer) for one parsed page. A "no featured offers" line that comes with other sellers' options is NOT a location notice
    (see third_party_only), so it is reported as False here and the caller keeps treating it as unavailable."""
    scope = delivery_scope_text(soup)
    no_offer = says_no_featured_offer(scope) and not third_party_only(soup)
    return (False if says_cannot_ship(scope) else None), no_offer


def mark_unknown_stock(data) -> None:
    """The page said nothing about stock: leave the stock fact unknown (a listing keeps its last known value)."""
    object.__setattr__(data, "in_stock_known", False)
    object.__setattr__(data, "in_stock", True)       # legacy bool default; `in_stock_known` False says it is not evidence
