"""ESTIMATED cost of getting a product bought in one country delivered to another (built for India as the destination).

Everything here is an ESTIMATE from a built-in table and says so in every row: no public API gives free courier quotes or customs duties, so the figures are
standard published-rate assumptions that you can override by putting your own numbers in `shipping_rates.json` in the data folder:
    {"courier": {"base_usd": 35, "per_kg_usd": 12}, "forwarder": {"base_usd": 15, "per_kg_usd": 8}, "duty": {"phone": 20, "computing": 0, "default": 20},
     "igst_percent": 18, "sws_percent_of_bcd": 10, "baggage_allowance_inr": 50000, "baggage_rate_percent": 38.5}
Exchange rates come from the live currency API (`services/currency.py`). A paid quote API (Shippo, EasyPost) or a duty API (Zonos, Avalara) can replace
`estimate_international` later; the result carries `source` so the page can say which one produced it.

The estimate never enters price history, charts or the "lowest price": it is shown only in the delivery & total cost table, labelled "estimate".
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.currency import convert_currency

DEFAULTS: Dict[str, Any] = {
    "courier": {"base_usd": 35.0, "per_kg_usd": 12.0},        # express door-to-door
    "forwarder": {"base_usd": 15.0, "per_kg_usd": 8.0},       # economy via a package forwarder
    "duty": {"phone": 20.0, "computing": 0.0},   # basic customs duty (BCD) percent by kind of goods; add "default" to cover other goods (none is assumed)
    "igst_percent": 18.0,
    "sws_percent_of_bcd": 10.0,
    "baggage_allowance_inr": 50000.0,
    "baggage_rate_percent": 38.5,
}

COUNTRY_CURRENCY = {"IN": "INR", "US": "USD", "GB": "GBP", "CA": "CAD", "AU": "AUD", "NZ": "NZD", "DE": "EUR", "FR": "EUR", "IT": "EUR", "ES": "EUR", "NL": "EUR",
                    "IE": "EUR", "JP": "JPY", "SG": "SGD", "AE": "AED"}

# Customs class of the goods from the title (for the duty table only). It says nothing about weight: weight comes from services/weight.py (what the stores publish).
_KIND_RULES = (
    (r"\b(?:iphone|smartphone|phone|galaxy\s+s\d|pixel)\b", "phone"),
    (r"\b(?:laptop|notebook|macbook|chromebook)\b", "computing"),
    (r"\b(?:graphics\s+card|geforce|radeon|rtx|gpu)\b", "computing"),
    (r"\b(?:ryzen|core\s+i\d|processor|cpu)\b", "computing"),
)


def _rates() -> Dict[str, Any]:
    rates = json.loads(json.dumps(DEFAULTS))
    try:
        custom = json.loads(Path(settings.data_path("shipping_rates.json")).read_text(encoding="utf-8"))
        for k, v in custom.items():
            if isinstance(v, dict) and isinstance(rates.get(k), dict):
                rates[k].update(v)
            else:
                rates[k] = v
    except FileNotFoundError:
        pass
    except Exception as exc:      # a malformed file must not go unnoticed: the built-in numbers are used and the log says why
        import logging
        logging.getLogger("pricehound.landed_estimate").warning("shipping_rates.json could not be read (%s): using the built-in estimate table", exc)
    return rates


def goods_kind(title: str, category: Optional[str] = None) -> Optional[str]:
    """Customs class ("phone" | "computing") recognised in the title, or None when it is not recognised (then no duty rate is assumed)."""
    text = f"{title or ''} {category or ''}".lower()
    for pattern, kind in _KIND_RULES:
        if re.search(pattern, text):
            return kind
    return None


def duty_rate_percent(kind: Optional[str]) -> Optional[float]:
    """Basic customs duty percent for a class from the editable table; None when the class is unknown and the table has no explicit `default`."""
    table = _rates()["duty"]
    return table.get(kind) if kind and kind in table else table.get("default")


def _to(amount: Optional[float], src: str, dst: str) -> Optional[float]:
    if amount is None:
        return None
    return convert_currency(amount, src, dst)


def estimate_international(
    *, price: float, price_currency: str, store_shipping: Optional[float], title: str, category: Optional[str],
    destination_country: str, weight_kg: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Two estimated routes to `destination_country` for a store that is in another country: a courier / forwarder, and "someone brings it".
    Each: {route, currency, components[{what, amount, estimated}], total, total_missing[], source}. Only India has duty rules built in."""
    dest_cur = COUNTRY_CURRENCY.get(destination_country)
    if not dest_cur:
        return []
    item = _to(price, price_currency, dest_cur)
    if item is None:
        return []
    kind = goods_kind(title, category)
    kg = weight_kg            # from services/weight.py; None = not stated, and the per-kg fee then says so
    rates = _rates()
    ship_stated = _to(store_shipping, price_currency, dest_cur) if store_shipping is not None else None
    rows: List[Dict[str, Any]] = []

    def courier_fee(kind_: str) -> Optional[float]:
        if not kg:
            return None
        usd = rates[kind_]["base_usd"] + rates[kind_]["per_kg_usd"] * kg
        return convert_currency(usd, "USD", dest_cur)

    def duties(base_value: float) -> Optional[List[Dict[str, Any]]]:
        if destination_country != "IN":
            return None
        bcd_pct = duty_rate_percent(kind)
        if bcd_pct is None:
            return None
        bcd = base_value * bcd_pct / 100
        sws = bcd * rates["sws_percent_of_bcd"] / 100
        igst = (base_value + bcd + sws) * rates["igst_percent"] / 100
        return [
            {"what": f"customs duty ({bcd_pct:g}% + {rates['sws_percent_of_bcd']:g}% surcharge)", "amount": round(bcd + sws, 2), "estimated": True},
            {"what": f"IGST ({rates['igst_percent']:g}%)", "amount": round(igst, 2), "estimated": True},
        ]

    for route, kind_ in (("Courier to {c} (estimate)", "courier"), ("Package forwarder to {c} (estimate)", "forwarder")):
        fee = courier_fee(kind_)
        comps: List[Dict[str, Any]] = [{"what": "item price", "amount": round(item, 2), "estimated": False}]
        missing: List[str] = []
        if ship_stated is not None:
            comps.append({"what": "store shipping", "amount": round(ship_stated, 2), "estimated": False})
        else:
            missing.append("the store's own shipping to the courier is not stated and is not included")
        if fee is None:
            missing.append("the parcel weight is not stated, so the courier / forwarder fee cannot be worked out")
        if fee is not None:
            comps.append({"what": f"{'express courier' if kind_ == 'courier' else 'forwarder'} fee (~{kg:g} kg)", "amount": round(fee, 2), "estimated": True})
        taxable = item + (ship_stated or 0) + (fee or 0)
        d = duties(taxable)
        if d is None:
            missing.append(f"customs rules for {destination_country} are not built in, or the goods class is not recognised")
        else:
            comps.extend(d)
        total = round(sum(c["amount"] for c in comps), 2) if d is not None and fee is not None else None
        rows.append({"route": route.format(c=destination_country), "kind": kind_, "currency": dest_cur, "components": comps, "total": total,
                     "total_missing": missing, "weight_kg": kg, "source": "built-in estimate"})

    # A person carrying it in their baggage: no courier fee; duty only above the baggage allowance, at the flat baggage rate (India).
    if destination_country == "IN":
        allowance = rates["baggage_allowance_inr"]
        over = max(0.0, item - allowance)
        comps = [{"what": "item price", "amount": round(item, 2), "estimated": False}]
        if over > 0:
            comps.append({"what": f"baggage duty ({rates['baggage_rate_percent']:g}% of the value above INR {allowance:,.0f})", "amount": round(over * rates["baggage_rate_percent"] / 100, 2), "estimated": True})
        carried_missing: List[str] = []
        if ship_stated is not None:
            comps.insert(1, {"what": "store shipping", "amount": round(ship_stated, 2), "estimated": False})
        else:
            carried_missing.append("the store's own shipping to the person is not stated and is not included")
        rows.append({"route": "Someone brings it to IN (estimate)", "kind": "carried", "currency": dest_cur, "components": comps,
                     "total": round(sum(c["amount"] for c in comps), 2), "total_missing": carried_missing,
                     "weight_kg": kg, "source": "built-in estimate"})
    return rows
