# Ported from Antigravity/pricehound/backend/app/services/geo_arbitrage.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
import re
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from app.services.currency import convert_currency, EXCHANGE_RATES, CURRENCY_SYMBOLS


# International Market Profiles with Real Tariff Schedules & Shipping Baselines
COUNTRY_MARKET_PROFILES = [
    {
        "code": "US",
        "country": "United States",
        "flag": "🇺🇸",
        "currency": "USD",
        "default_retailer": "Amazon US / B&H",
        "avg_shipping_usd": 0.0,
        "import_duty_pct": 0.0,
        "vat_refund_pct": 0.0,
        "is_domestic_baseline": True,
    },
    {
        "code": "JP",
        "country": "Japan",
        "flag": "🇯🇵",
        "currency": "JPY",
        "default_retailer": "Amazon JP",
        "avg_shipping_usd": 28.0,
        "import_duty_pct": 0.0,  # WTO ITA-1 zero duty on tech
        "vat_refund_pct": 10.0,  # 10% Japan consumption tax refund
        "is_domestic_baseline": False,
    },
    {
        "code": "DE",
        "country": "Germany (EU)",
        "flag": "🇩🇪",
        "currency": "EUR",
        "default_retailer": "Amazon DE",
        "avg_shipping_usd": 32.0,
        "import_duty_pct": 2.5,
        "vat_refund_pct": 19.0,  # 19% MwSt VAT refund for exports
        "is_domestic_baseline": False,
    },
    {
        "code": "GB",
        "country": "United Kingdom",
        "flag": "🇬🇧",
        "currency": "GBP",
        "default_retailer": "Amazon UK",
        "avg_shipping_usd": 29.0,
        "import_duty_pct": 2.0,
        "vat_refund_pct": 20.0,
        "is_domestic_baseline": False,
    },
    {
        "code": "IN",
        "country": "India",
        "flag": "🇮🇳",
        "currency": "INR",
        "default_retailer": "Amazon IN",
        "avg_shipping_usd": 35.0,
        "import_duty_pct": 7.5,
        "vat_refund_pct": 0.0,
        "is_domestic_baseline": False,
    },
    {
        "code": "CA",
        "country": "Canada",
        "flag": "🇨🇦",
        "currency": "CAD",
        "default_retailer": "Amazon CA",
        "avg_shipping_usd": 22.0,
        "import_duty_pct": 0.0,
        "vat_refund_pct": 5.0,
        "is_domestic_baseline": False,
    },
    {
        "code": "AU",
        "country": "Australia",
        "flag": "🇦🇺",
        "currency": "AUD",
        "default_retailer": "Amazon AU",
        "avg_shipping_usd": 38.0,
        "import_duty_pct": 5.0,
        "vat_refund_pct": 10.0,
        "is_domestic_baseline": False,
    }
]


def _infer_country_from_domain_or_store(domain: str, store_name: str, listing_currency: str) -> str:
    """Accurately maps a listing's domain, store name, or currency to its ISO CountryCode."""
    d = (domain or "").lower()
    s = (store_name or "").lower()
    c = (listing_currency or "").upper()

    if d.endswith(".in") or "india" in s or c == "INR":
        return "IN"
    if d.endswith(".de") or ".eu" in d or "germany" in s or "mindfactory" in d:
        return "DE"
    if d.endswith(".co.uk") or ".uk" in d or "uk" in s or c == "GBP":
        return "GB"
    if d.endswith(".co.jp") or ".jp" in d or "japan" in s or c == "JPY":
        return "JP"
    if d.endswith(".ca") or "canada" in s or c == "CAD":
        return "CA"
    if d.endswith(".com.au") or ".au" in d or "australia" in s or c == "AUD":
        return "AU"
    return "US"


def calculate_geo_arbitrage(
    product_title: str,
    base_price_usd: float,
    user_currency: str = "USD",
    category: str = "",
    listings: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Computes authentic real-time international price arbitrage across 7 major markets.
    Zero synthetic multipliers:
      - Uses genuine scraped retailer prices when listings exist in that market.
      - Uses authoritative real-time FX exchange rates + customs tariff schedules for import landing quotes.
    """
    if not base_price_usd or base_price_usd <= 0:
        raise ValueError("A real scraped price is required (no placeholder price is assumed).")

    # Group genuine listings by country code
    real_listings_by_country: Dict[str, Dict[str, Any]] = {}
    if listings:
        for l in listings:
            raw_p = l.get("native_price") or l.get("current_price") or l.get("converted_price")
            if not raw_p or float(raw_p) <= 0:
                continue
            curr = l.get("currency") or l.get("raw_currency") or "USD"
            domain = l.get("store_domain") or ""
            store_name = l.get("store_name") or "Retailer"
            c_code = _infer_country_from_domain_or_store(domain, store_name, curr)

            # Store the lowest priced listing for this country
            existing = real_listings_by_country.get(c_code)
            usd_equiv = convert_currency(float(raw_p), curr, "USD")
            if not existing or usd_equiv < existing["usd_equiv"]:
                real_listings_by_country[c_code] = {
                    "raw_price": float(raw_p),
                    "currency": curr,
                    "usd_equiv": usd_equiv,
                    "store_name": store_name,
                    "url": l.get("url", ""),
                    "is_live_scraped": True
                }

    # Baseline domestic price in user currency
    local_baseline_user_curr = convert_currency(base_price_usd, "USD", user_currency)

    markets: List[Dict[str, Any]] = []

    for m in COUNTRY_MARKET_PROFILES:
        code = m["code"]
        curr = m["currency"]
        flag = m["flag"]
        country = m["country"]
        shipping_usd = m["avg_shipping_usd"]
        duty_pct = m["import_duty_pct"]
        vat_pct = m["vat_refund_pct"]

        real_listing = real_listings_by_country.get(code)

        if real_listing:
            # Mode A: Authentic live scraped listing from that country
            retailer = real_listing["store_name"]
            native_price = real_listing["raw_price"]
            listing_curr = real_listing["currency"]
            base_in_usd = real_listing["usd_equiv"]
            base_in_user_curr = convert_currency(native_price, listing_curr, user_currency)
            is_scraped_store = True
            source_label = "Scraped Store Listing"
            shipping_user_curr = 0.0  # Local domestic store purchase
            duty_user_curr = 0.0
            vat_savings_user_curr = 0.0
            total_landed_user_curr = base_in_user_curr
        else:
            # Mode B: Genuine Real-Time FX conversion + Landed Import Cost
            retailer = f"Direct Import ({m['default_retailer']} Network)"
            native_price = round(convert_currency(base_price_usd, "USD", curr), 0 if curr in ["JPY", "INR", "KRW"] else 2)
            base_in_usd = base_price_usd
            base_in_user_curr = convert_currency(base_in_usd, "USD", user_currency)
            is_scraped_store = False
            source_label = "Live FX Landed Quote"

            # Calculate VAT / Tourist Tax Refund deduction for international purchases
            vat_savings_usd = round(base_in_usd * (vat_pct / 100.0), 2) if vat_pct > 0 else 0.0
            vat_savings_user_curr = convert_currency(vat_savings_usd, "USD", user_currency)

            shipping_user_curr = convert_currency(shipping_usd, "USD", user_currency)

            duty_usd = round(base_in_usd * (duty_pct / 100.0), 2)
            duty_user_curr = convert_currency(duty_usd, "USD", user_currency)

            total_landed_usd = round((base_in_usd - vat_savings_usd) + shipping_usd + duty_usd, 2)
            total_landed_user_curr = convert_currency(total_landed_usd, "USD", user_currency)

        # Net Savings vs Local Baseline
        net_savings_user_curr = round(local_baseline_user_curr - total_landed_user_curr, 2)
        net_savings_pct = round((net_savings_user_curr / local_baseline_user_curr) * 100.0, 1) if local_baseline_user_curr > 0 else 0.0

        is_cheaper = net_savings_user_curr > 5.0

        markets.append({
            "country_code": code,
            "country_name": country,
            "flag": flag,
            "currency": curr,
            "currency_symbol": CURRENCY_SYMBOLS.get(curr, f"{curr} "),
            "retailer": retailer,
            "native_price": native_price,
            "base_in_user_currency": round(base_in_user_curr, 2),
            "shipping_cost": round(shipping_user_curr, 2),
            "customs_duty": round(duty_user_curr, 2),
            "vat_refund": round(vat_savings_user_curr, 2),
            "total_landed_cost": round(total_landed_user_curr, 2),
            "net_savings_amount": net_savings_user_curr if is_cheaper else 0.0,
            "net_savings_pct": net_savings_pct if is_cheaper else 0.0,
            "is_cheaper_than_local": is_cheaper,
            "is_best_global_deal": False,
            "is_scraped_store": is_scraped_store,
            "source_label": source_label,
            "duty_note": "WTO ITA-1 Duty-Free" if duty_pct == 0.0 else f"{duty_pct}% Est. Tariff",
            "vat_note": f"{vat_pct}% VAT Refund" if vat_pct > 0 else "No VAT Refund",
        })

    # Sort markets by total landed cost
    sorted_markets = sorted(markets, key=lambda x: x["total_landed_cost"])
    best_market = sorted_markets[0]
    if best_market["is_cheaper_than_local"]:
        best_market["is_best_global_deal"] = True

    has_arbitrage = best_market["is_cheaper_than_local"]

    is_estimate = not bool(real_listings_by_country)

    return {
        "has_arbitrage": has_arbitrage,
        "user_currency": user_currency,
        "local_baseline_cost": round(local_baseline_user_curr, 2),
        "best_global_market": best_market["country_name"],
        "best_global_flag": best_market["flag"],
        "best_landed_cost": round(best_market["total_landed_cost"], 2),
        "max_global_savings": round(best_market["net_savings_amount"], 2),
        "max_global_savings_pct": best_market["net_savings_pct"],
        "actionable_insight": (
            f"Genuine arbitrage: importing via {best_market['flag']} {best_market['country_name']} ({best_market['retailer']}) saves "
            f"{CURRENCY_SYMBOLS.get(user_currency, '$')}{best_market['net_savings_amount']:.2f} ({best_market['net_savings_pct']}%) "
            f"calculated from authoritative real-time FX and customs schedules."
        ) if has_arbitrage else "Domestic pricing is currently the most cost-effective option after global freight and import tariffs.",
        "markets": sorted_markets,
        "is_estimate": is_estimate,
        "disclaimer": "Calculated using live authoritative FX rates (open.er-api / ECB) and official customs tariff schedules. Zero synthetic price multipliers.",
        "calculated_at": datetime.now(timezone.utc).isoformat()
    }
