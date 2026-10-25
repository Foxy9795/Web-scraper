"""Price-match dossier: the evidence for a support price-match claim, built only from stored listings.

For each store that charges more than the cheapest comparable competitor, one claim: both prices, when and how each was read, the competitor's URL, and a
message the person can paste. Nothing is asserted that is not stored: an unknown condition, seller or stock state is printed as "not stated", the
retailer's policy terms are NOT quoted (only its policy link, taken from the Antigravity port's table) because policies change; the dossier tells the person to
confirm them. A listing is a comparable competitor only when it is a live reading, not known out of stock, not used/refurbished, and priced.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.currency import convert_currency

STALE_AFTER_DAYS = 7
MIN_DIFFERENCE_PCT = 1.0


def _policy_table() -> Dict[str, Dict[str, Any]]:
    try:
        from app.antigravity_port.price_match import RETAILER_PRICE_MATCH_POLICIES
        return RETAILER_PRICE_MATCH_POLICIES
    except Exception:
        return {}


def _domain(listing: Any) -> str:
    store = getattr(listing, "store", None)
    dom = (getattr(store, "domain", None) or "").lower().strip()
    return dom[4:] if dom.startswith("www.") else dom


def _age_days(listing: Any, now: datetime) -> Optional[float]:
    when = getattr(listing, "last_scraped_at", None)
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return round((now - when).total_seconds() / 86400.0, 1)


def _evidence(listing: Any, now: datetime, currency: str) -> Dict[str, Any]:
    price = listing.current_price
    converted = convert_currency(price, listing.currency or "USD", currency) if price else None
    ds = getattr(listing, "data_source", None)
    return {
        "store": getattr(getattr(listing, "store", None), "name", None) or _domain(listing) or "Store",
        "domain": _domain(listing),
        "url": listing.url,
        "price": price,
        "currency": listing.currency,
        "price_in_display_currency": converted,
        "display_currency": currency,
        "stock": getattr(listing, "stock_status", None) or ("in_stock" if listing.in_stock else "out_of_stock"),
        "condition": getattr(listing, "condition", None) or "not stated",
        "seller": getattr(listing, "seller_name", None) or "not stated",
        "seller_type": getattr(listing, "seller_type", None) or "not stated",
        "price_source": getattr(listing, "price_source", None) or "not recorded",
        "corroboration": getattr(listing, "price_corroboration", None) or "not recorded",
        "read_at": getattr(listing, "last_scraped_at", None).isoformat() if getattr(listing, "last_scraped_at", None) else None,
        "age_days": _age_days(listing, now),
        "data_source": getattr(ds, "value", ds),
    }


def _comparable(listing: Any) -> Optional[str]:
    """None when the listing can serve as a competitor price, otherwise why not."""
    if not listing.current_price or listing.current_price <= 0:
        return "no price stored"
    if listing.in_stock is False or getattr(listing, "stock_status", None) == "out_of_stock":
        return "out of stock"
    ds = getattr(getattr(listing, "data_source", None), "value", getattr(listing, "data_source", None))
    if ds not in (None, "scraped_live"):
        return f"data source is {ds}, not a live reading"
    if getattr(listing, "condition", None) in ("used", "refurbished"):
        return f"condition is {listing.condition}"
    try:
        from app.services.variant_pin import read_status
        if read_status(getattr(listing, "variants_json", None))[0] == "mismatch":
            return "its page showed a different variant than the one tracked"
    except Exception:
        pass
    return None


def build_dossier(product: Any, listings: List[Any], currency: str = "USD", now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    currency = (currency or "USD").upper()
    usable, excluded = [], []
    for l in listings:
        why = _comparable(l)
        ev = _evidence(l, now, currency)
        if why is None and ev["price_in_display_currency"] is None:
            why = f"no exchange rate from {l.currency} to {currency}"
        (excluded if why else usable).append({**ev, "excluded_because": why} if why else {**ev, "_listing": l})
    result: Dict[str, Any] = {
        "product_id": product.id, "product_title": product.title, "brand": getattr(product, "brand", None), "gtin": getattr(product, "gtin", None),
        "mpn": getattr(product, "mpn", None), "currency": currency, "generated_at": now.isoformat(),
        "excluded": excluded, "claims": [], "eligible": False, "message": None,
        "disclaimer": "Retailer price-match policies change and have exclusions (often: identical item, in stock, sold by the retailer itself, a time window). "
                      "Confirm the current terms on the retailer's own page before claiming. Prices are the last stored readings, not live.",
    }
    if len(usable) < 2:
        result["message"] = "Needs at least two stores with a stored, in-stock, new-condition price; " + (f"{len(usable)} found." if usable else "none found.")
        for u in usable:
            u.pop("_listing", None)
        result["comparable"] = usable
        return result
    usable.sort(key=lambda e: e["price_in_display_currency"])
    policies = _policy_table()
    claims = []
    for target in usable:
        competitors = [c for c in usable if c["domain"] != target["domain"] and c["price_in_display_currency"] < target["price_in_display_currency"]]
        if not competitors:
            continue
        rival = competitors[0]
        diff = round(target["price_in_display_currency"] - rival["price_in_display_currency"], 2)
        pct = round(diff / target["price_in_display_currency"] * 100.0, 1)
        if pct < MIN_DIFFERENCE_PCT:
            continue
        policy = policies.get(target["domain"])
        qualifies = None
        if policy and policy.get("qualifying_competitors"):
            qualifies = any(q in rival["domain"] for q in policy["qualifying_competitors"])
        stale = [e["store"] for e in (target, rival) if e["age_days"] is None or e["age_days"] > STALE_AFTER_DAYS]
        message = (
            f"Hello, I would like to ask for a price match.\n\n"
            f"Item: {product.title}\n"
            f"Your price ({target['store']}): {currency} {target['price_in_display_currency']:.2f}\n"
            f"{rival['store']} lists the same product for {currency} {rival['price_in_display_currency']:.2f}: {rival['url']}\n"
            f"Condition shown there: {rival['condition']}; stock: {rival['stock']}; seller: {rival['seller']}.\n"
            f"Difference: {currency} {diff:.2f} ({pct}%).\n\n"
            f"Please tell me whether this qualifies under your price-match policy."
        )
        claims.append({
            "claim_to": target["store"], "claim_domain": target["domain"], "claim_url": target["url"], "claim_price": target["price_in_display_currency"],
            "competitor": rival["store"], "competitor_domain": rival["domain"], "competitor_url": rival["url"], "competitor_price": rival["price_in_display_currency"],
            "difference": diff, "difference_pct": pct, "currency": currency,
            "policy_name": policy.get("name") if policy else None, "policy_url": policy.get("policy_url") if policy else None,
            "competitor_listed_as_qualifying": qualifies,
            "stale_readings": stale,
            "evidence": {"claim_listing": {k: v for k, v in target.items() if k != "_listing"}, "competitor_listing": {k: v for k, v in rival.items() if k != "_listing"}},
            "message": message,
        })
    for u in usable:
        u.pop("_listing", None)
    claims.sort(key=lambda c: c["difference"], reverse=True)
    result.update({"claims": claims, "eligible": bool(claims), "comparable": usable,
                   "message": None if claims else "No store charges at least 1% more than a comparable competitor."})
    return result


def to_markdown(d: Dict[str, Any]) -> str:
    cur = d["currency"]
    lines = [f"# Price-match dossier: {d['product_title']}", "",
             f"Generated {d['generated_at']} from stored PriceHound readings. Currency: {cur}."]
    ids = [f"{k.upper()} {d[k]}" for k in ("gtin", "mpn") if d.get(k)]
    if d.get("brand") or ids:
        lines.append("Identifiers: " + ", ".join(([f"brand {d['brand']}"] if d.get("brand") else []) + ids))
    lines += ["", f"> {d['disclaimer']}", ""]
    if not d["claims"]:
        lines += [f"**No claim to make.** {d['message']}", ""]
    for i, c in enumerate(d["claims"], 1):
        lines += [f"## Claim {i}: ask {c['claim_to']} to match {c['competitor']}", "",
                  f"- {c['claim_to']}: {cur} {c['claim_price']:.2f} ({c['claim_url']})",
                  f"- {c['competitor']}: {cur} {c['competitor_price']:.2f} ({c['competitor_url']})",
                  f"- Difference: {cur} {c['difference']:.2f} ({c['difference_pct']}%)"]
        if c["policy_url"]:
            lines.append(f"- {c['policy_name'] or 'Policy'}: {c['policy_url']}")
            if c["competitor_listed_as_qualifying"] is not None:
                lines.append(f"- {c['competitor']} {'is' if c['competitor_listed_as_qualifying'] else 'is NOT'} in PriceHound's recorded list of competitors this policy names (verify on the policy page)")
        else:
            lines.append(f"- No policy link is recorded for {c['claim_to']}: search its site for \"price match\".")
        if c["stale_readings"]:
            lines.append(f"- **Re-check before claiming**: the reading for {', '.join(c['stale_readings'])} is older than {STALE_AFTER_DAYS} days or has no date.")
        lines += ["", "Evidence:", "", "| | " + c["claim_to"] + " | " + c["competitor"] + " |", "|---|---|---|"]
        a, b = c["evidence"]["claim_listing"], c["evidence"]["competitor_listing"]
        for label, key in (("Price read at", "read_at"), ("Age (days)", "age_days"), ("Stock", "stock"), ("Condition", "condition"), ("Seller", "seller"),
                           ("Seller type", "seller_type"), ("Price came from", "price_source"), ("Cross-checked", "corroboration")):
            lines.append(f"| {label} | {a.get(key) if a.get(key) is not None else 'not recorded'} | {b.get(key) if b.get(key) is not None else 'not recorded'} |")
        lines += ["", "Message to paste:", "", "```", c["message"], "```", ""]
    if d["excluded"]:
        lines += ["## Listings not used", ""] + [f"- {e['store']}: {e['excluded_because']}" for e in d["excluded"]] + [""]
    return "\n".join(lines)
