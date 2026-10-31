"""When may a PRICE alone stand for "in stock"? (narrowed 2026-10-30 after the owner's Amazon UAE example and an independent review of 25 inferred answers: 7 confirmed, 16 undeterminable,
2 contradicted.)

Only when the price came from the store's own STRUCTURED data (schema.org offers that state a price and no availability) on a store that is not Amazon, and nothing on the page
signals unavailability. A price read from visible markup or from a search card says nothing about stock: it stays "unknown" unless the page shows an active add-to-cart control
(handled in `stock_signals.infer_stock_from_page`). Amazon is never inferred from a price: its pages always state availability, and its search-card / "other sellers" prices
exist for items that are "Currently unavailable".

Not applied either when: the page states unavailability / back-order / third-party-only / no featured offer (`availability_detail`), the store cannot ship to the location,
or the read failed (`scrape_error`)."""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

_PAGE_SOURCES = ("PAGE_STRUCTURED",)      # a store API (Target states no stock), a search card, a reader or visible markup never implies stock
FRESH_HOURS = 72


def _is_amazon(*urls_or_hosts: str) -> bool:
    for text in urls_or_hosts:
        if not text:
            continue
        host = (urlparse(text).hostname or "") if "://" in text else str(text)
        if host.lower().removeprefix("www.").startswith("amazon.") or ".amazon." in host.lower():
            return True
    return False


def assume_in_stock(data: Any, domain: str = "") -> bool:
    """Marks a freshly scraped record in stock when its price is structured store data with no unavailability signal. True when it changed the record."""
    if data is None or getattr(data, "in_stock_known", True):
        return False
    price = getattr(data, "price", None)
    if not price or price <= 0 or getattr(data, "in_stock", True) is False:
        return False
    if _is_amazon(domain, getattr(data, "resolved_url", "") or "", getattr(data, "url", "") or ""):
        return False
    if str(getattr(data, "resolution_layer", "") or "").startswith("L0_AMAZON"):
        return False
    if getattr(data, "availability_detail", None) or getattr(data, "ships_to_location", None) is False:
        return False
    if getattr(data, "price_source", None) not in _PAGE_SOURCES:
        return False
    if str(getattr(data, "winning_selector", "") or "").startswith(("meta[", "embedded")):
        return False      # a bare meta price tag (Open Graph / product:price) stays on pages of items that are sold: it says nothing about availability
    object.__setattr__(data, "in_stock", True)
    object.__setattr__(data, "in_stock_known", True)
    return True


def effective_stock_status(listing: Any) -> str:
    """The stock status to show for a saved listing: rows saved as "unknown" whose price is structured store data read cleanly (not Amazon) are in stock."""
    raw = getattr(listing, "stock_status", None)
    if raw == "out_of_stock" and _is_amazon(getattr(listing, "url", "") or "") and getattr(listing, "scrape_layer_used", None) != "BROWSER_EXTENSION":
        # The SERVER read an Amazon page as unavailable. Amazon answers a server in another country differently from the shopper's own address (amazon.co.uk showed
        # "Out of stock" here while the owner's browser in London saw it in stock), so it is not stated as fact until the owner's browser has read the page.
        return "unknown"
    if raw in ("in_stock", "out_of_stock"):
        return raw
    status = "unknown" if raw in (None, "", "unknown") and getattr(listing, "last_scraped_at", None) is not None else (raw or ("in_stock" if getattr(listing, "in_stock", None) else "out_of_stock"))
    if status != "unknown":
        return status
    if _is_amazon(getattr(listing, "url", "") or "") or str(getattr(listing, "scrape_layer_used", "") or "").startswith("L0_AMAZON"):
        return "unknown"
    from datetime import datetime, timezone
    seen = getattr(listing, "last_scraped_at", None)
    if seen is not None:
        if seen.tzinfo is None:
            seen = seen.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - seen).total_seconds() > FRESH_HOURS * 3600:
            return "unknown"      # an old reading says nothing about stock today
    price = getattr(listing, "current_price", None)
    if (price and price > 0 and not (getattr(listing, "scrape_error", None) or "").strip()
            and not getattr(listing, "availability_detail", None) and getattr(listing, "ships_to_location", None) is not False
            and getattr(listing, "in_stock", None) is not False
            and getattr(listing, "price_source", None) in _PAGE_SOURCES
            and not str(getattr(listing, "winning_selector", "") or "").startswith(("meta[", "embedded"))):
        return "in_stock"
    return status
