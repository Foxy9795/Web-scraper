"""Saved delivery addresses and shipping profiles (forwarders / couriers), and the cost of getting a tracked product to an address through them.

Honest limits, stated in the answers themselves: a store's delivery date and whether it ships to a PIN come only from what the store's own page said
(read in the user's browser); a forwarder's fee is the figures the user typed from that service's published rates ("your entry"). Nothing is looked up
from a service, estimated, or guessed here.
"""
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.auth import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.address import Address, ShippingProfile
from app.models.probe_location import ProbeLocation
from app.models.product import Product
from app.models.user import User
from app.services.currency import convert_currency
from app.services import store_delivery as sd
from app.services import delivery_quotes as dq
from app.services import geo, landed_routes, rate_cards
from app.services import weight as weight_svc
from app.services.geo import dest_key

router = APIRouter(tags=["addresses and shipping"])

MAX_ADDRESSES = 20
MAX_PROFILES = 30

# Postal code shapes by country. A country not listed accepts 3-10 letters/digits/spaces/hyphens (nothing is rejected that could be real).
_POSTAL = {
    "IN": r"\d{6}", "US": r"\d{5}(?:-\d{4})?", "GB": r"[A-Za-z]{1,2}\d[A-Za-z\d]?\s*\d[A-Za-z]{2}", "CA": r"[A-Za-z]\d[A-Za-z]\s*\d[A-Za-z]\d",
    "AU": r"\d{4}", "NZ": r"\d{4}", "DE": r"\d{5}", "FR": r"\d{5}", "IT": r"\d{5}", "ES": r"\d{5}", "NL": r"\d{4}\s*[A-Za-z]{2}", "JP": r"\d{3}-?\d{4}",
    "SG": r"\d{6}", "BR": r"\d{5}-?\d{3}", "MX": r"\d{5}", "CN": r"\d{6}", "KR": r"\d{5}", "PL": r"\d{2}-\d{3}", "SE": r"\d{3}\s?\d{2}",
}
_COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")


def _clean_postal(country: str, value: str) -> str:
    code = re.sub(r"\s+", " ", (value or "").strip())
    pattern = _POSTAL.get(country.upper())
    if pattern is not None and not re.fullmatch(pattern, code):
        raise ValueError(f"That does not look like a valid {country.upper()} postal code.")
    if pattern is None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 \-]{1,14}", code):
        raise ValueError("Postal codes use letters, digits, spaces and hyphens only.")
    return code.upper()


class AddressIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    recipient: Optional[str] = Field(None, max_length=120)
    line1: Optional[str] = Field(None, max_length=200)
    line2: Optional[str] = Field(None, max_length=200)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    postal_code: str = Field(..., min_length=2, max_length=16)
    country: str = Field(..., min_length=2, max_length=2)
    phone: Optional[str] = Field(None, max_length=32)
    is_default: bool = False

    @field_validator("country")
    @classmethod
    def _country(cls, v: str) -> str:
        if not _COUNTRY_RE.match(v):
            raise ValueError("Use the two-letter country code, for example IN or US.")
        return v.upper()


def _address_out(a: Address) -> dict:
    return {c: getattr(a, c) for c in ("id", "label", "recipient", "line1", "line2", "city", "state", "postal_code", "country", "phone", "is_default")}


@router.get("/addresses")
async def list_addresses(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id))).scalars().all()
    return {"addresses": [_address_out(a) for a in rows]}


@router.post("/addresses", status_code=201)
@limiter.limit("30/minute")
async def create_address(request: Request, body: AddressIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    existing = (await db.execute(select(Address).where(Address.user_id == user.id))).scalars().all()
    if len(existing) >= MAX_ADDRESSES:
        raise HTTPException(status_code=409, detail=f"At most {MAX_ADDRESSES} addresses. Remove one first.")
    try:
        postal = _clean_postal(body.country, body.postal_code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    make_default = body.is_default or not existing
    if make_default:
        await db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
    addr = Address(user_id=user.id, **{**body.model_dump(), "postal_code": postal, "is_default": make_default})
    db.add(addr)
    await db.commit()
    await db.refresh(addr)
    return _address_out(addr)


async def _own_address(db: AsyncSession, user: User, address_id: int) -> Address:
    addr = (await db.execute(select(Address).where(Address.id == address_id, Address.user_id == user.id))).scalar_one_or_none()
    if not addr:
        raise HTTPException(status_code=404, detail="Address not found")
    return addr


@router.put("/addresses/{address_id}")
@limiter.limit("30/minute")
async def update_address(request: Request, address_id: int, body: AddressIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    addr = await _own_address(db, user, address_id)
    try:
        postal = _clean_postal(body.country, body.postal_code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if body.is_default:
        await db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
    for key, value in {**body.model_dump(), "postal_code": postal}.items():
        setattr(addr, key, value)
    await db.commit()
    return _address_out(addr)


@router.post("/addresses/{address_id}/default")
async def make_default_address(address_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    addr = await _own_address(db, user, address_id)
    await db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
    addr.is_default = True
    await db.commit()
    return _address_out(addr)


@router.delete("/addresses/{address_id}", status_code=204)
async def delete_address(address_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    addr = await _own_address(db, user, address_id)
    was_default = addr.is_default
    await db.delete(addr)
    await db.commit()
    if was_default:
        nxt = (await db.execute(select(Address).where(Address.user_id == user.id).order_by(Address.id).limit(1))).scalar_one_or_none()
        if nxt:
            nxt.is_default = True
            await db.commit()


# ─── the owner's fallback probe locations (postcodes only) ─────────────────────────────────────────
MAX_PROBES = 20


class ProbeIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    country: str = Field(..., min_length=2, max_length=2)
    postcode: str = Field(..., min_length=2, max_length=16)
    city: Optional[str] = Field(None, max_length=100)
    use_for: str = Field("amazon", pattern=r"^(all|[a-z]+(,[a-z]+)*)$", max_length=40)

    @field_validator("country")
    @classmethod
    def _country(cls, v: str) -> str:
        if not _COUNTRY_RE.match(v):
            raise ValueError("Use the two-letter country code, for example IN or US.")
        return v.upper()


def _probe_out(p: ProbeLocation) -> dict:
    return {c: getattr(p, c) for c in ("id", "label", "country", "postcode", "city", "use_for")}


async def _mirror_probes(db: AsyncSession) -> None:
    """Writes every probe location to data/probe_locations.json so the scraper reads them without a database."""
    from app.services import market_views as mv
    rows = (await db.execute(select(ProbeLocation).order_by(ProbeLocation.id))).scalars().all()
    mv.save_probe_locations([_probe_out(r) for r in rows])


@router.get("/probe-locations")
async def list_probe_locations(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ProbeLocation).where(ProbeLocation.user_id == user.id).order_by(ProbeLocation.id))).scalars().all()
    return {"probe_locations": [_probe_out(r) for r in rows],
            "note": "Used only when a store ships just inside its own country and your default address is elsewhere. Postcodes only; no street address is stored."}


@router.post("/probe-locations", status_code=201)
@limiter.limit("30/minute")
async def create_probe_location(request: Request, body: ProbeIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    count = len((await db.execute(select(ProbeLocation.id).where(ProbeLocation.user_id == user.id))).scalars().all())
    if count >= MAX_PROBES:
        raise HTTPException(status_code=409, detail=f"At most {MAX_PROBES} probe locations.")
    try:
        postcode = _clean_postal(body.country, body.postcode)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    row = ProbeLocation(user_id=user.id, **{**body.model_dump(), "postcode": postcode})
    db.add(row)
    await db.commit()
    await db.refresh(row)
    await _mirror_probes(db)
    return _probe_out(row)


@router.delete("/probe-locations/{probe_id}", status_code=204)
async def delete_probe_location(probe_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(ProbeLocation).where(ProbeLocation.id == probe_id, ProbeLocation.user_id == user.id))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Probe location not found")
    await db.delete(row)
    await db.commit()
    await _mirror_probes(db)


# ─── shipping profiles ─────────────────────────────────────────────────────────────────────────
class ProfileIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    kind: str = Field("forwarder", pattern="^(forwarder|courier|other)$")
    rates_url: Optional[str] = Field(None, max_length=500)
    ship_from_country: Optional[str] = Field(None, min_length=2, max_length=2)
    ship_to_country: Optional[str] = Field(None, min_length=2, max_length=2)
    currency: str = Field("USD", min_length=3, max_length=10)
    fee_flat: Optional[float] = Field(None, ge=0, le=100000)
    fee_per_kg: Optional[float] = Field(None, ge=0, le=100000)
    fee_percent_of_price: Optional[float] = Field(None, ge=0, le=300)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("rates_url")
    @classmethod
    def _https(cls, v: Optional[str]) -> Optional[str]:
        if v and not re.match(r"^https://[^\s]+$", v.strip()):
            raise ValueError("The rates page must be an https address.")
        return v.strip() if v else v

    @field_validator("ship_from_country", "ship_to_country")
    @classmethod
    def _cc(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if not _COUNTRY_RE.match(v):
            raise ValueError("Use the two-letter country code.")
        return v.upper()

    @field_validator("currency")
    @classmethod
    def _cur(cls, v: str) -> str:
        return v.upper().strip()


def _profile_out(p: ShippingProfile) -> dict:
    return {c: getattr(p, c) for c in ("id", "name", "kind", "rates_url", "ship_from_country", "ship_to_country", "currency", "fee_flat", "fee_per_kg", "fee_percent_of_price", "notes")}


@router.get("/shipping/profiles")
async def list_profiles(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ShippingProfile).where(ShippingProfile.user_id == user.id).order_by(ShippingProfile.id))).scalars().all()
    return {"profiles": [_profile_out(p) for p in rows]}


@router.post("/shipping/profiles", status_code=201)
@limiter.limit("30/minute")
async def create_profile(request: Request, body: ProfileIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    count = len((await db.execute(select(ShippingProfile.id).where(ShippingProfile.user_id == user.id))).scalars().all())
    if count >= MAX_PROFILES:
        raise HTTPException(status_code=409, detail=f"At most {MAX_PROFILES} shipping profiles.")
    profile = ShippingProfile(user_id=user.id, **body.model_dump())
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return _profile_out(profile)


async def _own_profile(db: AsyncSession, user: User, profile_id: int) -> ShippingProfile:
    p = (await db.execute(select(ShippingProfile).where(ShippingProfile.id == profile_id, ShippingProfile.user_id == user.id))).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="Shipping profile not found")
    return p


@router.put("/shipping/profiles/{profile_id}")
@limiter.limit("30/minute")
async def update_profile(request: Request, profile_id: int, body: ProfileIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _own_profile(db, user, profile_id)
    for key, value in body.model_dump().items():
        setattr(p, key, value)
    await db.commit()
    return _profile_out(p)


@router.delete("/shipping/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _own_profile(db, user, profile_id)
    await db.delete(p)
    await db.commit()


# ─── cost of getting a tracked product to an address ───────────────────────────────────────────
def forwarder_fee(profile: ShippingProfile, price: float, price_currency: str, weight_kg: Optional[float]) -> dict:
    """The fee from the figures the user entered. A part that needs data that was not given (a per-kg rate without a weight, a currency with no
    exchange rate) makes `total` None and says which part is missing; nothing is filled in."""
    parts = []
    missing = []
    total = 0.0
    if profile.fee_flat:
        parts.append({"what": "flat fee", "amount": profile.fee_flat})
        total += profile.fee_flat
    if profile.fee_percent_of_price:
        base = convert_currency(price, price_currency, profile.currency)
        if base is None:
            missing.append(f"no exchange rate from {price_currency} to {profile.currency}")
        else:
            amount = round(base * profile.fee_percent_of_price / 100, 2)
            parts.append({"what": f"{profile.fee_percent_of_price:g}% of the price", "amount": amount})
            total += amount
    if profile.fee_per_kg:
        if not weight_kg:
            missing.append("enter the item's weight (kg) to include the per-kg rate")
        else:
            amount = round(profile.fee_per_kg * weight_kg, 2)
            parts.append({"what": f"{weight_kg:g} kg at {profile.fee_per_kg:g} per kg", "amount": amount})
            total += amount
    if not parts and not missing:
        missing.append("this profile has no fees entered")
    return {"currency": profile.currency, "parts": parts, "total": None if missing else round(total, 2), "missing": missing}


@router.get("/shipping/landed")
@limiter.limit("60/minute")
async def landed_cost(
    request: Request,
    product_id: int,
    address_id: Optional[int] = None,
    weight_kg: Optional[float] = Query(None, gt=0, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """For each store listing of the product: its price, the store's shipping when its page stated it, and for each of the user's shipping profiles that applies
    (the store is in the profile's ship-from country, the address in its ship-to country) the user-entered fee. Totals are in the listing's currency when the
    profile's fee can be converted to it; the parts are always listed so nothing is hidden."""
    product = (await db.execute(select(Product).options(selectinload(Product.listings)).where(Product.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    address = await _own_address(db, user, address_id) if address_id else (
        await db.execute(select(Address).where(Address.user_id == user.id, Address.is_default.is_(True)))).scalar_one_or_none()
    profiles = (await db.execute(select(ShippingProfile).where(ShippingProfile.user_id == user.id))).scalars().all()
    # The weight comes from what the stores publish (services/weight.py). The query parameter is an optional override only.
    weight = dict(await weight_svc.stored_weight(db, product_id))
    if weight_kg:
        weight.update({"weight_kg": weight_kg, "weight_kind": "override", "source": "your override", "status": "override", "reason": None})
    weight_kg = weight.get("weight_kg")

    from app.models.store import Store
    stores = {s.id: s for s in (await db.execute(select(Store).where(Store.id.in_([l.store_id for l in product.listings])))).scalars().all()}

    rows = []
    stale_ids: List[int] = []
    for l in product.listings:
        if not l.current_price or l.current_price <= 0 or l.price_source == "THIRD_PARTY_READER":
            continue      # a price only a third-party reader reported is not a figure to build a total on
        # A search-card price (how most Amazon / Flipkart rows were read) is shown with its totals, labelled unverified, and sorted after the verified rows.
        unverified = l.price_source == "SEARCH_CARD"
        store = stores.get(l.store_id)
        from app.services.store_country import store_country_code
        store_country = store_country_code(store.domain if store else None, (store.country.value if store and getattr(store.country, "value", None) else str(store.country) if store else None)) or ""
        # What the store itself quotes for this address (read automatically from its storefront cart) beats a figure its page stated for nobody in particular.
        ship_cost, ship_basis = l.shipping_cost, "stated on the store's page"
        facts = sd.facts_for(l, address.country, address.postal_code) if address else None
        if facts and not facts.get("unavailable") and facts.get("delivery_cost") is not None:
            f_cur, l_cur = (facts.get("currency") or l.currency or "USD").upper(), (l.currency or "USD").upper()
            converted = facts["delivery_cost"] if f_cur == l_cur else convert_currency(facts["delivery_cost"], f_cur, l_cur)
            if converted is not None:
                ship_cost, ship_basis = round(converted, 2), "the store's own shipping quote for this address"
        if address and not sd.is_fresh(l, address.country, address.postal_code) and l.in_stock is not False:
            stale_ids.append(l.id)
        base = {"listing_id": l.id, "store_name": store.name if store else "Store", "store_country": store_country or None, "url": l.url,
                "price": l.current_price, "currency": l.currency, "in_stock": l.in_stock, "store_shipping": ship_cost, "shipping_basis": ship_basis if ship_cost is not None else None,
                "condition": l.condition, "condition_grade": l.condition_grade,
                "store_shipping_stated": ship_cost is not None, "ships_to_address": False if (facts and facts.get("ships_to_country") is False) else getattr(l, "ships_to_postal", None),
                "price_unverified": unverified, "ships_to_location": getattr(l, "ships_to_location", None), "location_used": getattr(l, "location_used", None),
                "owner_browser_needed": bool(facts and facts.get("status") == "needs_owner_browser")}
        direct_total = l.current_price + ship_cost if ship_cost is not None else None
        rows.append({**base, "route": "direct from the store", "profile": None, "fee": None,
                     "total": round(direct_total, 2) if direct_total is not None else None,
                     "total_missing": [] if direct_total is not None else ["the store's page does not state its shipping"],
                     "note": (f"Shipping: {ship_basis}." if ship_cost is not None else "The store does not state a shipping price we can read for this address, so the total is unknown.")
                     + (" Whether the store delivers to this address is not known unless its page said so." if address else "")
                     + (" The price comes from a search result, not the product page: treat it as unverified." if unverified else "")})
        if address and store_country and store_country != address.country and l.in_stock is not False:
            from app.services.landed_estimate import estimate_international
            for est in estimate_international(
                price=l.current_price, price_currency=l.currency or "USD", store_shipping=ship_cost, title=product.title,
                category=product.category, destination_country=address.country, weight_kg=weight_kg,
            ):
                rows.append({**base, "route": est["route"], "profile": None, "fee": None, "currency": est["currency"], "price": est["components"][0]["amount"],
                             "store_shipping": next((c["amount"] for c in est["components"] if c["what"] == "store shipping"), None),
                             "store_shipping_stated": ship_cost is not None, "estimated": True, "components": est["components"], "total": est["total"], "total_partial": bool(est["total_missing"]),
                             "native_price": l.current_price, "native_currency": l.currency or "USD",
                             "total_missing": est["total_missing"],
                             "note": f"ESTIMATE ({est['source']}): standard-rate assumptions for {('a ~%g kg parcel' % est['weight_kg']) if est['weight_kg'] else 'a parcel whose weight no store states (fees needing it are not stated)'}; real courier quotes, duties and taxes can differ. Edit the assumptions in shipping_rates.json."})
        for p in profiles:
            if p.ship_from_country and (not store_country or p.ship_from_country != store_country):
                continue        # the store's country is unknown or differs: this forwarder's pick-up country is not proven to apply
            if p.ship_to_country and (not address or p.ship_to_country != address.country):
                continue        # no delivery address chosen (or another country): its delivery country is not proven to apply
            fee = forwarder_fee(p, l.current_price, l.currency or "USD", weight_kg)
            total = None
            total_missing = list(fee["missing"])
            if ship_cost is None:
                total_missing.append("the store's own shipping to the forwarder is not stated on its page")
            if fee["total"] is not None and ship_cost is not None:
                fee_in_listing = convert_currency(fee["total"], p.currency, l.currency or "USD")
                if fee_in_listing is not None:
                    total = round(l.current_price + ship_cost + fee_in_listing, 2)
                else:
                    total_missing.append(f"no exchange rate from {p.currency} to {l.currency or 'USD'}")
            rows.append({**base, "route": f"via {p.name}", "profile": {"id": p.id, "name": p.name, "kind": p.kind, "rates_url": p.rates_url}, "fee": fee, "total": total, "total_missing": total_missing,
                         "note": "Fee is YOUR entry from the service's published rates; PriceHound did not look it up."})
    def _sort_key(r: dict):
        # Totals are in each listing's own currency: compare them in USD (a total with no exchange rate sorts with the unknown ones).
        in_usd = convert_currency(r["total"], r["currency"] or "USD", "USD") if r["total"] is not None else None
        return (bool(r.get("price_unverified")), in_usd is None, in_usd if in_usd is not None else 0)

    rows.sort(key=_sort_key)
    refreshing = False

    # ── the three-fee view (services/landed_routes.py) ─────────────────────────────────────────────────────────────────────────────
    cards = rate_cards.load_cards("forwarders")
    probes = []
    if not address:
        probes = (await db.execute(select(ProbeLocation).where(ProbeLocation.user_id == user.id).order_by(ProbeLocation.id))).scalars().all()
    dest = {"country": address.country, "postal": address.postal_code, "key": dest_key(address.country, address.postal_code)} if address else None
    dest_geo = None
    if address:
        try:
            import asyncio as _a
            dest_geo = await _a.wait_for(geo.lookup_postcode(address.country, address.postal_code), 6)
        except Exception:
            dest_geo = {"found": False, "reason": "postcode lookup timed out"}
    province = (address.state if address and address.state else None) or ((dest_geo or {}).get("state") if (dest_geo or {}).get("found") else None)
    from app.services.landed_estimate import COUNTRY_CURRENCY
    from app.services.store_country import store_country_code as _scc
    dest_cur = COUNTRY_CURRENCY.get(address.country) if address else None
    entries = []
    saved = await dq.load_quotes(db, [l.id for l in product.listings])
    probe_groups: dict = {}
    need_quotes = weight_svc.is_stale(weight) and weight.get("status") != "override"
    for l in product.listings:
        if not l.current_price or l.current_price <= 0 or l.price_source == "THIRD_PARTY_READER":
            continue
        st = stores.get(l.store_id)
        cc = _scc(st.domain if st else None, (st.country.value if st and getattr(st.country, "value", None) else str(st.country) if st else None)) or ""
        where = None
        if address:
            where = (address.country, address.postal_code)
            location_used = {"kind": "saved_address", "label": address.label, "country": address.country, "postcode": address.postal_code}
        else:
            probe = next((p for p in probes if p.country == cc), None)
            if probe:
                where = (probe.country, probe.postcode)
                location_used = {"kind": "fallback_probe", "label": probe.label, "country": probe.country, "postcode": probe.postcode,
                                 "note": "no delivery address is saved: this store was read for the owner's fallback location in its own country"}
                probe_groups.setdefault(where, []).append(l.id)
            else:
                location_used = {"kind": "none", "note": f"no delivery address saved and no fallback probe location configured for {cc or 'this store'}"}
        direct_q = None
        if where:
            facts = sd.facts_for(l, where[0], where[1])
            if facts and not facts.get("unavailable") and (facts.get("delivery_cost") is not None or facts.get("ships_to_country") is False or facts.get("status")):
                direct_q = (dq.quote_from_cart_facts(facts, "store_to_dest", "Shopify cart", where[0], where[1]) if facts.get("source") == "store cart"
                            else dq.quote_from_amazon_facts(facts, "store_to_dest", where[0], where[1]))
                direct_q["observed_at"] = facts.get("observed_at") or direct_q["observed_at"]
            if direct_q is None:
                direct_q = dq.find(saved.get(l.id, {}).get(dest_key(*where)), "store_to_dest")
            if direct_q is None or (direct_q["amount"] is None and direct_q["ships"] is not False):
                page = dq.quote_page_stated(l, "store_to_dest", where[0], where[1])
                if page["amount"] is not None:
                    direct_q = page
        if address and cc and cc != address.country and l.in_stock is not False:
            for card in cards:
                wh = rate_cards.warehouse_in(card, cc)
                if wh and not dq.is_fresh(dq.find(saved.get(l.id, {}).get(dest_key(cc, str(wh.get("postcode") or ""))), "store_to_forwarder")):
                    need_quotes = True
        entries.append({"sp": l, "store_name": st.name if st else "Store", "store_country": cc, "direct_quote": direct_q, "quotes": saved.get(l.id, {}), "location_used": location_used})
    if address and (stale_ids or need_quotes):
        import asyncio as _asyncio
        loop = _asyncio.get_running_loop()
        if stale_ids:
            loop.create_task(sd.refresh_listings(sorted(set(stale_ids)), address.country, address.postal_code, province))
        loop.create_task(dq.refresh_quotes(product_id, address.country, address.postal_code, province))
        refreshing = True
    for (pc, pp), ids in probe_groups.items():
        import asyncio as _asyncio
        stale = [i for i in ids if not any(sd.is_fresh(l, pc, pp) for l in product.listings if l.id == i)]
        if stale:
            _asyncio.get_running_loop().create_task(sd.refresh_listings(stale, pc, pp, None))
            refreshing = True
    if entries:
        built = landed_routes.build_store_rows(listings=entries, title=product.title, category=product.category, dest=dest, dest_cur=dest_cur or "USD", weight=weight,
                                               cards=cards, profiles=profiles, refreshing=refreshing)
    else:
        built = {"stores": [], "summary": {"currency": dest_cur or "USD", "cheapest": None, "local_best": None, "text": "No priced listing yet."}}
    from app.services import currency as _cur
    return {
        "refreshing": refreshing,
        "product_id": product_id,
        "address": _address_out(address) if address else None,
        "destination": ({**dest, "geo": dest_geo} if dest else None),
        "location": {"kind": "saved_address" if address else ("fallback_probe" if probe_groups else "none"),
                     "note": None if address else "No delivery address is saved. Availability and shipping were read for the owner's fallback probe location in each store's own country (shown per store); these are not landed costs for you."},
        "currency": dest_cur,
        "weight_kg": weight_kg,
        "weight": weight,
        "stores": built["stores"],
        "summary": built["summary"],
        "rate_cards": [rate_cards.card_label(c) for c in cards],
        "fx": {"source": "open.er-api.com with Frankfurter (ECB) as backup, via services/currency.py", "live": bool(getattr(_cur, "_FX_IS_LIVE", False))},
        "options": rows,
        "profiles": [_profile_out(p) for p in profiles],
        "disclaimer": "Direct and forwarder rows use only figures a store page stated and figures you entered. Rows marked ESTIMATE add a courier or forwarder fee, customs duty and IGST from a built-in rate table (editable in shipping_rates.json); real quotes and taxes can differ. Delivery dates are never estimated. Every figure in the three-fee table carries its basis and date; a part that could not be read is shown as not stated with the reason, and a total with such a part is marked incomplete.",
    }
