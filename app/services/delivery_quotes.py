"""Quote adapters: what a STORE charges to deliver one listing to one place (the user's PIN, or a forwarder's warehouse), and the delivery_quote table that keeps the answers.

Each adapter returns ONE quote dict and never raises:
    {leg, provider, amount, currency, min_days, max_days, ships, basis, inputs, observed_at, expires_at}
`basis` is where the number came from: STORE_CART_QUOTE (the store's own cart priced it for that address), STORE_PAGE_STATED (the page / its delivery block says it),
NOT_STATED (nothing could be read: amount None and inputs["reason"] says why). Nothing is estimated here.

Adapters, tried in this order for a non-Amazon store (a URL hint decides which platform goes first; each makes one cheap detection request and stops at the first answer):
  * Shopify: throw-away cart + /cart/shipping_rates.json (services/store_delivery.py, unchanged).
  * WooCommerce Store API: /wp-json/wc/store/v1 cart, update-customer with the address, the cart's shipping_rates (public, no key; nothing is bought).
  * Magento: guest cart + estimate-shipping-methods (public REST, no key; nothing is bought).
  * Amazon: the page read with the delivery location set (store_delivery.read_amazon_delivery / market_views).
  * Last: shipping the page itself states (shipping_cost, a free-shipping threshold the price meets), labelled as stated "for nobody in particular".
Carts are always emptied afterwards. No CAPTCHA is solved and no check page is bypassed (an Amazon check page is reported as needing the owner's browser).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from app.services import store_delivery as sd
from app.services.geo import dest_key

logger = logging.getLogger("pricehound.delivery_quotes")

QUOTE_TTL = timedelta(hours=24)
_T = sd._TIMEOUT


def _now() -> datetime:
    return datetime.now(timezone.utc)


def make_quote(leg: str, provider: str, *, amount: Optional[float] = None, currency: Optional[str] = None, basis: str, reason: Optional[str] = None,
               min_days: Optional[int] = None, max_days: Optional[int] = None, ships: Optional[bool] = None, inputs: Optional[Dict[str, Any]] = None,
               ttl: Optional[timedelta] = QUOTE_TTL) -> Dict[str, Any]:
    now = _now()
    data = dict(inputs or {})
    if reason:
        data["reason"] = reason
    return {"leg": leg, "provider": provider, "amount": None if amount is None else round(float(amount), 2), "currency": (currency or "").upper() or None,
            "min_days": min_days, "max_days": max_days, "ships": ships, "basis": basis, "inputs": data, "observed_at": now.isoformat(),
            "expires_at": (now + ttl).isoformat() if ttl else None}


def not_stated(leg: str, provider: str, reason: str, **kw: Any) -> Dict[str, Any]:
    return make_quote(leg, provider, basis="NOT_STATED", reason=reason, **kw)


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme or 'https'}://{p.netloc}"


def _json(resp: Any) -> Any:
    try:
        return resp.json()
    except Exception:
        return None


# ── Shopify (unchanged logic, wrapped) ────────────────────────────────────────────────────────────────────────────────────────────────────────
async def quote_shopify(session: Any, url: str, country: str, postal: str, province: Optional[str], leg: str) -> Optional[Dict[str, Any]]:
    """None when this is not a Shopify storefront (so the next adapter is tried)."""
    facts = await sd.shopify_shipping(session, url, country, postal, province)
    return quote_from_cart_facts(facts, leg, "Shopify cart", country, postal) if facts is not None else None


def quote_from_cart_facts(facts: Dict[str, Any], leg: str, provider: str, country: str, postal: str) -> Dict[str, Any]:
    """A Shopify-cart facts dict (as saved in market_json) as a quote."""
    inputs = {"dest": dest_key(country, postal), "delivery_text": facts.get("delivery_text")}
    if facts.get("ships_to_country") is False:
        return make_quote(leg, provider, basis="STORE_CART_QUOTE", ships=False, currency=facts.get("currency"), inputs=inputs,
                          reason=f"the store's cart offers no shipping to {country} {postal}")
    if facts.get("delivery_cost") is None:
        return not_stated(leg, provider, "the store's cart returned no price", inputs=inputs)
    if facts.get("delivery_cost") == 0 and re.search(r"no shipping|not available|unavailable|no (?:delivery|rates|options)|cannot be shipped|does not ship", str(facts.get("delivery_text") or ""), re.I):
        return make_quote(leg, provider, basis="STORE_CART_QUOTE", ships=False, currency=facts.get("currency"), inputs=inputs,
                          reason=f"the store's cart lists no shipping option to {country} {postal}")
    return make_quote(leg, provider, amount=facts["delivery_cost"], currency=facts.get("currency"), basis="STORE_CART_QUOTE", ships=True,
                      min_days=facts.get("delivery_min_days"), max_days=facts.get("delivery_max_days"), inputs=inputs)


# ── WooCommerce Store API ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _woo_slug(url: str) -> Optional[str]:
    parts = [p for p in urlparse(url).path.split("/") if p]
    if "product" in parts and parts.index("product") + 1 < len(parts):
        return parts[parts.index("product") + 1]
    return parts[-1] if parts else None


async def quote_woocommerce(session: Any, url: str, country: str, postal: str, province: Optional[str], leg: str) -> Optional[Dict[str, Any]]:
    """The cart's own shipping rates through WooCommerce's public Store API. None when the site has no Store API (so the next adapter is tried)."""
    origin, slug = _origin(url), _woo_slug(url)
    if not slug:
        return None
    base = f"{origin}/wp-json/wc/store/v1"
    r = await session.get(f"{base}/products", params={"slug": slug}, timeout=_T, headers={"Accept": "application/json"})
    products = _json(r) if r.status_code == 200 else None
    if not isinstance(products, list) or not products:
        return None
    product = products[0]
    cart = await session.get(f"{base}/cart", timeout=_T, headers={"Accept": "application/json"})
    nonce = cart.headers.get("Nonce") or cart.headers.get("nonce") or cart.headers.get("X-WC-Store-API-Nonce")
    if cart.status_code != 200 or not nonce:
        return not_stated(leg, "WooCommerce cart", "the store's cart API gave no session token")
    headers = {"Accept": "application/json", "Nonce": nonce, "Content-Type": "application/json"}
    try:
        add = await session.post(f"{base}/cart/add-item", json={"id": product.get("id"), "quantity": 1}, timeout=_T, headers=headers)
        if add.status_code not in (200, 201):      # the Store API answers 201 (created) for an item put in the cart on many installs
            return not_stated(leg, "WooCommerce cart", f"the product could not be put in a cart (HTTP {add.status_code}; it may need options chosen)")
        address = {"country": country.upper(), "postcode": postal, **({"state": province} if province else {})}
        upd = await session.post(f"{base}/cart/update-customer", json={"shipping_address": address, "billing_address": address}, timeout=_T, headers=headers)
        body = _json(upd) if upd.status_code == 200 else None
        if not isinstance(body, dict):
            return not_stated(leg, "WooCommerce cart", f"the cart did not accept the address (HTTP {upd.status_code})")
        packages = body.get("shipping_rates") or []
        rates = [x for pkg in packages for x in (pkg.get("shipping_rates") or [])]
        currency = ((body.get("totals") or {}).get("currency_code") or "").upper() or None
        inputs = {"dest": dest_key(country, postal)}
        if not rates:
            return make_quote(leg, "WooCommerce cart", basis="STORE_CART_QUOTE", ships=None, currency=currency, inputs=inputs,
                              reason=f"the store's cart returned no shipping rate for {country} {postal} (it may not ship there, or needs a full address)")
        priced = []
        for x in rates:
            try:
                minor = int(x.get("currency_minor_unit", (body.get("totals") or {}).get("currency_minor_unit", 2)))
                priced.append((int(x["price"]) / (10 ** minor), x))
            except (KeyError, TypeError, ValueError):
                continue
        if not priced:
            return not_stated(leg, "WooCommerce cart", "the cart's shipping rates had no readable price")
        cost, best = min(priced, key=lambda t: t[0])
        days = sd._days_in(str(best.get("delivery_time") or best.get("name") or ""))
        return make_quote(leg, "WooCommerce cart", amount=cost, currency=(best.get("currency_code") or currency), basis="STORE_CART_QUOTE", ships=True,
                          min_days=days[0] if days else None, max_days=days[1] if days else None, inputs={**inputs, "rate_name": best.get("name")})
    finally:
        try:
            now_cart = await session.get(f"{base}/cart", timeout=_T, headers={"Accept": "application/json"})      # the cart as it is NOW, with the item put in it
            for item in (now_cart.json().get("items") or []) if now_cart.status_code == 200 else []:
                await session.post(f"{base}/cart/remove-item", json={"key": item.get("key")}, timeout=_T, headers=headers)
            await session.delete(f"{base}/cart/items", timeout=_T, headers=headers)
        except Exception:
            pass


# ── Magento REST ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
async def quote_magento(session: Any, url: str, country: str, postal: str, province: Optional[str], leg: str, *, sku: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """estimate-shipping-methods for a guest cart through Magento's public REST API. None when the site is not Magento. `sku` comes from the page's JSON-LD when not given."""
    origin = _origin(url)
    cfg = await session.get(f"{origin}/rest/V1/store/storeConfigs", timeout=_T, headers={"Accept": "application/json"})
    configs = _json(cfg) if cfg.status_code == 200 else None
    if not isinstance(configs, list) or not configs or "base_currency_code" not in configs[0]:
        return None
    currency = str(configs[0].get("base_currency_code") or "").upper() or None
    if sku is None:
        page = await session.get(url, timeout=_T, headers={"Accept": "text/html"})
        m = re.search(r'"sku"\s*:\s*"([^"]{1,64})"', page.text if page.status_code == 200 else "")
        sku = m.group(1) if m else None
    if not sku:
        return not_stated(leg, "Magento cart", "Magento store found but the product's SKU could not be read from its page")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    cart_id = None
    cart_resp = await session.post(f"{origin}/rest/V1/guest-carts", timeout=_T, headers=headers)
    if cart_resp.status_code == 200:
        cart_id = _json(cart_resp)
    if not isinstance(cart_id, str):
        return not_stated(leg, "Magento cart", f"the store would not open a guest cart (HTTP {cart_resp.status_code})")
    add = await session.post(f"{origin}/rest/V1/guest-carts/{cart_id}/items", json={"cartItem": {"quote_id": cart_id, "sku": sku, "qty": 1}}, timeout=_T, headers=headers)
    if add.status_code != 200:
        return not_stated(leg, "Magento cart", f"the product could not be put in a guest cart (HTTP {add.status_code}; it may need options chosen)")
    address = {"country_id": country.upper(), "postcode": postal, **({"region": province} if province else {})}
    est = await session.post(f"{origin}/rest/V1/guest-carts/{cart_id}/estimate-shipping-methods", json={"address": address}, timeout=_T, headers=headers)
    methods = _json(est) if est.status_code == 200 else None
    inputs = {"dest": dest_key(country, postal)}
    if not isinstance(methods, list):
        return not_stated(leg, "Magento cart", f"estimate-shipping-methods failed (HTTP {est.status_code})", inputs=inputs)
    usable = [m for m in methods if m.get("available", True) and m.get("amount") is not None]
    if not usable:
        return make_quote(leg, "Magento cart", basis="STORE_CART_QUOTE", ships=False, currency=currency, inputs=inputs, reason=f"the store offers no shipping method to {country} {postal}")
    best = min(usable, key=lambda m: float(m["amount"]))
    return make_quote(leg, "Magento cart", amount=float(best["amount"]), currency=currency, basis="STORE_CART_QUOTE", ships=True,
                      inputs={**inputs, "method": f"{best.get('carrier_title', '')} {best.get('method_title', '')}".strip()})


# ── Amazon ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def quote_from_amazon_facts(facts: Optional[Dict[str, Any]], leg: str, country: str, postal: str) -> Dict[str, Any]:
    """An Amazon page read (store_delivery.read_amazon_delivery) as a quote."""
    inputs = {"dest": dest_key(country, postal)}
    if not facts:
        return not_stated(leg, "Amazon page", "Amazon's page could not be read for this address", inputs=inputs)
    if facts.get("status") == "needs_owner_browser":
        return not_stated(leg, "Amazon page", "Amazon showed a check page: open it once in your own browser (extension) to read this", inputs=inputs)
    if facts.get("ships_to_location") is False or facts.get("ships_to_country") is False:
        return make_quote(leg, "Amazon page", basis="STORE_PAGE_STATED", ships=False, currency=facts.get("currency"), inputs=inputs,
                          reason=f"Amazon's page says it cannot be delivered to {country} {postal}")
    if facts.get("delivery_cost") is None:
        return not_stated(leg, "Amazon page", "Amazon's page does not show a delivery charge for this address", inputs=inputs, ships=True if facts.get("price") else None)
    if facts["delivery_cost"] == 0 and not (facts.get("delivery_text") or "").strip():
        return not_stated(leg, "Amazon page", "Amazon's delivery box showed no delivery line for this address, so a 0.00 charge is not accepted", inputs=inputs, ships=True if facts.get("price") else None)
    return make_quote(leg, "Amazon page", amount=facts["delivery_cost"], currency=facts.get("currency"), basis="STORE_PAGE_STATED", ships=True,
                      inputs={**inputs, "delivery_text": facts.get("delivery_text"), "rules": facts.get("rule_v")})


# ── page-stated ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def quote_page_stated(listing: Any, leg: str, country: str, postal: str, store_cc: Optional[str] = None) -> Dict[str, Any]:
    """Shipping the listing's page itself states (stored from its structured data / text), or a free-shipping threshold the price meets."""
    inputs = {"dest": dest_key(country, postal), "note": "stated on the store's page for nobody in particular, not priced for this address"}
    cur = listing.currency or "USD"
    from app.services.market_views import store_country_code
    store_cc = store_cc or store_country_code(urlparse(getattr(listing, "url", "") or "").netloc.lower().removeprefix("www."), None)
    if not store_cc or store_cc.upper() != (country or "").upper():
        return not_stated(leg, "store page", "the page's shipping is not stated for delivery to your country (it may only apply inside the store's own country)", inputs=inputs)
    if listing.shipping_cost is not None:
        return make_quote(leg, "store page", amount=listing.shipping_cost, currency=cur, basis="STORE_PAGE_STATED", inputs={**inputs, "shipping_note": listing.shipping_note})
    thr, price = getattr(listing, "free_shipping_threshold", None), listing.current_price
    if thr and price and price >= thr:
        return make_quote(leg, "store page", amount=0.0, currency=cur, basis="STORE_PAGE_STATED", inputs={**inputs, "free_over": thr})
    return not_stated(leg, "store page", "the store's page does not state its shipping", inputs=inputs)


# ── the chain ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _platform_order(url: str) -> List[str]:
    path = urlparse(url).path.lower()
    first = "shopify" if "/products/" in path else "woo" if "/product/" in path else "magento" if path.endswith((".html", ".htm")) else None
    order = ["shopify", "woo", "magento"]
    return ([first] if first else []) + [p for p in order if p != first]


async def quote_store_leg(listing: Any, country: str, postal: str, leg: str, *, province: Optional[str] = None, session: Any = None, store_cc: Optional[str] = None) -> Dict[str, Any]:
    """The best available quote for what this store charges to deliver `listing` to country/postal. Falls through the adapters; when none prices it, the page's own
    stated shipping; when that is absent too, one NOT_STATED quote listing every reason."""
    url = listing.url or ""
    reasons: List[str] = []
    if "amazon." in url.lower():
        try:
            return quote_from_amazon_facts(await asyncio.wait_for(sd.read_amazon_delivery(listing, country, postal), 90), leg, country, postal)
        except Exception as exc:
            reasons.append(f"Amazon read failed ({type(exc).__name__})")
    else:
        own = session is None
        if own:
            from curl_cffi.requests import AsyncSession
            from app.scraper.browser_identity import CHROME_TARGET
            session = AsyncSession(impersonate=CHROME_TARGET)
        try:
            adapters = {"shopify": quote_shopify, "woo": quote_woocommerce, "magento": quote_magento}
            for name in _platform_order(url):
                try:
                    q = await asyncio.wait_for(adapters[name](session, url, country, postal, province, leg), 45)
                except Exception as exc:
                    reasons.append(f"{name} adapter failed ({type(exc).__name__})")
                    continue
                if q is None:
                    continue
                if q["amount"] is not None or q["ships"] is False:
                    return q
                reasons.append(f"{q['provider']}: {q['inputs'].get('reason')}")
        finally:
            if own:
                await session.close()
    page = quote_page_stated(listing, leg, country, postal, store_cc)
    if page["amount"] is not None:
        return page
    detail = "; ".join(reasons) if reasons else "no Shopify / WooCommerce / Magento cart API answered and the page states no shipping"
    return not_stated(leg, "store", detail)


# ── persistence ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _row_to_quote(r: Any) -> Dict[str, Any]:
    def aware(d):
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat() if d else None
    return {"leg": r.leg, "provider": r.provider, "amount": r.amount, "currency": r.currency, "min_days": r.min_days, "max_days": r.max_days, "ships": r.ships,
            "basis": r.basis, "inputs": json.loads(r.inputs_json) if r.inputs_json else {}, "observed_at": aware(r.observed_at), "expires_at": aware(r.expires_at),
            "dest_key": r.dest_key, "store_product_id": r.store_product_id}


async def save_quotes(db: Any, store_product_id: int, dest: str, quotes: Iterable[Dict[str, Any]]) -> None:
    """Replace the saved quotes of the given legs/providers for one listing and destination (history is kept in the archive, not here)."""
    from sqlalchemy import delete
    from app.models.delivery_quote import DeliveryQuote
    for q in quotes:
        await db.execute(delete(DeliveryQuote).where(DeliveryQuote.store_product_id == store_product_id, DeliveryQuote.dest_key == dest,
                                                     DeliveryQuote.leg == q["leg"], DeliveryQuote.provider == q["provider"]))
        db.add(DeliveryQuote(store_product_id=store_product_id, dest_key=dest, leg=q["leg"], provider=q["provider"], amount=q["amount"], currency=q["currency"],
                             min_days=q["min_days"], max_days=q["max_days"], ships=q["ships"], basis=q["basis"], inputs_json=json.dumps(q["inputs"]),
                             observed_at=datetime.fromisoformat(q["observed_at"]), expires_at=datetime.fromisoformat(q["expires_at"]) if q.get("expires_at") else None))
    await db.commit()


async def load_quotes(db: Any, store_product_ids: List[int]) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
    """{store_product_id: {dest_key: [quote...]}} for the given listings."""
    from sqlalchemy import select
    from app.models.delivery_quote import DeliveryQuote
    out: Dict[int, Dict[str, List[Dict[str, Any]]]] = {}
    if not store_product_ids:
        return out
    for r in (await db.execute(select(DeliveryQuote).where(DeliveryQuote.store_product_id.in_(store_product_ids)).order_by(DeliveryQuote.id))).scalars():
        out.setdefault(r.store_product_id, {}).setdefault(r.dest_key, []).append(_row_to_quote(r))
    return out


def is_fresh(q: Optional[Dict[str, Any]]) -> bool:
    if not q or not q.get("expires_at"):
        return False
    try:
        return datetime.fromisoformat(q["expires_at"]) > _now()
    except ValueError:
        return False


def find(quotes: Optional[List[Dict[str, Any]]], leg: str, provider: Optional[str] = None) -> Optional[Dict[str, Any]]:
    for q in quotes or []:
        if q["leg"] == leg and (provider is None or q["provider"] == provider):
            return q
    return None


async def mirror_to_archive(db: Any, product_id: int) -> int:
    """Write every saved quote of the product into the archive: stores/<domain>/delivery.json under "quotes" (by destination key), through the archive helpers.
    The destinations the archive already keeps are left as they are. Returns how many store folders were written."""
    from sqlalchemy import select
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.services import product_archive as pa
    root = pa.archive_root()
    pdir = next((p for p in root.iterdir() if p.is_dir() and p.name.startswith(f"{product_id}-")), None) if root.is_dir() else None
    if pdir is None:
        return 0
    rows = (await db.execute(select(StoreProduct, Store).join(Store, Store.id == StoreProduct.store_id).where(StoreProduct.product_id == product_id))).all()
    saved = await load_quotes(db, [sp.id for sp, _ in rows])
    written = 0
    for sp, store in rows:
        by_dest = saved.get(sp.id)
        if not by_dest:
            continue
        sdir = pdir / "stores" / pa.store_dirname(store.domain)
        sdir.mkdir(parents=True, exist_ok=True)
        with pa._IO_LOCK:
            old = pa.read_json(sdir / "delivery.json", {}) or {}
            quotes = {k: [{kk: vv for kk, vv in q.items() if kk not in ("store_product_id",)} for q in v] for k, v in by_dest.items()}
            if old.get("quotes") != quotes:
                pa.atomic_write_json(sdir / "delivery.json", {**old, "schema_version": pa.SCHEMA_VERSION, "destinations": old.get("destinations") or {}, "quotes": quotes,
                                                              "updated_at": _now().isoformat()})
                written += 1
    return written


# ── background refresh ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
_inflight: set = set()


async def refresh_quotes(product_id: int, dest_country: Optional[str], dest_postal: Optional[str], province: Optional[str] = None) -> int:
    """Background job (own DB session), never raises. Reads: the product's weight (once a week); for each in-stock listing the store's quote to the user's address
    and, for every forwarder card with a warehouse in the store's country, the store's quote to that warehouse. Saves each as a delivery_quote row and mirrors to the archive."""
    key = (product_id, dest_country, dest_postal)
    if key in _inflight:
        return 0
    _inflight.add(key)
    try:
        return await _refresh_quotes(product_id, dest_country, dest_postal, province)
    except Exception as exc:
        logger.warning("delivery quote refresh failed: %s: %s", type(exc).__name__, exc)
        return 0
    finally:
        _inflight.discard(key)


async def _refresh_quotes(product_id: int, dest_country: Optional[str], dest_postal: Optional[str], province: Optional[str]) -> int:
    from sqlalchemy import select
    from app.core.database import AsyncSessionLocal
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.services import rate_cards, weight as weight_svc
    from app.services.store_country import store_country_code
    n = 0
    async with AsyncSessionLocal() as db:
        if weight_svc.is_stale(await weight_svc.stored_weight(db, product_id)):
            await weight_svc.collect_product_weight(db, product_id, fetch=True)
        rows = (await db.execute(select(StoreProduct, Store).join(Store, Store.id == StoreProduct.store_id).where(StoreProduct.product_id == product_id))).all()
        saved = await load_quotes(db, [sp.id for sp, _ in rows])
        forwarders = rate_cards.load_cards("forwarders")
        gate = asyncio.Semaphore(3)

        async def one(sp: Any, store: Any) -> List[tuple]:
            if not sp.current_price or sp.in_stock is False:
                return []
            async with gate:
                cc = store_country_code(store.domain, store.country.value if getattr(store.country, "value", None) else str(store.country)) or ""
                jobs = []          # (dest_key, leg, country, postal)
                if dest_country and dest_postal:
                    jobs.append((dest_key(dest_country, dest_postal), "store_to_dest", dest_country, dest_postal))
                if cc and dest_country and cc != dest_country.upper():
                    for card in forwarders:
                        wh = rate_cards.warehouse_in(card, cc)
                        if wh and wh.get("postcode"):
                            jobs.append((dest_key(cc, wh["postcode"]), "store_to_forwarder", cc, str(wh["postcode"])))
                results, seen = [], set()
                for dk, leg, c, p in jobs:
                    if (dk, leg) in seen:
                        continue
                    seen.add((dk, leg))
                    fresh_q = find(saved.get(sp.id, {}).get(dk), leg)
                    if is_fresh(fresh_q):
                        q0 = fresh_q        # no new read for this place, but a refused PIN still needs its other places asked once
                    else:
                        q0 = await quote_store_leg(sp, c, p, leg, province=province if leg == "store_to_dest" else None, store_cc=cc)
                        results.append((dk, q0))
                    if leg == "store_to_dest" and q0.get("ships") is False and "amazon." not in (sp.url or "").lower():
                        # the store will not deliver to the person's PIN: ask about their other addresses and last the capital city; the first place it delivers to is saved
                        # under that place's own key and labelled (it is a real store figure for that place, never the person's price)
                        from app.services.market_views import cached_default_locations, candidate_locations
                        dom = (store.domain or "").lower().removeprefix("www.")
                        for cand in [x for x in candidate_locations(dom, await cached_default_locations(), [], store_cc=cc) if x["kind"] != "default_address"][:3]:
                            fdk = dest_key(cand["country"], cand["postcode"])
                            if is_fresh(find(saved.get(sp.id, {}).get(fdk), leg)):
                                break
                            fq = await quote_store_leg(sp, cand["country"], cand["postcode"], leg, store_cc=cc)
                            fq["inputs"] = {**(fq.get("inputs") or {}), "address_kind": cand["kind"], "address_label": cand.get("label")}
                            results.append((fdk, fq))
                            if fq.get("ships") is not False and fq.get("amount") is not None:
                                break
                return [(sp.id, dk, q) for dk, q in results]
        for batch in await asyncio.gather(*(one(sp, st) for sp, st in rows), return_exceptions=True):
            if isinstance(batch, Exception):
                continue
            for sp_id, dk, q in batch:
                await save_quotes(db, sp_id, dk, [q])
                n += 1
        await mirror_to_archive(db, product_id)
    return n
