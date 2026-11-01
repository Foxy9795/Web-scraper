import logging
import re
import time
import httpx
from typing import Dict, Iterable, Optional, Any, Tuple

logger = logging.getLogger("pricehound.currency")

# In-memory FX cache with TTL (1 hour = 3600s)
_FX_CACHE_TIMESTAMP: float = 0.0
_FX_CACHE_TTL_SECONDS: float = 3600.0
_FX_IS_LIVE: bool = False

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
    "CZK": "Kč",
    "HUF": "Ft",
    "RON": "lei",
    "KWD": "KD ",
    "QAR": "QR ",
    "ARS": "AR$",
    "CLP": "CLP ",
    "COP": "COP ",
    "UAH": "₴",
}


async def fetch_live_exchange_rates(force: bool = False) -> Dict[str, float]:
    """
    Fetches genuine real-time FX exchange rates from public authoritative endpoints
    (open.er-api.com and Frankfurter) with automatic fallback and in-memory TTL caching.
    """
    global _FX_CACHE_TIMESTAMP, _FX_IS_LIVE

    # Return cached rates if within TTL
    if not force and time.time() - _FX_CACHE_TIMESTAMP < _FX_CACHE_TTL_SECONDS and _FX_CACHE_TIMESTAMP > 0:
        return EXCHANGE_RATES


    urls = [
        "https://open.er-api.com/v6/latest/USD",
        "https://api.frankfurter.dev/v1/latest?base=USD",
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
                        _FX_IS_LIVE = True
                        logger.info(f"Successfully updated live FX rates for {len(EXCHANGE_RATES)} currencies from {url}")
                        return EXCHANGE_RATES

            except Exception as e:
                logger.debug(f"FX fetch from {url} failed: {e}")

    logger.warning("Live FX endpoints unreachable; using authoritative baseline table.")
    _FX_CACHE_TIMESTAMP = time.time()  # Prevent hammering on transient network fails
    _FX_IS_LIVE = False
    return EXCHANGE_RATES


_FX_FILE = "fx_rates.json"


def load_saved_exchange_rates() -> bool:
    """Start from the last good live fetch (saved in the data dir) instead of the dated baseline table. True when a saved file was used."""
    global _FX_CACHE_TIMESTAMP, _FX_IS_LIVE
    import json
    from app.core.config import settings
    try:
        with open(settings.data_path(_FX_FILE), encoding="utf-8") as fh:
            saved = json.load(fh)
        rates = saved.get("rates") or {}
        if len(rates) < 10 or not isinstance(saved.get("fetched_at"), (int, float)):
            return False
        for curr, rate in rates.items():
            if isinstance(rate, (int, float)) and rate > 0:
                EXCHANGE_RATES[str(curr).upper()] = float(rate)
        _FX_CACHE_TIMESTAMP = float(saved["fetched_at"])
        _FX_IS_LIVE = True
        return True
    except (OSError, ValueError):
        return False


async def refresh_exchange_rates() -> bool:
    """Fetch live rates now and remember them for the next start. False when every endpoint was unreachable (the previous rates stay)."""
    import json
    from app.core.config import settings
    await fetch_live_exchange_rates(force=True)
    if not _FX_IS_LIVE:
        return False
    try:
        with open(settings.data_path(_FX_FILE), "w", encoding="utf-8") as fh:
            json.dump({"fetched_at": _FX_CACHE_TIMESTAMP, "rates": EXCHANGE_RATES}, fh)
    except OSError:
        logger.warning("Could not save the exchange rates", exc_info=True)
    return True


def get_current_exchange_rates() -> Dict[str, float]:
    """Returns the current exchange rate dictionary."""
    return EXCHANGE_RATES


def get_exchange_rate_metadata() -> Dict[str, Any]:
    """Returns metadata about the FX rates, including live status and cache timestamp."""
    return {
        "is_live": _FX_IS_LIVE,
        "last_updated": _FX_CACHE_TIMESTAMP if _FX_CACHE_TIMESTAMP > 0 else None,
        "ttl_seconds": _FX_CACHE_TTL_SECONDS,
        "source": "live_fx_api" if _FX_IS_LIVE else "authoritative_baseline_table",
        "currency_count": len(EXCHANGE_RATES)
    }


# Codes already reported as having no rate (one warning per code, not one per price).
_WARNED_NO_RATE: set = set()


def get_exchange_rate(currency: Optional[str]) -> Optional[float]:
    """Units of `currency` per 1 USD, or None when no rate is known (never a placeholder 1.0)."""
    code = (currency or "USD").upper().strip()
    rate = EXCHANGE_RATES.get(code)
    if rate is None or rate <= 0:
        return None
    return rate


def has_exchange_rate(currency: Optional[str]) -> bool:
    return get_exchange_rate(currency) is not None


STORAGE_MAX_RATE_AGE_HOURS = 48


def rates_fresh_enough_to_store(max_age_hours: float = STORAGE_MAX_RATE_AGE_HOURS) -> bool:
    """True only when the rates in use were fetched live within `max_age_hours`. The built-in table is dated (INR 86.85, mid-2025) and a saved file can be weeks old: such rates are fine
    for a labelled display figure but must never turn into a STORED price."""
    import time
    return bool(_FX_IS_LIVE) and _FX_CACHE_TIMESTAMP > 0 and (time.time() - _FX_CACHE_TIMESTAMP) <= max_age_hours * 3600


def convert_for_storage(amount: float, from_currency: str, to_currency: str) -> Optional[float]:
    """`convert_currency`, but None unless the rates are fresh (see `rates_fresh_enough_to_store`): a price that is saved must not rest on a stale or built-in rate."""
    if (from_currency or "").upper().strip() == (to_currency or "").upper().strip():
        return convert_currency(amount, from_currency, to_currency)
    return convert_currency(amount, from_currency, to_currency) if rates_fresh_enough_to_store() else None


def convert_currency(amount: float, from_currency: str, to_currency: str) -> Optional[float]:
    """
    Converts a price amount from one currency to another using the live rates (or the baseline table when offline).

    Returns None when either currency has no known rate: an unknown code used to fall back to a rate of 1.0, which turned e.g. a
    RUB price into the same number of dollars. Callers must treat None as "cannot compare / cannot convert" and show the native
    price in its own currency (see `convert_or_native`), never substitute a number. A non-positive or missing amount gives 0.0 and
    the same currency on both sides returns the amount unchanged, neither of which needs a rate.
    """
    if not amount or amount <= 0:
        return 0.0

    from_curr = (from_currency or "USD").upper().strip()
    to_curr = (to_currency or "USD").upper().strip()

    if from_curr == to_curr:
        return round(amount, 2)

    from_rate = get_exchange_rate(from_curr)
    to_rate = get_exchange_rate(to_curr)

    if from_rate is None or to_rate is None:
        for code, rate in ((from_curr, from_rate), (to_curr, to_rate)):
            if rate is None and code not in _WARNED_NO_RATE:
                _WARNED_NO_RATE.add(code)
                logger.warning(f"[CurrencyWarning] No exchange rate for currency code '{code}'; amounts in it are not converted.")
        return None

    # Convert to USD first, then to target currency
    usd_amount = amount / from_rate
    target_amount = usd_amount * to_rate

    return round(target_amount, 2)


def display_currency_for(listing_currencies: Iterable[Optional[str]], requested: Optional[str]) -> Tuple[str, bool]:
    """
    (currency to present figures in, whether it is the requested one). The requested currency is used as long as at least one listing
    converts to it. When none does (every listing is quoted in a currency with no exchange rate to it, e.g. a RUB-only product viewed
    in USD) the figures are given in the currency most of the listings are quoted in, so they are native amounts with a true label
    instead of numbers converted at an invented rate.
    """
    wanted = (requested or "USD").upper().strip()
    codes = [(c or "USD").upper().strip() for c in listing_currencies]
    if not codes or any(convert_currency(1.0, code, wanted) is not None for code in codes):
        return wanted, True
    counts: Dict[str, int] = {}
    for code in codes:
        counts[code] = counts.get(code, 0) + 1
    return max(counts, key=lambda code: counts[code]), False     # ties keep the first listing's currency


def convert_or_native(amount: Optional[float], from_currency: Optional[str], to_currency: Optional[str]) -> Tuple[Optional[float], str]:
    """
    (value, currency the value is expressed in): the converted amount in `to_currency` when a rate exists, otherwise the
    unconverted amount in its own currency. Use it where a number must be shown and the label has to stay true.
    """
    source = (from_currency or "USD").upper().strip()
    target = (to_currency or "USD").upper().strip()
    if amount is None:
        return None, target
    converted = convert_currency(amount, source, target)
    if converted is None:
        return amount, source
    return converted, target


_SHOWN_WITHOUT_DECIMALS = frozenset({"JPY", "KRW", "VND", "IDR"})   # ISO gives IDR two decimals, but no store shows them


def minor_unit_digits(code: str) -> int:
    """Decimal places a price in ``code`` is shown with: 0 for yen/won/dong/rupiah-style currencies, 3 for dinars and rials (KWD, BHD, OMR, JOD, TND), else 2.
    The ISO 4217 table comes from py-moneyed; a code it does not know falls back to 2."""
    code = (code or "").upper()
    if code in _SHOWN_WITHOUT_DECIMALS:
        return 0
    try:
        from moneyed import get_currency
        return len(str(get_currency(code).sub_unit)) - 1
    except Exception:
        return 2


def format_currency_amount(amount: Optional[float], currency: str = "USD") -> str:
    """
    Formats a numeric price into a localized currency string with proper symbol.
    Handles None and negative numbers gracefully.
    """
    curr = (currency or "USD").upper().strip()
    symbol = CURRENCY_SYMBOLS.get(curr, f"{curr} ")
    digits = minor_unit_digits(curr)

    if amount is None:
        return f"{symbol}{0:.{digits}f}"

    is_negative = amount < 0
    abs_amount = abs(amount)

    formatted = f"{symbol}{abs_amount:,.{digits}f}"

    return f"-{formatted}" if is_negative else formatted


format_price_with_symbol = format_currency_amount


_CCTLD_CURRENCY = {
    **dict.fromkeys(("de", "fr", "es", "it", "nl", "be", "at", "ie", "fi", "pt", "gr", "lu", "sk", "si", "ee", "lv", "lt", "hr", "cy", "mt"), "EUR"),
    "ae": "AED", "sa": "SAR", "qa": "QAR", "kw": "KWD", "bh": "BHD", "om": "OMR", "eg": "EGP", "pk": "PKR", "bd": "BDT", "lk": "LKR",
    "ng": "NGN", "za": "ZAR", "ke": "KES", "tr": "TRY", "il": "ILS", "th": "THB", "vn": "VND", "id": "IDR", "my": "MYR", "ph": "PHP",
    "sg": "SGD", "hk": "HKD", "tw": "TWD", "kr": "KRW", "cn": "CNY", "mx": "MXN", "br": "BRL", "ar": "ARS", "cl": "CLP", "pe": "PEN",
    "pl": "PLN", "cz": "CZK", "hu": "HUF", "ro": "RON", "bg": "BGN", "dk": "DKK", "se": "SEK", "no": "NOK", "ch": "CHF", "uk": "GBP",
    "nz": "NZD", "au": "AUD", "ca": "CAD", "in": "INR", "jp": "JPY",
}
_SUBDOMAIN_CURRENCY = {"uae": "AED", "ksa": "SAR", "sa": "SAR", "in": "INR", "uk": "GBP", "au": "AUD", "ca": "CAD", "eu": "EUR", "sg": "SGD", "hk": "HKD"}


def infer_currency_from_domain_or_text(domain: str, raw_text: str = "") -> str:
    """
    Infers the correct currency based on top-level domain and DOM currency symbols/text.
    """
    dom = (domain or "").lower()
    text = (raw_text or "").upper()

    if dom == "taobao.com" or dom.endswith((".taobao.com", ".tmall.com", ".jd.com", ".1688.com")) or dom in ("tmall.com", "jd.com", "1688.com"):
        return "CNY"   # the yen-like sign on these shops is the yuan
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

    # Country-code domains and country subdomains (amazon.sa, uae.sharafdg.com, in.puma.com, shop.com.br ...) before any silent USD default.
    labels = [part for part in dom.split(".") if part]
    if len(labels) >= 2:
        tld = labels[-1]
        if tld in ("com", "co", "net", "org") and len(labels) >= 3 and len(labels[-2]) == 2:
            tld = labels[-2]          # example.com.br / example.co.za
        if tld in _CCTLD_CURRENCY:
            return _CCTLD_CURRENCY[tld]
        if len(labels) >= 3 and labels[0] in _SUBDOMAIN_CURRENCY:
            return _SUBDOMAIN_CURRENCY[labels[0]]

    # Secondary text / symbol inspection
    # Codes are matched as whole words (a bare substring test matched "RS." in "RUNNERS." and "EUR" in "NEURO").
    if "₹" in text or re.search(r"\b(?:RS\.|INR)(?![A-Z])", text):
        return "INR"
    if "£" in text or re.search(r"\bGBP\b", text):
        return "GBP"
    if "€" in text or re.search(r"\bEUR\b", text):
        return "EUR"
    if "¥" in text or re.search(r"\b(?:JPY|RMB|CNY)\b", text):
        return "JPY"

    # A .com store the registry lists as Indian (bewakoof.com, theitdepot.com, havells.com ...) prices in rupees, not dollars.
    try:
        from app.services.store_registry import find_store_by_domain
        store = find_store_by_domain(dom)
        if store and str(getattr(store.get("country"), "value", store.get("country"))) == "IN":
            return "INR"
    except Exception:
        logger.debug("currency.infer_currency_from_domain_or_text: ignored error", exc_info=True)

    return "USD"


format_price = format_currency_amount
DEFAULT_EXCHANGE_RATES = EXCHANGE_RATES


class CurrencyService:
    def __init__(self):
        self._rates_cache = EXCHANGE_RATES

    def get_rate(self, currency: str) -> Optional[float]:
        """Units per USD, or None for a currency with no known rate (never a placeholder 1.0)."""
        rate = self._rates_cache.get((currency or "").upper().strip())
        return rate if rate and rate > 0 else None

    def convert(self, amount: float, from_curr: str, to_curr: str) -> Optional[float]:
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


_EXPLICIT_CODE_RE = re.compile(r"(?<![A-Za-z])(USD|EUR|GBP|INR|JPY|CAD|AUD|CHF|SEK|PLN|BRL|MXN|AED|SAR|SGD|NZD)(?![A-Za-z])")


def explicit_currency(price_text: str) -> Optional[str]:
    """The currency a price's own text states: an ISO code ("USD19.87", "EUR 189,00"), or an unambiguous symbol (£ € ₹). None when it only
    says "$" or "¥" (several currencies) or nothing: callers then keep what the store/domain implies. Used where a store localises prices
    by session (Amazon shows USD on amazon.co.uk to some visitors), so a domain default would mislabel the number."""
    text = price_text or ""
    m = _EXPLICIT_CODE_RE.search(text.upper().replace(" ", " "))
    if m:
        return m.group(1)
    for symbol, code in (("£", "GBP"), ("€", "EUR"), ("₹", "INR")):
        if symbol in text:
            return code
    return None
