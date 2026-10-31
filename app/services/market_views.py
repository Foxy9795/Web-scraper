"""Keeps each international listing's "as the store shows it in YOUR country" facts (scraper/market_view.py) up to date.

Which place the store is asked about, in order:
  1. the user's default address (country + postcode), when the store ships there;
  2. otherwise the owner's fallback probe location in the STORE'S OWN country (a ProbeLocation, mirrored to data/probe_locations.json; postcodes only);
  3. otherwise the listing is "not read" - nothing is guessed. A store check page (CAPTCHA) is never solved: the status is "needs_owner_browser".
Facts are saved on the listing (`market_json`, by country) with when they were read, which place they are for and why that place was used; nothing is estimated.
"""
import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.address import Address
from app.scraper import market_view
from app.scraper.market_view import STATUS_NOT_READ, STATUS_OK, STATUS_OWNER_BROWSER, amazon_market_view, amazon_with_location  # noqa: F401  (amazon_market_view kept importable)
from app.services.store_country import store_country_code

logger = logging.getLogger("pricehound.market_views")

PROBE_FILE = Path(__file__).resolve().parents[2] / "data" / "probe_locations.json"
_LOCATION_CACHE_SECONDS = 600
_loc_cache: Dict[str, Any] = {"at": 0.0, "defaults": []}


# ── the owner's fallback probe locations (postcodes only) ─────────────────────────────────────────────────────────────────────────────────────────
def _clean_probe(row: Dict[str, Any]) -> Optional[Dict[str, str]]:
    country = str(row.get("country") or "").strip().upper()
    postcode = str(row.get("postcode") or "").strip().upper()
    if len(country) != 2 or not postcode or len(postcode) > 16:
        return None
    return {"label": str(row.get("label") or f"{country} probe").strip()[:60], "country": country, "postcode": postcode,
            "city": (str(row.get("city")).strip()[:100] if row.get("city") else ""), "use_for": str(row.get("use_for") or "amazon").strip().lower()[:40] or "amazon"}


def load_probe_locations(path: Optional[Path] = None) -> List[Dict[str, str]]:
    """The mirror file's rows ({label, country, postcode, city, use_for}); a missing or unreadable file is an empty list."""
    try:
        data = json.loads((path or PROBE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("probe_locations", data) if isinstance(data, dict) else data
    return [r for r in (_clean_probe(x) for x in (rows if isinstance(rows, list) else []) if isinstance(x, dict)) if r]


def save_probe_locations(rows: List[Dict[str, Any]], path: Optional[Path] = None) -> None:
    target = path or PROBE_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = [r for r in (_clean_probe(x) for x in rows) if r]
    target.write_text(json.dumps({"probe_locations": clean}, indent=2), encoding="utf-8")


def probes_for(country: str, family: str, probes: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Probe locations in `country` the owner allowed for this store family ("all" or a comma list containing it)."""
    return [p for p in probes if p["country"] == (country or "").upper() and ("all" in p["use_for"].split(",") or family in p["use_for"].split(","))]


# A major-city postcode per country: the last place asked when none of the person's own addresses (or their own fallback) works. The store's answer for it is a real
# store figure for THAT place, shown as such, never as the price to the person's own address.
CAPITAL_POSTCODE = {"IN": "110001", "US": "20500", "GB": "SW1A 1AA", "UK": "SW1A 1AA", "DE": "10115", "FR": "75001", "IT": "00184", "ES": "28001", "NL": "1012", "CA": "K1A 0B1",
                    "AU": "2600", "JP": "100-0001", "SG": "018956", "BR": "70040-010", "MX": "06000", "KR": "04524", "SE": "111 21", "CH": "3003", "PL": "00-001"}


def _nearness(main_postcode: str, other_postcode: str) -> int:
    """How many leading characters two postcodes share: PINs / ZIPs of nearby places start alike, so more shared means nearer."""
    n = 0
    for x, y in zip((main_postcode or "").replace(" ", "").upper(), (other_postcode or "").replace(" ", "").upper()):
        if x != y:
            break
        n += 1
    return n


def candidate_locations(domain: str, defaults: List[Tuple[str, str]], probes: List[Dict[str, str]], family: str = "amazon", store_cc: Optional[str] = None) -> List[Dict[str, str]]:
    """The ordered places to ask the store about: default addresses first (kind "default_address"), then the owner's fallback probe in the store's own country
    (kind "fallback_probe"). Duplicates are dropped."""
    out: List[Dict[str, str]] = []
    seen = set()
    norm = lambda c, p: ((c or "").upper(), (p or "").replace(" ", "").replace("-", "").upper())  # noqa: E731
    defaults = [d for d in defaults if d and d[0] and (d[1] or "").strip()]     # a place without a PIN cannot be asked about
    main_country, main_postcode = (defaults[0] if defaults else ("", ""))
    others = sorted(defaults[1:], key=lambda d: (0 if (d[0] or "").upper() == (main_country or "").upper() else 1, -_nearness(main_postcode, d[1])))
    for i, (country, postcode) in enumerate(list(defaults[:1]) + others):
        k = norm(country, postcode)
        if country and k not in seen:
            seen.add(k)
            out.append({"kind": "default_address" if i == 0 else "saved_address", "country": k[0], "postcode": (postcode or "").upper()})
    store_cc = (store_cc or store_country_code(domain, None))
    for p in probes_for(store_cc or "", family, probes):
        k = norm(p["country"], p["postcode"])
        if k not in seen:
            seen.add(k)
            out.append({"kind": "fallback_probe", "country": p["country"], "postcode": p["postcode"], "label": p["label"]})
    cap = CAPITAL_POSTCODE.get((store_cc or "").upper())
    if cap and norm(store_cc, cap) not in seen:
        out.append({"kind": "fallback_capital", "country": (store_cc or "").upper(), "postcode": cap, "label": "capital city of the store's country"})
    return out


async def read_amazon_for_user(url: str, defaults: List[Tuple[str, str]], probes: Optional[List[Dict[str, str]]] = None, *, want_html: bool = False,
                               reader: Optional[Callable[..., Awaitable[Dict[str, Any]]]] = None) -> Dict[str, Any]:
    """Reads an Amazon product page for the first place in `candidate_locations` that the store ships to. The result's `status` is "ok" (with
    `location_kind`), "needs_owner_browser" (a check page: stop, the person opens it in their own browser) or "not_read". A default address the store says it
    cannot deliver to is remembered in `ships_to_default` (False) so the page can say so, then the owner's fallback in the store's own country is tried."""
    from urllib.parse import urlparse
    reader = reader or amazon_with_location
    domain = (urlparse(url).netloc or "").lower().removeprefix("www.")
    tried_default_refused = False
    last: Dict[str, Any] = {"status": STATUS_NOT_READ, "reason": "no delivery location to ask the store about"}
    for cand in candidate_locations(domain, defaults, probes if probes is not None else load_probe_locations()):
        res = await reader(url, cand["country"], cand["postcode"] or None, want_html=want_html)
        if res.get("status") == STATUS_OWNER_BROWSER:
            return {**res, "location_kind": cand["kind"]}
        if res.get("status") != STATUS_OK:
            last = res
            continue
        if res.get("ships_to_location") is False:
            tried_default_refused = tried_default_refused or cand["kind"] == "default_address"
            last = {**res, "status": STATUS_NOT_READ, "reason": "the store says it cannot deliver to that location"}
            continue
        res["location_kind"] = cand["kind"]
        if tried_default_refused:
            res["ships_to_default"] = False
        return res
    if tried_default_refused:
        last["ships_to_default"] = False
    return last


# ── the saved default addresses ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
async def destination_countries(db: AsyncSession) -> List[str]:
    rows = (await db.execute(select(Address.country).where(Address.is_default.is_(True)))).scalars().all()
    return sorted({(c or "").upper() for c in rows if c})


async def destination_locations(db: AsyncSession) -> List[Tuple[str, str]]:
    # The main (default) address first, then the person's other saved addresses: the cascade asks the store about each until one works.
    rows = (await db.execute(select(Address.country, Address.postal_code).order_by(Address.is_default.desc(), Address.id))).all()
    return [((c or "").upper(), (p or "").upper()) for c, p in rows if c]


async def cached_default_locations() -> List[Tuple[str, str]]:
    """The default addresses' (country, postcode), read from the database at most every ten minutes (the scraper calls this without a request session)."""
    if time.time() - _loc_cache["at"] < _LOCATION_CACHE_SECONDS:
        return list(_loc_cache["defaults"])
    try:
        from app.core.database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            defaults = await destination_locations(db)
    except Exception as exc:
        logger.debug("default addresses unavailable: %s", type(exc).__name__)
        defaults = list(_loc_cache["defaults"])
    _loc_cache.update(at=time.time(), defaults=defaults)
    return list(defaults)


async def scrape_default_locations() -> List[Tuple[str, str]]:
    """The delivery places an ordinary (scheduled or manual) scrape may use: none. The person's own PIN is sent to a store only when they press "Read delivery from
    the stores now" (those reads call `cached_default_locations` themselves), never as a side effect of reading a price."""
    return []


def forget_cached_locations() -> None:
    _loc_cache.update(at=0.0, defaults=[])


def read_market(listing: Any) -> Dict[str, Any]:
    try:
        data = json.loads(listing.market_json or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


RULES_VERSION = 2      # facts and quotes saved by code that applies today's delivery rules carry this number; older ones are read again before a 0.00 charge is shown


def storable(facts: Dict[str, Any]) -> Dict[str, Any]:
    """What goes into market_json: everything but the page itself."""
    return {**{k: v for k, v in facts.items() if k != "html"}, "rule_v": RULES_VERSION}


def fallback_key(country: str, postal: str) -> str:
    return f"{(country or '').upper()}-{(postal or '').replace(' ', '').upper()}"


def set_fallback(market: Dict[str, Any], country: str, postal: str, fb: Dict[str, Any]) -> None:
    """The answer a store gave for another place because it refused the person's address (country, postal): one slot per refused address, so two addresses never overwrite each other."""
    market.setdefault("fallbacks", {})[fallback_key(country, postal)] = fb


def clear_fallback(market: Dict[str, Any], country: str, postal: str) -> None:
    (market.get("fallbacks") or {}).pop(fallback_key(country, postal), None)


def get_fallback(market: Dict[str, Any], country: str, postal: str) -> Optional[Dict[str, Any]]:
    fb = (market.get("fallbacks") or {}).get(fallback_key(country, postal))
    return fb if isinstance(fb, dict) else None


async def refresh_listing_market(listing: Any, countries: List[str], postals: Optional[Dict[str, str]] = None,
                                 reader: Optional[Callable[..., Awaitable[Dict[str, Any]]]] = None) -> bool:
    """Reads the Amazon listing for each destination country where the store is abroad (and, in the store's own country, at the default address's postcode).
    True when something new was saved. A check page is saved as {"status": "needs_owner_browser"} so the page can say to open it in your own browser."""
    domain = (listing.store.domain if getattr(listing, "store", None) else "") or ""
    if "amazon." not in domain.lower() or not countries:
        return False
    postals = postals or {}
    probes = load_probe_locations()
    market = read_market(listing)
    changed = False
    for country in countries:
        defaults = [(country, postals.get(country, ""))]
        facts = await read_amazon_for_user(listing.url, defaults, probes, reader=reader)
        if facts.get("status") == STATUS_OK and facts.get("location_kind") not in (None, "default_address"):
            # the store would not deliver to the person's PIN and answered for another place: that answer is kept apart, never as this country's figures
            market[country] = {"status": STATUS_NOT_READ, "ships_to_location": False, "ships_to_country": False, "postal": postals.get(country) or None,
                               "observed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            set_fallback(market, country, postals.get(country) or "", {**storable(facts), "location_kind": facts.get("location_kind")})
            changed = True
        elif facts.get("status") == STATUS_OK:
            market[country] = storable(facts)
            changed = True
        elif facts.get("status") == STATUS_OWNER_BROWSER:
            market[country] = {"status": STATUS_OWNER_BROWSER, "observed_at": facts.get("observed_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "postal": postals.get(country) or None, "reason": facts.get("reason")}
            changed = True
        elif facts.get("ships_to_default") is False and not (market.get(country) or {}).get("price"):
            market[country] = {"status": STATUS_NOT_READ, "ships_to_location": False, "ships_to_country": False, "postal": postals.get(country) or None,
                               "observed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            changed = True
    if changed:
        listing.market_json = json.dumps(market)
    return changed


async def refresh_many(listings: List[Any], countries: List[str], postals: Optional[Dict[str, str]] = None) -> int:
    """Concurrent (two at a time) refresh of several listings; returns how many were updated."""
    gate = asyncio.Semaphore(2)

    async def one(listing: Any) -> bool:
        async with gate:
            try:
                ok = await asyncio.wait_for(refresh_listing_market(listing, countries, postals), 90)
                await asyncio.sleep(1.0)            # a pause between stores: Amazon is never hit back to back
                return ok
            except Exception as exc:
                logger.info("market view of listing %s failed: %s", getattr(listing, "id", "?"), type(exc).__name__)
                return False

    return sum(1 for ok in await asyncio.gather(*(one(l) for l in listings)) if ok)
