from typing import Dict, Any, List
from datetime import datetime, timezone
from app.services.currency import convert_currency, EXCHANGE_RATES, CURRENCY_SYMBOLS


# International Market Profiles with Duty & VAT Refund Parameters
COUNTRY_MARKET_PROFILES = [
    {
        "code": "US",
        "country": "United States",
        "flag": "🇺🇸",
        "currency": "USD",
        "retailer_example": "Amazon US / B&H",
        "price_factor": 1.0, # Baseline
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
        "retailer_example": "Amazon JP / Yodobashi",
        "price_factor": 0.82, # Often 15-20% cheaper on electronics/cameras
        "avg_shipping_usd": 28.0,
        "import_duty_pct": 0.0, # WTO ITA-1 zero duty on tech
        "vat_refund_pct": 10.0, # 10% Japan consumption tax refund
        "is_domestic_baseline": False,
    },
    {
        "code": "DE",
        "country": "Germany (EU)",
        "flag": "🇩🇪",
        "currency": "EUR",
        "retailer_example": "Amazon DE / Mindfactory",
        "price_factor": 0.94,
        "avg_shipping_usd": 32.0,
        "import_duty_pct": 2.5,
        "vat_refund_pct": 19.0, # 19% MwSt VAT refund for exports
        "is_domestic_baseline": False,
    },
    {
        "code": "GB",
        "country": "United Kingdom",
        "flag": "🇬🇧",
        "currency": "GBP",
        "retailer_example": "Amazon UK / Currys",
        "price_factor": 1.05,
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
        "retailer_example": "Amazon IN / Flipkart",
        "price_factor": 1.15, # Import tariffs in domestic market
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
        "retailer_example": "Amazon CA / Canada Computers",
        "price_factor": 0.98,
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
        "retailer_example": "Amazon AU / JB Hi-Fi",
        "price_factor": 1.08,
        "avg_shipping_usd": 38.0,
        "import_duty_pct": 5.0,
        "vat_refund_pct": 10.0,
        "is_domestic_baseline": False,
    }
]


def unavailable_geo_arbitrage(user_currency: str, reason: str) -> Dict[str, Any]:
    """The radar's shape for a product it cannot model (e.g. its price has no exchange rate to USD): no markets, no figures, the reason."""
    return {
        "has_arbitrage": False,
        "available": False,
        "user_currency": user_currency,
        "local_baseline_cost": None,
        "best_global_market": None,
        "best_global_flag": None,
        "best_landed_cost": None,
        "max_global_savings": 0.0,
        "max_global_savings_pct": 0.0,
        "actionable_insight": reason,
        "markets": [],
        "is_estimate": True,
        "disclaimer": "Not modelled: the radar needs the price in a currency with a known exchange rate.",
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }


def calculate_geo_arbitrage(
    product_title: str,
    base_price_usd: float,
    user_currency: str = "USD",
    category: str = ""
) -> Dict[str, Any]:
    """
    Computes real-time cross-border international price arbitrage across 7 major markets,
    factoring in FX exchange rates, international shipping, customs duties, and VAT refunds.
    """
    if not base_price_usd or base_price_usd <= 0:
        raise ValueError("A real scraped price is required (no placeholder price is assumed).")

    # These foreign-market prices are NOT scraped: they are a model (a per-country price factor applied to the
    # real domestic price). No random/hash jitter is added, and the result is labelled as an estimate below.
    variance_factor = 1.0

    # Baseline domestic price in user currency. The model runs in USD, so a display currency with no exchange rate is reported in USD
    # (and says so in `user_currency`) instead of presenting USD amounts under that currency's name.
    user_currency = (user_currency or "USD").upper().strip()
    local_baseline_user_curr = convert_currency(base_price_usd, "USD", user_currency)
    if local_baseline_user_curr is None:
        user_currency = "USD"
        local_baseline_user_curr = convert_currency(base_price_usd, "USD", "USD")

    markets: List[Dict[str, Any]] = []

    for m in COUNTRY_MARKET_PROFILES:
        code = m["code"]
        curr = m["currency"]
        flag = m["flag"]
        country = m["country"]
        retailer = m["retailer_example"]

        # Base market price in native currency
        native_rate = EXCHANGE_RATES.get(curr)
        if not native_rate or native_rate <= 0:
            continue    # a market whose currency has no rate cannot be modelled (an unknown code used to count as 1.0 USD)
        native_price_raw = (base_price_usd * m["price_factor"] * variance_factor) * native_rate
        native_price = round(native_price_raw, 0 if curr in ["JPY", "INR", "KRW"] else 2)

        # Converted base price in USD and user currency
        base_in_usd = native_price_raw / native_rate
        base_in_user_curr = convert_currency(base_in_usd, "USD", user_currency)

        # Calculate VAT / Tourist Tax Refund deduction
        vat_pct = m["vat_refund_pct"]
        vat_savings_usd = round(base_in_usd * (vat_pct / 100.0), 2)
        vat_savings_user_curr = convert_currency(vat_savings_usd, "USD", user_currency)

        # Shipping & Import Duty
        shipping_usd = m["avg_shipping_usd"]
        shipping_user_curr = convert_currency(shipping_usd, "USD", user_currency)

        duty_pct = m["import_duty_pct"]
        duty_usd = round((base_in_usd - vat_savings_usd) * (duty_pct / 100.0), 2)
        duty_user_curr = convert_currency(duty_usd, "USD", user_currency)

        # Total Landed Import Cost
        total_landed_usd = round((base_in_usd - vat_savings_usd) + shipping_usd + duty_usd, 2)
        total_landed_user_curr = convert_currency(total_landed_usd, "USD", user_currency)

        # Net Savings vs Local Baseline
        net_savings_user_curr = round(local_baseline_user_curr - total_landed_user_curr, 2)
        net_savings_pct = round((net_savings_user_curr / local_baseline_user_curr) * 100.0, 1) if local_baseline_user_curr > 0 else 0.0

        is_cheaper = net_savings_user_curr > 5.0 # At least $5+ savings to be worth importing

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
            "duty_note": "WTO ITA-1 Duty-Free" if duty_pct == 0.0 else f"{duty_pct}% Est. Tariff",
            "vat_note": f"{vat_pct}% VAT Refund" if vat_pct > 0 else "No VAT Refund",
        })

    if not markets:
        return unavailable_geo_arbitrage(user_currency, "No market could be modelled: none of the market currencies has an exchange rate.")

    # Sort markets by total landed cost
    sorted_markets = sorted(markets, key=lambda x: x["total_landed_cost"])
    best_market = sorted_markets[0]
    if best_market["is_cheaper_than_local"]:
        best_market["is_best_global_deal"] = True

    has_arbitrage = best_market["is_cheaper_than_local"]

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
            f"Estimate: importing from {best_market['flag']} {best_market['country_name']} ({best_market['retailer']}) may save "
            f"{CURRENCY_SYMBOLS.get(user_currency, user_currency + ' ')}{best_market['net_savings_amount']:.2f} ({best_market['net_savings_pct']}%) "
            f"after freight and customs (modelled, not a live quote)."
        ) if has_arbitrage else "Domestic pricing is currently the most cost-effective option after global freight.",
        "markets": sorted_markets,
        "is_estimate": True,
        "disclaimer": "Foreign-market prices are modelled from the domestic price and typical country price factors, "
                      "not scraped from those stores. Verify at the retailer before importing.",
        "calculated_at": datetime.now(timezone.utc).isoformat()
    }
