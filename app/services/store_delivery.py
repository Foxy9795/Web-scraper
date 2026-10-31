"""What a store itself charges and promises for delivering one product to an address, read automatically with no browser extension and no user action.

Two free, public sources, both the ones the store's own storefront uses:
  * Shopify stores: the storefront cart. The product is put in a throw-away cart (no account, no checkout, nothing is bought) and the store's own
    `/cart/shipping_rates.json` answers with the rates it would charge for the address. An empty answer means the store does not ship there.
  * Shopify stores' policy pages (`/policies/refund-policy`, `/policies/shipping-policy`): the return window and a free-shipping threshold when the text states one.
Nothing is estimated here. A store that offers neither source simply has no figures (the page then says so), and the estimated courier routes of
`landed_estimate.py` stay labelled as estimates.
Facts are saved on the listing (`market_json`, by country) with when they were read, so they are shown with their date and refreshed when older than a day.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.store_delivery")

FRESH_SECONDS = 24 * 3600
_TIMEOUT = 10
_COUNTRY_NAMES = {
    "IN": "India", "US": "United States", "GB": "United Kingdom", "CA": "Canada", "AU": "Australia", "NZ": "New Zealand", "DE": "Germany", "FR": "France",
    "IT": "Italy", "ES": "Spain", "NL": "Netherlands", "IE": "Ireland", "JP": "Japan", "SG": "Singapore", "AE": "United Arab Emirates",
}
_CURRENCY_SYMBOL = {"$": {"USD", "CAD", "AUD", "NZD", "SGD"}, "₹": {"INR"}, "£": {"GBP"}, "€": {"EUR"}, "¥": {"JPY", "CNY"}}
_DAYS_RE = re.compile(r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*(?:business\s+|working\s+)?days?", re.I)
_ONE_DAY_RE = re.compile(r"(\d{1,2})\s*(?:business\s+|working\s+)?days?", re.I)


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme or 'https'}://{p.netloc}"


def _handle(url: str) -> Optional[str]:
    m = re.search(r"/products/([^/?#]+)", urlparse(url).path)
    return m.group(1) if m else None


def _days_in(text: str) -> Optional[tuple]:
    m = _DAYS_RE.search(text or "")
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        return (min(lo, hi), max(lo, hi))
    m = _ONE_DAY_RE.search(text or "")
    return (int(m.group(1)), int(m.group(1))) if m else None


async def shopify_shipping(session: AsyncSession, url: str, country: str, postal: str, province: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The store's own shipping rates for one product to one address, or None when this is not a Shopify storefront or the store did not answer."""
    handle, origin = _handle(url), _origin(url)
    if not handle:
        return None
    r = await session.get(f"{origin}/products/{handle}.js", timeout=_TIMEOUT, headers={"Accept": "application/json"})
    if r.status_code != 200 or not r.text.lstrip().startswith("{"):
        return None
    product = r.json()
    variants = [v for v in (product.get("variants") or []) if isinstance(v, dict) and v.get("id")]
    variant = next((v for v in variants if v.get("available")), None)
    if variant is None:
        return None          # nothing can be put in a cart, so the store cannot quote shipping for it
    add = await session.post(f"{origin}/cart/add.js", json={"id": variant["id"], "quantity": 1}, timeout=_TIMEOUT, headers={"Accept": "application/json"})
    if add.status_code != 200:
        return None
    try:
        for country_param in (country, _COUNTRY_NAMES.get(country, country)):
            query = {"shipping_address[zip]": postal, "shipping_address[country]": country_param}
            if province:
                query["shipping_address[province]"] = province
            rates_resp = await session.get(f"{origin}/cart/shipping_rates.json", params=query, timeout=_TIMEOUT, headers={"Accept": "application/json"})
            if rates_resp.status_code != 200 or not rates_resp.text.lstrip().startswith("{"):
                continue
            rates = rates_resp.json().get("shipping_rates")
            if rates is None:
                continue
            cart = await session.get(f"{origin}/cart.js", timeout=_TIMEOUT, headers={"Accept": "application/json"})
            currency = (cart.json().get("currency") or "").upper() if cart.status_code == 200 and cart.text.lstrip().startswith("{") else ""
            if not rates:
                return {"source": "store cart", "ships_to_country": False, "currency": currency or None}
            priced = []
            for rate in rates:
                try:
                    priced.append((float(rate.get("price")), rate))
                except (TypeError, ValueError):
                    continue
            if not priced:
                continue
            cost, best = min(priced, key=lambda x: x[0])
            names = [str(rt.get("presentment_name") or rt.get("name") or "").strip() for _, rt in sorted(priced, key=lambda x: x[0])]
            if cost == 0 and names and all(re.search(r"no shipping|not available|unavailable|no (?:delivery|rates|options)|cannot be shipped|does not ship", n, re.I) for n in names if n):
                # a placeholder rate ("No shipping options available") priced 0 is the store saying it cannot ship here, not free delivery
                return {"source": "store cart", "ships_to_country": False, "currency": currency or None}
            days = next((d for d in (_days_in(n) for n in names) if d), None)
            return {
                "source": "store cart", "ships_to_country": True, "delivery_cost": round(cost, 2), "currency": (best.get("currency") or currency or "").upper() or None,
                "delivery_text": "; ".join(n for n in names[:3] if n)[:160] or "shipping rate from the store's cart",
                "delivery_min_days": days[0] if days else None, "delivery_max_days": days[1] if days else None,
            }
        return None
    finally:
        try:
            await session.post(f"{origin}/cart/clear.js", timeout=_TIMEOUT)
        except Exception:
            pass


async def shopify_policies(session: AsyncSession, origin: str, currency: str) -> Dict[str, Any]:
    """Return window and free-shipping threshold from the store's public policy pages; only what the text states."""
    out: Dict[str, Any] = {}
    for path, kind in (("/policies/refund-policy", "refund"), ("/policies/shipping-policy", "shipping")):
        try:
            r = await session.get(origin + path, timeout=_TIMEOUT, allow_redirects=True)
        except Exception:
            continue
        if r.status_code != 200 or len(r.text) < 400:
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
        if kind == "refund":
            m = re.search(r"(?:return|refund|exchange)[^.]{0,120}?(\d{1,3})[\s-]*(?:calendar\s+|business\s+)?days?|(\d{1,3})[\s-]*(?:calendar\s+|business\s+)?days?[^.]{0,80}?(?:to\s+)?(?:return|refund|exchange)", text, re.I)
            if m:
                days = int(m.group(1) or m.group(2))
                if 1 <= days <= 365:
                    out["return_days"] = days
                    out["return_policy_text"] = f"{days}-day returns (stated on the store's refund policy page)"
        else:
            m = re.search(r"free\s+(?:standard\s+)?(?:shipping|delivery)[^.]{0,60}?(?:over|above|on orders of|orders over|for orders over)\s*([$₹£€¥])?\s*([\d,]+(?:\.\d+)?)", text, re.I)
            if m:
                symbol, amount = m.group(1), float(m.group(2).replace(",", ""))
                if symbol is None or currency.upper() in _CURRENCY_SYMBOL.get(symbol, set()):
                    out["free_shipping_threshold"] = amount
    return out


async def read_listing_delivery(listing: Any, country: str, postal: str, province: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The delivery facts of one listing for one address (see the module docstring). None when no source answered."""
    url = listing.url or ""
    origin = _origin(url)
    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        try:
            facts = await shopify_shipping(session, url, country, postal, province)
        except Exception as exc:
            logger.debug("delivery of %s: %s", url, type(exc).__name__)
            facts = None
        if facts is None:
            return None
        try:
            policies = await shopify_policies(session, origin, facts.get("currency") or listing.currency or "USD")
        except Exception:
            policies = {}
    facts.update({k: v for k, v in policies.items() if v is not None})
    facts["postal"] = postal
    facts["rule_v"] = 2
    facts["observed_at"] = datetime.now(timezone.utc).isoformat()
    return facts


async def read_amazon_delivery(listing: Any, country: str, postal: str) -> Optional[Dict[str, Any]]:
    """An Amazon listing's price / delivery charge / date for one address, from Amazon's own page with the delivery location set (scraper/market_view.py). The facts
    carry the postal code they were read for; a check page is saved as status "needs_owner_browser" (never solved). None when the page could not be read."""
    from app.services import market_views as mv
    others = [d for d in await mv.cached_default_locations() if d != (country.upper(), (postal or "").upper())]
    facts = await mv.read_amazon_for_user(listing.url, [(country, postal)] + others)
    if facts.get("ships_to_default") is False or facts.get("location_kind") in ("fallback_capital", "fallback_probe", "saved_address"):
        # the store would not deliver to the person's PIN; what it said for another place is kept apart as a labelled fallback, never as this address's figure
        refusal = {"status": "not_read", "postal": postal, "ships_to_location": False, "ships_to_country": False, "observed_at": datetime.now(timezone.utc).isoformat()}
        if facts.get("status") == "ok" and facts.get("location_kind") in ("fallback_capital", "fallback_probe", "saved_address"):
            refusal["fallback"] = {**mv.storable(facts), "location_kind": facts.get("location_kind")}
        return refusal
    if facts.get("status") == "ok":
        return mv.storable(facts)
    if facts.get("status") == "needs_owner_browser":
        return {"status": "needs_owner_browser", "postal": postal, "observed_at": datetime.now(timezone.utc).isoformat(), "reason": facts.get("reason")}
    if facts.get("ships_to_default") is False:
        return {"status": "not_read", "postal": postal, "ships_to_location": False, "ships_to_country": False, "observed_at": datetime.now(timezone.utc).isoformat()}
    return None


def _market(listing: Any) -> Dict[str, Any]:
    try:
        data = json.loads(listing.market_json or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _applies_to(facts: Any, postal: str) -> bool:
    """Facts are for this address when they were read for this postal code, or are country-level (Amazon's COUNTRY read has no postal at all). Facts read for
    another postal code (an owner's fallback probe location) never stand in for the user's address."""
    return isinstance(facts, dict) and (not facts.get("postal") or facts.get("postal") == postal)


def is_fresh(listing: Any, country: str, postal: str) -> bool:
    facts = _market(listing).get(country)
    if not _applies_to(facts, postal) or not (facts.get("observed_at") or facts.get("delivery_checked_at")):
        return False
    try:
        newest = max(datetime.fromisoformat(facts[k]) for k in ("observed_at", "delivery_checked_at") if facts.get(k))
        age = (datetime.now(timezone.utc) - newest).total_seconds()
    except (ValueError, TypeError):
        return False
    return age < FRESH_SECONDS


def facts_for(listing: Any, country: str, postal: str) -> Optional[Dict[str, Any]]:
    facts = _market(listing).get(country)
    return facts if _applies_to(facts, postal) else None


_inflight: set = set()


async def _read_fallback(listing: Any, country: str, postal: str, province: Optional[str]) -> Optional[Dict[str, Any]]:
    """The store refused the person's PIN: ask about their other saved addresses (nearest first) and last the capital city of the store's country. The first place the
    store delivers to is returned with what kind of place it is. Nothing here is the person's own price: it is a real store figure for that other place."""
    from app.services import market_views as mv
    domain = urlparse(listing.url or "").netloc.lower().removeprefix("www.")
    cands = [c for c in mv.candidate_locations(domain, await mv.cached_default_locations(), [], store_cc=_store_cc_of(listing)) if c["kind"] != "default_address"]
    for c in cands[:3]:
        try:
            res = await asyncio.wait_for(read_listing_delivery(listing, c["country"], c["postcode"], None), 40)
        except Exception:
            res = None
        if res and res.get("ships_to_country") is not False and res.get("ships_to_location") is not False and res.get("delivery_cost") is not None:
            return {**res, "location_kind": c["kind"], "country": c["country"], "postal": c["postcode"], "label": c.get("label")}
    return None


def _store_cc_of(listing: Any) -> Optional[str]:
    try:
        from app.services.store_country import store_country_code
        st = getattr(listing, "store", None)
        return store_country_code(st.domain if st else None, (st.country.value if st and getattr(st.country, "value", None) else str(st.country)) if st else None)
    except Exception:
        return None


async def refresh_listings(listing_ids: List[int], country: str, postal: str, province: Optional[str] = None) -> int:
    """Never raises: it runs as a background task, so a failure is logged and the page simply keeps showing what it had."""
    try:
        return await _refresh_listings(listing_ids, country, postal, province)
    except Exception as exc:
        logger.warning("delivery refresh failed: %s: %s", type(exc).__name__, exc)
        return 0


async def _refresh_listings(listing_ids: List[int], country: str, postal: str, province: Optional[str] = None) -> int:
    """Background refresh (own DB session): reads the stale listings three at a time and saves what the stores said. Returns how many got new facts."""
    from sqlalchemy import select
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    todo = [i for i in listing_ids if (i, country, postal) not in _inflight]
    _inflight.update((i, country, postal) for i in todo)
    saved = 0
    try:
        async with AsyncSessionLocal() as db:
            listings = (await db.execute(select(StoreProduct).where(StoreProduct.id.in_(todo)))).scalars().all()
            gate = asyncio.Semaphore(3)

            async def one(l: StoreProduct):
                async with gate:
                    try:
                        if "amazon." in ((l.url or "").lower()):
                            return l, await asyncio.wait_for(read_amazon_delivery(l, country, postal), 90)
                        main = await asyncio.wait_for(read_listing_delivery(l, country, postal, province), 40)
                        if main is not None and (main.get("ships_to_country") is False or main.get("ships_to_location") is False):
                            main["fallback"] = await _read_fallback(l, country, postal, province)
                        return l, main
                    except Exception:
                        return l, None
            for l, facts in await asyncio.gather(*(one(l) for l in listings)):
                market = _market(l)
                if facts is None:
                    # Remember that this store gave nothing, so the page is not asked again at every visit. Facts another source already saved under this country
                    # (Amazon's own page read for the shopper's country) are never overwritten by "nothing": only the time of this attempt is added to them.
                    existing = market.get(country)
                    now_iso = datetime.now(timezone.utc).isoformat()
                    if isinstance(existing, dict) and not existing.get("unavailable") and (existing.get("price") is not None or existing.get("delivery_cost") is not None
                                                                                            or existing.get("status")):
                        existing["delivery_checked_at"] = now_iso
                    else:
                        market[country] = {"postal": postal, "observed_at": now_iso, "unavailable": True}
                else:
                    saved += 1
                    fb = facts.pop("fallback", None) if isinstance(facts, dict) else None
                    market[country] = facts
                    if fb:
                        from app.services import market_views as _mv
                        _mv.set_fallback(market, country, postal, fb)
                    elif not (facts.get("ships_to_country") is False or facts.get("ships_to_location") is False):
                        from app.services import market_views as _mv
                        _mv.clear_fallback(market, country, postal)        # the store delivers to the person's own PIN now: an old fallback answer no longer applies
                    if facts.get("return_days") and not l.return_days:
                        l.return_days, l.return_policy_text = facts["return_days"], facts.get("return_policy_text")
                    if facts.get("free_shipping_threshold") and not l.free_shipping_threshold:
                        l.free_shipping_threshold = facts["free_shipping_threshold"]
                l.market_json = json.dumps(market)
            await db.commit()
    finally:
        for i in todo:
            _inflight.discard((i, country, postal))
    return saved
