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
from app.models.product import Product
from app.models.user import User
from app.services.currency import convert_currency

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

    from app.models.store import Store
    stores = {s.id: s for s in (await db.execute(select(Store).where(Store.id.in_([l.store_id for l in product.listings])))).scalars().all()}

    rows = []
    for l in product.listings:
        if not l.current_price or l.current_price <= 0:
            continue
        store = stores.get(l.store_id)
        from app.services.store_country import store_country_code
        store_country = store_country_code(store.domain if store else None, (store.country.value if store and getattr(store.country, "value", None) else str(store.country) if store else None)) or ""
        base = {"listing_id": l.id, "store_name": store.name if store else "Store", "store_country": store_country or None, "url": l.url,
                "price": l.current_price, "currency": l.currency, "in_stock": l.in_stock, "store_shipping": l.shipping_cost,
                "condition": l.condition, "condition_grade": l.condition_grade,
                "store_shipping_stated": l.shipping_cost is not None, "ships_to_address": getattr(l, "ships_to_postal", None)}
        direct_total = l.current_price + l.shipping_cost if l.shipping_cost is not None else None
        rows.append({**base, "route": "direct from the store", "profile": None, "fee": None,
                     "total": round(direct_total, 2) if direct_total is not None else None,
                     "total_missing": [] if direct_total is not None else ["the store's page does not state its shipping"],
                     "note": ("Shipping stated by the store." if l.shipping_cost is not None else "The store's page does not state shipping, so the total is unknown.")
                     + (" Whether the store delivers to this address is not known unless its page said so." if address else "")})
        if address and store_country and store_country != address.country and l.in_stock is not False:
            from app.services.landed_estimate import estimate_international
            for est in estimate_international(
                price=l.current_price, price_currency=l.currency or "USD", store_shipping=l.shipping_cost, title=product.title,
                category=product.category, destination_country=address.country, weight_kg=weight_kg,
            ):
                rows.append({**base, "route": est["route"], "profile": None, "fee": None, "currency": est["currency"], "price": est["components"][0]["amount"],
                             "store_shipping": next((c["amount"] for c in est["components"] if c["what"] == "store shipping"), None),
                             "store_shipping_stated": l.shipping_cost is not None, "estimated": True, "components": est["components"], "total": est["total"], "total_partial": bool(est["total_missing"]),
                             "native_price": l.current_price, "native_currency": l.currency or "USD",
                             "total_missing": est["total_missing"],
                             "note": f"ESTIMATE ({est['source']}): standard-rate assumptions for a ~{est['weight_kg']:g} kg parcel; real courier quotes, duties and taxes can differ. Edit the assumptions in shipping_rates.json."})
        for p in profiles:
            if p.ship_from_country and (not store_country or p.ship_from_country != store_country):
                continue        # the store's country is unknown or differs: this forwarder's pick-up country is not proven to apply
            if p.ship_to_country and (not address or p.ship_to_country != address.country):
                continue        # no delivery address chosen (or another country): its delivery country is not proven to apply
            fee = forwarder_fee(p, l.current_price, l.currency or "USD", weight_kg)
            total = None
            total_missing = list(fee["missing"])
            if l.shipping_cost is None:
                total_missing.append("the store's own shipping to the forwarder is not stated on its page")
            if fee["total"] is not None and l.shipping_cost is not None:
                fee_in_listing = convert_currency(fee["total"], p.currency, l.currency or "USD")
                if fee_in_listing is not None:
                    total = round(l.current_price + l.shipping_cost + fee_in_listing, 2)
                else:
                    total_missing.append(f"no exchange rate from {p.currency} to {l.currency or 'USD'}")
            rows.append({**base, "route": f"via {p.name}", "profile": {"id": p.id, "name": p.name, "kind": p.kind, "rates_url": p.rates_url}, "fee": fee, "total": total, "total_missing": total_missing,
                         "note": "Fee is YOUR entry from the service's published rates; PriceHound did not look it up."})
    def _sort_key(r: dict):
        # Totals are in each listing's own currency: compare them in USD (a total with no exchange rate sorts with the unknown ones).
        in_usd = convert_currency(r["total"], r["currency"] or "USD", "USD") if r["total"] is not None else None
        return (in_usd is None, in_usd if in_usd is not None else 0)

    rows.sort(key=_sort_key)
    return {
        "product_id": product_id,
        "address": _address_out(address) if address else None,
        "weight_kg": weight_kg,
        "options": rows,
        "profiles": [_profile_out(p) for p in profiles],
        "disclaimer": "Direct and forwarder rows use only figures a store page stated and figures you entered. Rows marked ESTIMATE add a courier or forwarder fee, customs duty and IGST from a built-in rate table (editable in shipping_rates.json); real quotes and taxes can differ. Delivery dates are never estimated.",
    }
