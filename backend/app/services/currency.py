import logging
import re
import time
import httpx
from typing import Dict, Optional, Tuple

logger = logging.getLogger("pricehound.currency")

# In-memory FX cache with TTL (1 hour = 3600s)
_FX_CACHE_TIMESTAMP: float = 0.0
_FX_CACHE_TTL_SECONDS: float = 3600.0

# Authoritative 60+ ISO Currency Baselines (USD as base: 1 USD = X Currency)
EXCHANGE_RATES: Dict[str, float] = {
    "USD": 1.0,
    "INR": 86.85,
    "EUR": 0.925,
    "GBP": 0.789,
    "CAD": 1.378,
    "AUD": 1.542,
    "JPY": 154.60,
    "SGD": 1.348,
    "AED": 3.673,
    "CNY": 7.255,
    "CHF": 0.884,
    "NZD": 1.662,
    "HKD": 7.785,
    "SEK": 10.68,
    "KRW": 1395.0,
    "BRL": 5.58,
    "MXN": 18.45,
    "ZAR": 18.25,
    "SAR": 3.751,
    "THB": 36.80,
    "TRY": 34.20,
    "TWD": 32.40,
    "PLN": 3.98,
    "NOK": 10.85,
    "DKK": 6.90,
    "HUF": 368.5,
    "CZK": 23.40,
    "ILS": 3.72,
    "CLP": 945.0,
    "PHP": 58.60,
    "MYR": 4.42,
    "IDR": 16250.0,
    "VND": 25400.0,
    "COP": 4120.0,
    "PEN": 3.78,
    "EGP": 48.60,
    "QAR": 3.64,
    "KWD": 0.308,
    "BHD": 0.377,
    "OMR": 0.385,
    "PKR": 278.5,
    "BDT": 119.8,
    "LKR": 298.0,
    "NGN": 1560.0,
    "KES": 129.5,
    "GHS": 15.80,
    "MAD": 9.92,
    "UAH": 41.20,
    "KZT": 482.0,
    "BGN": 1.81,
    "RON": 4.60,
    "RSD": 108.5,
    "ISK": 138.0,
    "JOD": 0.709,
    "CRC": 518.0,
    "UYU": 40.5,
    "DZD": 133.5,
    "IQD": 1310.0,
    "TND": 3.12,
    "ARS": 980.0,
}

# ISO Currency symbol mapping for display
CURRENCY_SYMBOLS: Dict[str, str] = {
    "USD": "$",
    "INR": "₹",
    "EUR": "€",
    "GBP": "£",
    "CAD": "CA$",
    "AUD": "A$",
    "JPY": "¥",
    "SGD": "S$",
    "AED": "AED ",
    "CNY": "¥",
    "CHF": "CHF ",
    "NZD": "NZ$",
    "HKD": "HK$",
    "SEK": "kr",
    "KRW": "₩",
    "BRL": "R$",
    "MXN": "Mex$",
    "ZAR": "R",
    "SAR": "SR ",
    "THB": "฿",
    "TRY": "₺",
    "TWD": "NT$",
    "PLN": "zł",
    "NOK": "kr",
    "DKK": "kr",
    "ILS": "₪",
    "PHP": "₱",
    "MYR": "RM",
    "IDR": "Rp",
    "VND": "₫",
    "EGP": "E£",
    "PKR": "Rs",
    "BDT": "৳",
    "NGN": "₦",
}


async def fetch_live_exchange_rates(force: bool = False) -> Dict[str, float]:
    """
    Fetches genuine real-time FX exchange rates from public authoritative endpoints
    (open.er-api.com and Frankfurter) with automatic fallback and in-memory TTL caching.
    """
    global _FX_CACHE_TIMESTAMP

    # Return cached rates if within TTL
    if not force and time.time() - _FX_CACHE_TIMESTAMP < _FX_CACHE_TTL_SECONDS and _FX_CACHE_TIMESTAMP > 0:
        return EXCHANGE_RATES


    urls = [
        "https://open.er-api.com/v6/latest/USD",
        "https://api.frankfurter.app/latest?from=USD",
    ]

    async with httpx.AsyncClient(timeout=8.0) as client:
        for url in urls:
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    rates = data.get("rates", {})
                    if rates and len(rates) >= 2:
                        # Update live rates for all tracked currencies
                        for curr, rate in rates.items():
                            if isinstance(rate, (int, float)) and rate > 0:
                                EXCHANGE_RATES[curr.upper()] = float(rate)

                        _FX_CACHE_TIMESTAMP = time.time()
                        logger.info(f"Successfully updated live FX rates for {len(EXCHANGE_RATES)} currencies from {url}")
                        return EXCHANGE_RATES

            except Exception as e:
                logger.debug(f"FX fetch from {url} failed: {e}")

    logger.warning("Live FX endpoints unreachable; using authoritative baseline table.")
    _FX_CACHE_TIMESTAMP = time.time()  # Prevent hammering on transient network fails
    return EXCHANGE_RATES


def get_current_exchange_rates() -> Dict[str, float]:
    """Returns the current exchange rate dictionary."""
    return EXCHANGE_RATES


CURRENCY_ALIASES: Dict[str, str] = {
    "RMB": "CNY",
    "RS": "INR",
    "RS.": "INR",
    "RUPEE": "INR",
    "RUPEES": "INR",
    "YEN": "JPY",
    "POUND": "GBP",
    "POUNDS": "GBP",
    "EURO": "EUR",
    "EUROS": "EUR",
    "CAN": "CAD",
    "AUS": "AUD",
    "US": "USD",
    "USD$": "USD",
    "UK": "GBP",
}


def normalize_currency_code(currency: str) -> str:
    if not currency:
        return "USD"
    clean = re.sub(r"[^A-Z]", "", currency.upper().strip())
    if not clean:
        return "USD"
    return CURRENCY_ALIASES.get(clean, clean)


def convert_currency(amount: Optional[float], from_currency: str, to_currency: str, strict: bool = False) -> Optional[float]:
    """
    Converts a price amount from one currency to another using authoritative real-time rates.
    Handles currency normalization, aliases, and refuses misleading 1:1 fallback when FX rates
    are unresolvable between distinct currencies.
    """
    if amount is None or amount <= 0:
        return 0.0 if not strict else None

    from_curr = normalize_currency_code(from_currency)
    to_curr = normalize_currency_code(to_currency)

    if from_curr == to_curr:
        return round(amount, 2)

    from_known = from_curr in EXCHANGE_RATES
    to_known = to_curr in EXCHANGE_RATES

    if not from_known or not to_known:
        logger.warning(
            f"Unrecognized FX currency code or missing exchange rate: "
            f"from='{from_currency}' (normalized='{from_curr}', known={from_known}), "
            f"to='{to_currency}' (normalized='{to_curr}', known={to_known}). Refusing 1:1 fallback."
        )
        return None

    from_rate = EXCHANGE_RATES[from_curr]
    to_rate = EXCHANGE_RATES[to_curr]

    if not from_rate or from_rate <= 0 or not to_rate or to_rate <= 0:
        return None

    # Convert to USD first, then to target currency
    usd_amount = amount / from_rate
    target_amount = usd_amount * to_rate

    return round(target_amount, 2)


def format_currency_amount(amount: float, currency: str = "USD") -> str:
    """
    Formats a numeric price into a localized currency string with proper symbol.
    """
    curr = (currency or "USD").upper().strip()
    symbol = CURRENCY_SYMBOLS.get(curr, f"{curr} ")

    if curr in ["JPY", "KRW", "VND", "IDR"]:
        return f"{symbol}{int(round(amount)):,}"
    elif curr == "INR":
        return f"{symbol}{amount:,.2f}"
    else:
        return f"{symbol}{amount:,.2f}"


format_price_with_symbol = format_currency_amount


def infer_currency_from_domain_or_text(domain: str, raw_text: str = "") -> str:
    """
    Infers the correct currency based on top-level domain and DOM currency symbols/text.
    """
    dom = (domain or "").lower()
    text = (raw_text or "").upper()

    if (
        dom.endswith(".in")
        or "amazon.in" in dom
        or "flipkart.com" in dom
        or "myntra.com" in dom
        or "croma.com" in dom
        or "ajio.com" in dom
        or "reliancedigital.in" in dom
    ):
        return "INR"
    if dom.endswith(".co.uk") or "amazon.co.uk" in dom or "currys.co.uk" in dom or "argos.co.uk" in dom:
        return "GBP"
    if (
        dom.endswith(".de")
        or dom.endswith(".fr")
        or dom.endswith(".es")
        or dom.endswith(".it")
        or dom.endswith(".nl")
        or "amazon.de" in dom
        or "amazon.fr" in dom
        or "amazon.es" in dom
        or "amazon.it" in dom
        or "fnac.com" in dom
        or "boulanger.com" in dom
        or "cdiscount.com" in dom
        or "darty.com" in dom
        or "mediamarkt." in dom
        or "otto.de" in dom
    ):
        return "EUR"
    if dom.endswith(".ca") or "amazon.ca" in dom:
        return "CAD"
    if dom.endswith(".com.au") or "amazon.com.au" in dom:
        return "AUD"
    if dom.endswith(".jp") or "amazon.co.jp" in dom or "yodobashi.com" in dom or "biccamera.com" in dom:
        return "JPY"

    # Secondary text / symbol inspection
    if "₹" in text or "RS." in text or "INR" in text:
        return "INR"
    if "£" in text or "GBP" in text:
        return "GBP"
    if "€" in text or "EUR" in text:
        return "EUR"
    if "¥" in text or "JPY" in text or "RMB" in text or "CNY" in text:
        return "JPY"

    return "USD"


format_price = format_currency_amount
DEFAULT_EXCHANGE_RATES = EXCHANGE_RATES


class CurrencyService:
    def __init__(self):
        self._rates_cache = EXCHANGE_RATES

    def get_rate(self, currency: str) -> float:
        return self._rates_cache.get(currency.upper(), 1.0)

    def convert(self, amount: float, from_curr: str, to_curr: str) -> float:
        return convert_currency(amount, from_curr, to_curr)

    def format(self, amount: float, currency: str = "USD") -> str:
        return format_currency_amount(amount, currency)

    def infer(self, domain: str, raw_text: str = "") -> str:
        return infer_currency_from_domain_or_text(domain, raw_text)

    async def fetch_rates(self) -> Dict[str, float]:
        return await fetch_live_exchange_rates()

    async def refresh_rates_from_api(self, db_session=None) -> bool:
        rates = await fetch_live_exchange_rates(force=True)
        if rates:
            self._rates_cache.update(rates)
            return True
        return False



currency_service = CurrencyService()


