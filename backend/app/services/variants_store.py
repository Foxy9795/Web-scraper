"""Variants (sizes, colours, volume tiers...) read from a store page while the page is in hand, kept on the listing, and turned into the API answer.

The page is read once when the price is read (server scrape, re-scrape, or the browser extension), so "Load variants" no longer needs a second fetch of a
store that blocks the server. The snapshot holds only what the page declared; unknown stays absent.
"""
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.scraper.offer_extras import extract_offer_extras
from app.scraper.variant_matrix import extract_variant_matrix
from app.services.currency import convert_currency


def _is_real_variant_list(summary: Optional[Dict[str, Any]]) -> bool:
    """More than one entry that can be told apart. A list of identical titles with no option (colour, size, storage...) is the same item offered by several sellers
    or at several prices (Best Buy's Xbox page), not variants: showing it as variants was misleading."""
    if not summary or not summary.get("variants"):
        return False
    variants = summary["variants"]
    if len(variants) < 2:
        return False
    if any(v.get("options") for v in variants):
        return True
    return len({(v.get("title") or "").strip().lower() for v in variants}) > 1


def snapshot_from_html(html: str, url: str) -> Optional[str]:
    """JSON text of the variant matrix summary and offer extras the page declares, or None when the page could not be read."""
    if not html or len(html) < 200:
        return None
    try:
        matrix = extract_variant_matrix(html, url)
        extras = extract_offer_extras(html)
    except Exception:
        return None
    return json.dumps({
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "summary": (lambda s: s if _is_real_variant_list(s) else None)(matrix.summary() if matrix else None),
        "matrix_currency": matrix.currency if matrix else None,
        "extras": extras,
    })


def payload_from_snapshot(product_id: int, listing: Any, snapshot_json: str, target: str) -> Optional[Dict[str, Any]]:
    """The /variants answer for a stored snapshot (prices also converted to `target` where an exchange rate exists)."""
    try:
        snap = json.loads(snapshot_json)
    except (TypeError, ValueError):
        return None
    payload: Dict[str, Any] = {
        "product_id": product_id, "url": listing.url, "checked_at": snap.get("checked_at"), "display_currency": target, "has_variants": False,
        "from_page_read": True,
    }
    summary = snap.get("summary")
    if summary and not _is_real_variant_list(summary):
        summary = None      # snapshots stored before this rule: the same item at several prices is not a variant list
    if summary:
        source_currency = summary.get("currency") or listing.currency
        for variant in summary["variants"]:
            for field in ("price", "original_price"):
                value = variant.get(field)
                cur = variant.get("currency") or source_currency
                variant[f"{field}_converted"] = convert_currency(value, cur, target) if value is not None and cur else None
        for key in ("min_price", "max_price"):
            summary[f"{key}_converted"] = convert_currency(summary[key], source_currency, target) if summary.get(key) is not None and source_currency else None
        summary["currency"] = source_currency
        summary["currency_from_listing"] = bool(not snap.get("matrix_currency"))
        payload.update(summary)
        payload["has_variants"] = True
    extras = snap.get("extras") or {"volume_tiers": [], "min_order_quantity": None, "price_hidden_until_cart": None}
    for tier in extras.get("volume_tiers", []):
        tier["unit_price_converted"] = convert_currency(tier["unit_price"], listing.currency, target) if listing.currency else None
    payload["extras"] = extras
    payload["listing_currency"] = listing.currency
    return payload
