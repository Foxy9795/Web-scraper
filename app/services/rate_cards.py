"""Editable rate cards: published forwarder / courier price tables kept as plain JSON the owner maintains.

Files: <data>/rate_cards/forwarders/<slug>.json and <data>/rate_cards/couriers/<slug>.json
    {"name": "Example Forwarder", "source_url": "https://...", "captured_at": "2026-10-01" | null, "currency": "USD",
     "warehouses": [{"country": "US", "postcode": "97201"}],
     "fees": {"handling": 3.0, "consolidation": 5.0, "storage_free_days": 30, "membership": 0},
     "services": [{"name": "Economy", "to_countries": ["IN"], "from_countries": ["US"], "weight_breaks_kg": [0.5, 1, 2, 5],
                   "prices": [18, 25, 38, 80], "currency": "USD", "dim_divisor": 5000, "fuel_pct": 10, "extra_per_kg": null,
                   "min_days": 7, "max_days": 14}]}
`weight_breaks_kg` are the UPPER bounds of the weight bands and `prices` the price of each band (same length). A parcel heavier than the last band has no price
unless `extra_per_kg` is set (then price = last band + extra_per_kg x the kilograms above it). Fees are in the card's `currency`.

Honesty rules, enforced here:
  * `captured_at` null means "an unverified example the owner must edit": the card is returned with `unverified_example: true` and the page says so; it is never shown as a real quote.
  * A card older than 90 days is still used but flagged `stale` and logged as a warning.
  * A weight outside the table, a destination the card does not serve or a missing fee gives NOT_STATED with the reason, never a number.
The examples shipped with PriceHound (services/rate_card_examples/) are copied into the data folder on first use, only when that folder has no cards yet.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("pricehound.rate_cards")

STALE_DAYS = 90
KINDS = ("forwarders", "couriers")
_warned: set = set()


def cards_root() -> Path:
    from app.core.config import settings
    return Path(settings.data_path("rate_cards", ".keep")).parent


def seed_examples() -> None:
    """Copy the shipped EXAMPLE cards into the data folder when it has no cards at all."""
    root = cards_root()
    if any(root.glob("*/*.json")):
        return
    src = Path(__file__).parent / "rate_card_examples"
    for kind in KINDS:
        (root / kind).mkdir(parents=True, exist_ok=True)
        for f in (src / kind).glob("*.json"):
            target = root / kind / f.name
            if not target.exists():
                shutil.copyfile(f, target)


def _age_days(captured_at: Any) -> Optional[int]:
    if not captured_at:
        return None
    try:
        d = datetime.fromisoformat(str(captured_at)[:19]).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return max(0, (datetime.now(timezone.utc) - d).days)


def _clean(card: Dict[str, Any], kind: str, slug: str) -> Optional[Dict[str, Any]]:
    if not isinstance(card, dict) or not card.get("name"):
        return None
    cap = card.get("captured_at") or None
    age = _age_days(cap)
    out = dict(card)
    out.update({"slug": slug, "kind": kind.rstrip("s"), "captured_at": cap, "age_days": age,
                "unverified_example": cap is None, "stale": age is not None and age > STALE_DAYS,
                "currency": str(card.get("currency") or "USD").upper(),
                "warehouses": [w for w in (card.get("warehouses") or []) if isinstance(w, dict) and w.get("country")],
                "fees": card.get("fees") if isinstance(card.get("fees"), dict) else {},
                "services": [s for s in (card.get("services") or []) if isinstance(s, dict)]})
    if out["stale"] and (kind, slug) not in _warned:
        _warned.add((kind, slug))
        logger.warning("rate card %s/%s was captured %s days ago (over %d): check %s and update it", kind, slug, age, STALE_DAYS, card.get("source_url") or "its source")
    if cap is None and (kind, slug, "ex") not in _warned:
        _warned.add((kind, slug, "ex"))
        logger.warning("rate card %s/%s has no captured_at: it is an unverified example and is shown as such", kind, slug)
    return out


def load_cards(kind: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every card (`kind` = "forwarders" | "couriers" | None for both). A file that is not valid JSON is skipped with a warning."""
    seed_examples()
    root = cards_root()
    cards: List[Dict[str, Any]] = []
    for k in ([kind] if kind else KINDS):
        for f in sorted((root / k).glob("*.json")):
            try:
                card = _clean(json.loads(f.read_text(encoding="utf-8")), k, f.stem)
            except (OSError, ValueError) as exc:
                logger.warning("rate card %s could not be read (%s)", f, exc)
                continue
            if card:
                cards.append(card)
    return cards


def card_label(card: Dict[str, Any]) -> Dict[str, Any]:
    """The part of the card the answer carries: who, where it came from, when, and whether it is only an example."""
    return {"slug": card["slug"], "name": card["name"], "kind": card["kind"], "source_url": card.get("source_url"), "captured_at": card.get("captured_at"),
            "unverified_example": card["unverified_example"], "stale": card["stale"], "age_days": card["age_days"]}


def warehouse_in(card: Dict[str, Any], country: str) -> Optional[Dict[str, Any]]:
    return next((w for w in card["warehouses"] if str(w.get("country", "")).upper() == (country or "").upper()), None)


def service_price(service: Dict[str, Any], chargeable_kg: Optional[float], to_country: str, from_country: Optional[str] = None) -> Dict[str, Any]:
    """{amount, currency, parts, reason}: the card price of one service for one chargeable weight. amount None + reason when the table cannot answer."""
    cur = str(service.get("currency") or "").upper() or None
    to = [str(c).upper() for c in (service.get("to_countries") or [])]
    frm = [str(c).upper() for c in (service.get("from_countries") or [])]
    if to and to_country.upper() not in to:
        return {"amount": None, "currency": cur, "reason": f"{service.get('name')} does not list {to_country.upper()} as a destination"}
    if frm and from_country and from_country.upper() not in frm:
        return {"amount": None, "currency": cur, "reason": f"{service.get('name')} does not ship from {from_country.upper()}"}
    breaks, prices = service.get("weight_breaks_kg") or [], service.get("prices") or []
    if not breaks or len(breaks) != len(prices):
        return {"amount": None, "currency": cur, "reason": f"{service.get('name')} has no usable weight table (breaks and prices must be the same length)"}
    if not chargeable_kg or chargeable_kg <= 0:
        return {"amount": None, "currency": cur, "reason": "the parcel weight is not known"}
    price: Optional[float] = None
    for upper, p in zip(breaks, prices):
        if chargeable_kg <= float(upper):
            price = float(p)
            break
    if price is None:
        extra = service.get("extra_per_kg")
        if extra:
            price = float(prices[-1]) + float(extra) * (chargeable_kg - float(breaks[-1]))
        else:
            return {"amount": None, "currency": cur, "reason": f"{chargeable_kg:g} kg is above the card's last weight band ({breaks[-1]} kg)"}
    parts = [{"what": f"{service.get('name')} for {chargeable_kg:g} kg", "amount": round(price, 2)}]
    fuel = service.get("fuel_pct")
    if fuel:
        fuel_amt = round(price * float(fuel) / 100, 2)
        parts.append({"what": f"fuel surcharge {float(fuel):g}%", "amount": fuel_amt})
        price += fuel_amt
    return {"amount": round(price, 2), "currency": cur, "parts": parts, "reason": None}


def forwarder_fee_from_card(card: Dict[str, Any]) -> Dict[str, Any]:
    """The forwarder's own fee for ONE parcel from the card: its handling fee. Consolidation (merging several parcels), storage and membership are listed in `info`
    but not charged to a single parcel; a card with no handling figure gives amount None and the reason."""
    fees = card.get("fees") or {}
    info = {k: fees.get(k) for k in ("consolidation", "storage_free_days", "membership") if fees.get(k) is not None}
    handling = fees.get("handling")
    if handling is None:
        return {"amount": None, "currency": card["currency"], "reason": f"{card['name']}'s card has no handling fee entered", "info": info}
    return {"amount": round(float(handling), 2), "currency": card["currency"], "reason": None, "info": info,
            "parts": [{"what": "handling per package", "amount": round(float(handling), 2)}]}


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-") or "card"
