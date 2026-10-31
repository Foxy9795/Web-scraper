"""The ISO country a store sells from, taken from its domain (the stored `Store.country` only knows US / IN / GLOBAL, and "GLOBAL"[:2] is Greenland)."""
from typing import Optional

_CCTLD = {
    "in": "IN", "au": "AU", "nz": "NZ", "ca": "CA", "de": "DE", "fr": "FR", "it": "IT", "es": "ES", "nl": "NL", "jp": "JP", "sg": "SG", "ae": "AE",
    "uk": "GB", "ie": "IE", "se": "SE", "no": "NO", "dk": "DK", "fi": "FI", "pl": "PL", "pt": "PT", "at": "AT", "ch": "CH", "be": "BE", "br": "BR",
    "mx": "MX", "kr": "KR", "cn": "CN", "hk": "HK", "tw": "TW", "za": "ZA", "tr": "TR", "ru": "RU", "sa": "SA", "my": "MY", "th": "TH", "id": "ID",
    "ph": "PH", "vn": "VN", "cz": "CZ", "hu": "HU", "gr": "GR", "ro": "RO",
}
_US_DOT_COM = ("amazon.com", "walmart.com", "target.com", "newegg.com", "bestbuy.com", "bhphotovideo.com", "ebay.com", "costco.com", "microcenter.com", "adorama.com")


_KNOWN_DOMAIN_COUNTRY = {"ldlc.com": "FR", "materiel.net": "FR", "alternate.de": "DE", "ldlc.pro": "FR", "mindfactory.de": "DE", "digitec.ch": "CH", "ozon.ru": "RU"}


def store_country_code(domain: Optional[str], stored: Optional[str] = None) -> Optional[str]:
    """Two-letter country for a store, or None when it cannot be told (a global .com shop must not be guessed to be American)."""
    d = (domain or "").lower().strip().removeprefix("www.")
    if not d:
        return None
    if d in _KNOWN_DOMAIN_COUNTRY:
        return _KNOWN_DOMAIN_COUNTRY[d]
    if d.endswith(_US_DOT_COM):
        return "US"
    parts = d.split(".")
    if len(parts) >= 2 and parts[-1] in _CCTLD:
        return _CCTLD[parts[-1]]
    code = (stored or "").upper()
    return code if code in ("US", "IN") else None       # the registry's own US / IN tag; GLOBAL (or nothing) stays unknown
