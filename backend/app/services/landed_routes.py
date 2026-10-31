"""The three-fee landed cost of each store listing, for every route to the user's address.

Routes per store (each with its components in the destination's currency, every one carrying its basis and date):
  local      the store is in the user's own country: item + the store's shipping to the address.
  direct     the store ships straight to the user's PIN/country: item + the store's shipping (its cart quote or what its page states) + import duty (policy table).
  forwarder  store -> a forwarder's warehouse in the store's country -> user:  (1) the store's domestic shipping to the warehouse, (2) the forwarder's own fee,
             (3) the international leg (rate card at the chargeable weight), + import duty.  One route per rate card that has a warehouse in the store's country
             and a service to the destination, plus one per user-entered shipping profile that fits.
A component is one of: an amount (basis STORE_CART_QUOTE | STORE_PAGE_STATED | POLICY_TABLE | RATE_CARD | USER_ENTERED), "not_stated" (with the reason), or "na" (not part
of this route). A route's `total` exists only when every part of it is known (`complete`); otherwise `total_known` is the sum of the parts that are known, `missing`
lists the rest, and nothing is filled in. Routes built on an unverified EXAMPLE rate card are shown but never counted as real quotes (not in the cheapest / local comparisons).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services import delivery_quotes as dq
from app.services import landed_estimate as le
from app.services import rate_cards
from app.services import weight as weight_svc
from app.services.currency import convert_currency
from app.services.geo import dest_key

LEG_LABEL = {"store_to_dest": "Direct shipping", "store_to_forwarder": "Store to forwarder", "forwarder_fee": "Forwarder fee", "intl_leg": "International leg", "duties": "Duties and taxes"}
ROUTE_LEGS = {"local": ("store_to_dest",), "direct": ("store_to_dest", "duties"), "forwarder": ("store_to_forwarder", "forwarder_fee", "intl_leg", "duties")}
SHOWN_LEGS = ("store_to_dest", "store_to_forwarder", "forwarder_fee", "intl_leg", "duties")


def _money(amount: Optional[float], cur: str) -> str:
    return "n/a" if amount is None else f"{cur} {amount:,.2f}"


def comp_from_quote(leg: str, q: Optional[Dict[str, Any]], dest_cur: str, *, default_reason: str = "not read yet") -> Dict[str, Any]:
    """One displayed component from a quote (or None): amount in the destination currency plus the original amount, basis, provider, date."""
    if q is None:
        return {"leg": leg, "state": "not_stated", "amount": None, "amount_native": None, "currency": None, "basis": "NOT_STATED", "provider": None,
                "observed_at": None, "reason": default_reason, "inputs": {}, "min_days": None, "max_days": None, "ships": None}
    base = {"leg": leg, "currency": q["currency"], "basis": q["basis"], "provider": q["provider"], "observed_at": q["observed_at"], "inputs": q.get("inputs") or {},
            "min_days": q.get("min_days"), "max_days": q.get("max_days"), "ships": q.get("ships"), "amount_native": q["amount"]}
    if q["ships"] is False:
        return {**base, "state": "blocked", "amount": None, "reason": q["inputs"].get("reason") or "the store does not ship there"}
    if q["amount"] is None:
        return {**base, "state": "not_stated", "amount": None, "reason": q["inputs"].get("reason") or default_reason}
    if q["amount"] == 0:
        return {**base, "state": "amount", "amount": 0.0, "reason": None}
    converted = convert_currency(q["amount"], q["currency"] or dest_cur, dest_cur)
    if converted is None:
        return {**base, "state": "not_stated", "amount": None, "reason": f"no exchange rate from {q['currency']} to {dest_cur}"}
    return {**base, "state": "amount", "amount": round(converted, 2), "reason": None}


def na(leg: str, why: str) -> Dict[str, Any]:
    return {"leg": leg, "state": "na", "amount": None, "amount_native": None, "currency": None, "basis": None, "provider": None, "observed_at": None, "reason": why,
            "inputs": {}, "min_days": None, "max_days": None, "ships": None}


def duties_component(dest_country: str, kind: Optional[str], known_cif_parts: List[Optional[float]], dest_cur: str) -> Dict[str, Any]:
    """Import duty + IGST from the editable policy table (landed_estimate.py / shipping_rates.json), on the value of the parcel as far as it is known."""
    # Owner decision (2026-10-21): no estimates. Duty and tax are shown only when a store or the person states them; the built-in table is not used.
    return comp_from_quote("duties", dq.not_stated("duties", "customs", "duty and tax are not looked up or estimated: the store or you must state them"), dest_cur)
    if dest_country.upper() != "IN":
        return comp_from_quote("duties", dq.not_stated("duties", "customs table", f"no customs table for {dest_country.upper()}: add one to shipping_rates.json"), dest_cur)
    pct = le.duty_rate_percent(kind)
    if pct is None:
        return comp_from_quote("duties", dq.not_stated("duties", "India customs table", "the customs class of this product is not recognised (add duty.default to shipping_rates.json)"), dest_cur)
    rates = le._rates()
    partial = any(p is None for p in known_cif_parts)
    cif = sum(p for p in known_cif_parts if p is not None)
    bcd = cif * pct / 100
    sws = bcd * rates["sws_percent_of_bcd"] / 100
    igst = (cif + bcd + sws) * rates["igst_percent"] / 100
    q = dq.make_quote("duties", "India customs table", amount=round(bcd + sws + igst, 2), currency=dest_cur, basis="POLICY_TABLE", ttl=None,
                      inputs={"kind": kind, "bcd_percent": pct, "sws_percent_of_bcd": rates["sws_percent_of_bcd"], "igst_percent": rates["igst_percent"], "taxable_value": round(cif, 2),
                              "partial": partial, "note": "payable on import unless the store says it collects duty itself; table is editable in shipping_rates.json"})
    return comp_from_quote("duties", q, dest_cur)


def _intl_component(card: Dict[str, Any], weight: Dict[str, Any], dest_country: str, from_country: str, dest_cur: str) -> Dict[str, Any]:
    if not card.get("captured_at"):
        return comp_from_quote("intl_leg", dq.not_stated("intl_leg", card["name"], "this forwarder's rate card has no captured date and source page, so its prices are not used", inputs={"rate_card": rate_cards.card_label(card)}), dest_cur)
    reasons, best = [], None
    for svc in card["services"]:
        kg, how = weight_svc.chargeable_kg(weight.get("weight_kg"), weight.get("dims_cm"), svc.get("dim_divisor"))
        price = rate_cards.service_price(svc, kg, dest_country, from_country)
        if price["amount"] is None:
            reasons.append(price["reason"])
            continue
        if best is None or (convert_currency(price["amount"], price["currency"] or card["currency"], dest_cur) or 1e18) < best[0]:
            best = (convert_currency(price["amount"], price["currency"] or card["currency"], dest_cur) or 1e18, svc, price, how)
    label = rate_cards.card_label(card)
    if best is None:
        return comp_from_quote("intl_leg", dq.not_stated("intl_leg", card["name"], "; ".join(dict.fromkeys(reasons)) or "the rate card lists no service", inputs={"rate_card": label}), dest_cur)
    _, svc, price, how = best
    q = dq.make_quote("intl_leg", f"{card['name']} {svc.get('name')}", amount=price["amount"], currency=price["currency"] or card["currency"], basis="RATE_CARD", ttl=None,
                      min_days=svc.get("min_days"), max_days=svc.get("max_days"),
                      inputs={"rate_card": label, "chargeable": how, "parts": price.get("parts"), "weight_status": weight.get("status")})
    q["observed_at"] = (card.get("captured_at") and f"{card['captured_at']}T00:00:00+00:00") or q["observed_at"]
    return comp_from_quote("intl_leg", q, dest_cur)


def _fee_component(card: Dict[str, Any], dest_cur: str) -> Dict[str, Any]:
    if not card.get("captured_at"):
        return comp_from_quote("forwarder_fee", dq.not_stated("forwarder_fee", card["name"], "this forwarder's rate card has no captured date and source page, so its fees are not used", inputs={"rate_card": rate_cards.card_label(card)}), dest_cur)
    fee = rate_cards.forwarder_fee_from_card(card)
    label = rate_cards.card_label(card)
    q = dq.make_quote("forwarder_fee", card["name"], amount=fee["amount"], currency=fee["currency"], basis="RATE_CARD" if fee["amount"] is not None else "NOT_STATED", ttl=None,
                      reason=fee["reason"], inputs={"rate_card": label, "parts": fee.get("parts"), "not_charged_to_one_parcel": fee.get("info")})
    if card.get("captured_at"):
        q["observed_at"] = f"{card['captured_at']}T00:00:00+00:00"
    return comp_from_quote("forwarder_fee", q, dest_cur)


def _profile_components(profile: Any, price_native: float, price_cur: str, weight: Dict[str, Any], dest_cur: str) -> Dict[str, Any]:
    """A user-entered ShippingProfile: flat + percent-of-price = the forwarder's fee, per-kg x weight = the international leg."""
    out: Dict[str, Any] = {}
    now_inputs = {"profile": profile.name, "rates_url": profile.rates_url}
    fee = 0.0
    parts = []
    if profile.fee_flat:
        fee += profile.fee_flat
        parts.append({"what": "flat fee", "amount": profile.fee_flat})
    if profile.fee_percent_of_price:
        base = convert_currency(price_native, price_cur, profile.currency)
        if base is not None:
            amt = round(base * profile.fee_percent_of_price / 100, 2)
            fee += amt
            parts.append({"what": f"{profile.fee_percent_of_price:g}% of the price", "amount": amt})
    out["forwarder_fee"] = comp_from_quote("forwarder_fee", dq.make_quote("forwarder_fee", profile.name, amount=fee, currency=profile.currency, basis="USER_ENTERED", ttl=None,
                                           inputs={**now_inputs, "parts": parts}) if parts else dq.not_stated("forwarder_fee", profile.name, "your profile has no flat fee or percentage entered"), dest_cur)
    if profile.fee_per_kg:
        if weight.get("weight_kg"):
            out["intl_leg"] = comp_from_quote("intl_leg", dq.make_quote("intl_leg", profile.name, amount=profile.fee_per_kg * weight["weight_kg"], currency=profile.currency,
                                              basis="USER_ENTERED", ttl=None, inputs={**now_inputs, "per_kg": profile.fee_per_kg, "weight_kg": weight["weight_kg"]}), dest_cur)
        else:
            out["intl_leg"] = comp_from_quote("intl_leg", dq.not_stated("intl_leg", profile.name, "your per-kg rate needs the parcel weight, which no store states"), dest_cur)
    else:
        out["intl_leg"] = comp_from_quote("intl_leg", dq.not_stated("intl_leg", profile.name, "your profile has no per-kg (international) rate entered"), dest_cur)
    return out


def _route(kind: str, route_id: str, label: str, provider: Optional[str], item: Dict[str, Any], comps: Dict[str, Dict[str, Any]], *, unverified: bool = False,
           rate_card: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    legs = ROUTE_LEGS[kind]
    full = {leg: comps.get(leg) or na(leg, "not part of this route") for leg in SHOWN_LEGS}
    for leg in SHOWN_LEGS:
        if leg not in legs and full[leg]["state"] != "na":
            full[leg] = na(leg, "not part of this route")
    missing, known, blocked = [], 0.0, None
    if item["amount"] is None:
        missing.append(f"item price: {item.get('reason') or 'no exchange rate'}")
    else:
        known += item["amount"]
    for leg in legs:
        c = full[leg]
        if c["state"] == "amount":
            known += c["amount"] or 0.0
        elif c["state"] == "blocked":
            blocked = c["reason"]
            missing.append(f"{LEG_LABEL[leg]}: {c['reason']}")
        else:
            missing.append(f"{LEG_LABEL[leg]}: {c['reason']}")
    complete = not missing
    days_lo = sum(c["min_days"] for c in full.values() if c["state"] == "amount" and c["min_days"] is not None) or None
    days_hi = sum(c["max_days"] for c in full.values() if c["state"] == "amount" and c["max_days"] is not None) or None
    return {"id": route_id, "kind": kind, "label": label, "provider": provider, "components": full, "total": round(known, 2) if complete else None,
            "total_known": round(known, 2), "complete": complete, "missing": missing, "blocked": blocked, "days": {"min": days_lo, "max": days_hi},
            "unverified_example": unverified, "rate_card": rate_card, "vs_local": None}


def build_store_rows(*, listings: List[Dict[str, Any]], title: str, category: Optional[str], dest: Optional[Dict[str, str]], dest_cur: str, weight: Dict[str, Any],
                     cards: List[Dict[str, Any]], profiles: List[Any], refreshing: bool = False) -> Dict[str, Any]:
    """listings: [{sp, store_name, store_country, direct_quote (store -> dest, a quote or None), quotes {dest_key: [quote]}, location_used}].
    Returns {stores: [...], summary: {...}}."""
    kind = le.goods_kind(title, category)
    stores: List[Dict[str, Any]] = []
    pending = "being read now" if refreshing else "not read yet"
    for L in listings:
        sp, cc = L["sp"], (L["store_country"] or "")
        cur = sp.currency or "USD"
        converted = convert_currency(sp.current_price, cur, dest_cur) if sp.current_price else None
        item = {"amount": None if converted is None else round(converted, 2), "amount_native": sp.current_price, "currency": cur,
                "reason": None if converted is not None else f"no exchange rate from {cur} to {dest_cur}"}
        routes: List[Dict[str, Any]] = []
        dq_ = L.get("direct_quote")
        pend = "not read: the item is out of stock" if sp.in_stock is False else pending
        direct = comp_from_quote("store_to_dest", dq_, dest_cur, default_reason=f"the store's shipping to {dest['country'] + ' ' + dest['postal'] if dest else 'an address'} is {pend}")
        if dest is None:
            routes.append(_route("local", "probe", f"store shipping to the fallback location ({L.get('location_used', {}).get('postcode', '?')}), not your address",
                                 None, item, {"store_to_dest": direct}))
            routes[0]["missing"].append("no saved delivery address: this is the store's shipping to the fallback location, not a landed cost for you")
            routes[0]["complete"], routes[0]["total"] = False, None
        elif cc and cc == dest["country"].upper():
            routes.append(_route("local", "local", f"Local: {L['store_name']} delivers in {cc}", None, item, {"store_to_dest": direct}))
        else:
            if not cc:
                direct["reason"] = (direct.get("reason") or "") + " (the store's country is unknown)"
            duty_parts_direct = [item["amount"], direct["amount"] if direct["state"] == "amount" else None]
            direct_comps = {"store_to_dest": direct, "duties": duties_component(dest["country"], kind, duty_parts_direct, dest_cur)}
            routes.append(_route("direct", "direct", "Direct: the store ships to your PIN", None, item, direct_comps))
            fwd_routes_before = len(routes)
            for card in cards:
                if card.get("unverified_example"):
                    continue      # a placeholder card (no source page, no capture date) is not a forwarder the person can use: it adds no row
                wh = rate_cards.warehouse_in(card, cc) if cc else None
                if not wh or not any(dest["country"].upper() in [str(c).upper() for c in (s.get("to_countries") or [dest["country"]])] for s in card["services"]):
                    continue
                wkey = dest_key(wh["country"], str(wh.get("postcode") or ""))
                s2f = comp_from_quote("store_to_forwarder", dq.find(L["quotes"].get(wkey), "store_to_forwarder"), dest_cur,
                                      default_reason=f"the store's shipping to {card['name']}'s warehouse ({wkey}) is {pending}")
                fee = _fee_component(card, dest_cur)
                intl = _intl_component(card, weight, dest["country"], cc, dest_cur)
                duties = duties_component(dest["country"], kind, [item["amount"], s2f["amount"] if s2f["state"] == "amount" else None,
                                                                  intl["amount"] if intl["state"] == "amount" else None], dest_cur)
                comps = {"store_to_forwarder": s2f, "forwarder_fee": fee, "intl_leg": intl, "duties": duties}
                routes.append(_route("forwarder", f"fwd:{card['slug']}", f"Via {card['name']}", card["name"], item, comps, unverified=card["unverified_example"],
                                     rate_card=rate_cards.card_label(card)))
            for p in profiles:
                if not cc or (p.ship_from_country and p.ship_from_country != cc) or (p.ship_to_country and p.ship_to_country != dest["country"].upper()):
                    continue
                pc = _profile_components(p, sp.current_price or 0, cur, weight, dest_cur)
                page = dq.quote_page_stated(sp, "store_to_forwarder", cc, "warehouse")
                s2f = comp_from_quote("store_to_forwarder", page, dest_cur)
                if s2f["state"] == "not_stated":
                    s2f["reason"] = "the store's page states no shipping, and your profile has no warehouse address to price it for"
                duties = duties_component(dest["country"], kind, [item["amount"], s2f["amount"] if s2f["state"] == "amount" else None,
                                                                  pc["intl_leg"]["amount"] if pc["intl_leg"]["state"] == "amount" else None], dest_cur)
                routes.append(_route("forwarder", f"profile:{p.id}", f"Via {p.name} (your entry)", p.name, item, {"store_to_forwarder": s2f, **pc, "duties": duties}))
        if sp.price_source == "SEARCH_CARD":
            for r in routes:
                r["total"], r["complete"] = None, False
                r["missing"] = list(r["missing"]) + ["item price: it comes from a search result and is not verified yet, so no total is given"]
        if dest is not None and cc and cc != dest["country"].upper() and not any(r["kind"] == "forwarder" for r in routes):
            why = "no forwarder rates entered yet: add your forwarder and its published rates in Settings, Where to deliver, Forwarder"
            nf = {leg: comp_from_quote(leg, dq.not_stated(leg, "forwarder", why), dest_cur) for leg in ("store_to_forwarder", "forwarder_fee", "intl_leg")}
            nf["duties"] = duties_component(dest["country"], kind, [item["amount"]], dest_cur)
            routes.append(_route("forwarder", "fwd:none", "Via a forwarder: your forwarder's rates are not entered yet", None, item, nf))
        fb = L.get("fallback")
        if fb and fb.get("amount") is not None:
            conv = convert_currency(fb["amount"], fb.get("currency") or cur, dest_cur)
            fb = {**fb, "amount_dest": None if conv is None else round(conv, 2), "dest_currency": dest_cur}
            L = {**L, "fallback": fb}
        stores.append({"listing_id": sp.id, "store_name": L["store_name"], "store_country": cc or None, "url": sp.url, "in_stock": sp.in_stock, "condition": sp.condition,
                       "condition_grade": sp.condition_grade, "price": item, "location_used": L.get("location_used"), "fallback": L.get("fallback"), "routes": routes,
                       "price_unverified": sp.price_source == "SEARCH_CARD"})

    # local comparison and cheapest routes: only complete routes from verified sources count
    def counts(st: Dict[str, Any], r: Dict[str, Any]) -> bool:
        return r["complete"] and not r["unverified_example"] and st["in_stock"] is not False and not st["price_unverified"]
    local = [(st, r) for st in stores for r in st["routes"] if r["kind"] == "local" and counts(st, r)]
    best_local = min(local, key=lambda x: x[1]["total"]) if local else None
    for st in stores:
        for r in st["routes"]:
            if not dest:
                r["vs_local"] = {"state": "no_address", "diff": None, "text": "no delivery address saved, so nothing can be compared"}
            elif r["kind"] == "local":
                r["vs_local"] = {"state": "is_local", "diff": 0.0, "text": "this is the local price" if best_local and r is best_local[1] else
                                 (f"{_money(r['total'] - best_local[1]['total'], dest_cur)} more than the cheapest local price" if r["complete"] and best_local and r["total"] > best_local[1]["total"] else ("local, but its shipping is not read, so it cannot be compared yet" if not r["complete"] else "local"))}
            elif not r["complete"]:
                known_over = best_local is not None and r["total_known"] > best_local[1]["total"] and not r["unverified_example"]
                r["vs_local"] = {"state": "incomplete", "diff": None, "known_exceeds_local": known_over,
                                 "text": ("already more than the local price even before the missing parts are added" if known_over else "cannot compare: this total is incomplete")}
            elif best_local is None:
                r["vs_local"] = {"state": "no_local", "diff": None, "text": f"no in-stock store in {dest['country']} among the listings to compare with"}
            else:
                diff = round(r["total"] - best_local[1]["total"], 2)
                r["vs_local"] = {"state": "compared", "diff": diff, "local_store": best_local[0]["store_name"],
                                 "text": (f"{_money(abs(diff), dest_cur)} {'more' if diff > 0 else 'less'} than buying locally at {best_local[0]['store_name']}" if diff else "same as buying locally")}
        good = [r for r in st["routes"] if counts(st, r)]
        cheapest = min(good, key=lambda r: r["total"]) if good else None
        st["cheapest_route_id"] = cheapest["id"] if cheapest else None
        d = next((r for r in good if r["kind"] == "direct"), None)
        f = min((r for r in good if r["kind"] == "forwarder"), key=lambda r: r["total"], default=None)
        st["route_diff"] = None
        if d and f:
            gap = round(d["total"] - f["total"], 2)
            st["route_diff"] = {"direct_minus_forwarder": gap, "text": (f"Direct is {_money(abs(gap), dest_cur)} {'dearer' if gap > 0 else 'cheaper'} than {f['label']}" if gap else "Direct and forwarder cost the same")}
        st["missing"] = sorted({m for r in st["routes"] for m in r["missing"]})
    all_good = [(st, r) for st in stores for r in st["routes"] if counts(st, r)]
    overall = min(all_good, key=lambda x: x[1]["total"]) if all_good else None
    summary = {"currency": dest_cur, "cheapest": ({"store": overall[0]["store_name"], "route": overall[1]["label"], "kind": overall[1]["kind"], "total": overall[1]["total"],
                                                     "listing_id": overall[0]["listing_id"]} if overall else None),
               "local_best": ({"store": best_local[0]["store_name"], "total": best_local[1]["total"]} if best_local else None),
               "complete_routes": len(all_good), "incomplete_routes": sum(1 for st in stores for r in st["routes"] if not r["complete"])}
    if overall and best_local and overall[1]["kind"] != "local":
        gap = round(best_local[1]["total"] - overall[1]["total"], 2)
        summary["text"] = f"Cheapest known: {overall[0]['store_name']} {overall[1]['label']} at {_money(overall[1]['total'], dest_cur)}, {_money(abs(gap), dest_cur)} {'cheaper' if gap > 0 else 'dearer'} than buying locally."
    elif overall:
        summary["text"] = f"Cheapest known: {overall[0]['store_name']} {overall[1]['label']} at {_money(overall[1]['total'], dest_cur)}."
    else:
        summary["text"] = "No route has every part known yet, so no total is compared. The missing parts are listed per route."
    return {"stores": stores, "summary": summary}
