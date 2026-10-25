"""What a store's page says about delivery to the location set in the USER'S OWN browser (read by the extension).

The location belongs to the person's browser session (a store remembers the PIN/ZIP they set there). This module only reads the words the page itself shows:
the location it names, the delivery message, and its "cannot be shipped to your selected location" notice. It never computes a date, never reads a different
location than the one shown, and a store with no reader here simply returns nothing.
"""
import re
from typing import Any, Dict, Optional

from bs4 import BeautifulSoup

_AMAZON_DELIVERY_BLOCKS = (
    "#mir-layout-DELIVERY_BLOCK-slot-PRIMARY_DELIVERY_MESSAGE_LARGE",
    "#mir-layout-DELIVERY_BLOCK-slot-SECONDARY_DELIVERY_MESSAGE_LARGE",
    "#deliveryBlockMessage",
    "#ddmDeliveryMessage",
)
_CANNOT_SHIP_RE = re.compile(r"cannot be shipped to your selected delivery location|can.?t be delivered to your location|not available for shipping to your location", re.I)


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el is not None else ""


def browser_delivery_from_html(html: str, domain: str) -> Optional[Dict[str, Any]]:
    """{delivery_text, delivery_location_text, ships_to_postal} from a rendered page, or None when the store is not supported or the page shows nothing about delivery."""
    d = (domain or "").lower().removeprefix("www.")
    if not d.startswith("amazon."):
        return None
    soup = BeautifulSoup(html or "", "html.parser")
    location = _text(soup.select_one("#glow-ingress-line2"))[:80] or None
    messages = [t for t in (_text(soup.select_one(sel)) for sel in _AMAZON_DELIVERY_BLOCKS) if t]
    cannot = bool(_CANNOT_SHIP_RE.search(soup.get_text(" ", strip=True)[:200000])) and not soup.select_one("#add-to-cart-button, #buy-now-button")
    if not messages and not cannot:
        return {"delivery_text": None, "delivery_location_text": location, "ships_to_postal": None} if location else None
    text = " ".join(dict.fromkeys(messages))[:200] or None
    return {"delivery_text": text, "delivery_location_text": location, "ships_to_postal": False if cannot else (True if text else None)}
