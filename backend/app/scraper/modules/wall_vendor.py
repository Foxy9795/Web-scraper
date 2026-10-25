"""
Wall fingerprinter: which bot-protection vendor produced a block or challenge page.

The cascade uses the answer to pick the fetch tool with the best measured record against THAT vendor (scraper/browser_tools.py VENDOR_FIRST), instead of one
global order. Detection reads only what a refused response already contains (body text/markup, optional headers and cookie names); it sends nothing.
"""
import re
from typing import Dict, Iterable, Optional

AKAMAI = "akamai"
CLOUDFLARE = "cloudflare"
DATADOME = "datadome"
PERIMETERX = "perimeterx"
IMPERVA = "imperva"
KASADA = "kasada"
UNKNOWN = "unknown"

# (vendor, regex over the lower-cased body). Order matters: the most specific signatures first.
_BODY = [
    (PERIMETERX, re.compile(r"px-captcha|_pxhd|perimeterx|human security|/px/captcha|press & hold|press and hold")),
    (DATADOME, re.compile(r"datadome|dd_cookie_test|captcha-delivery\.com|geo\.captcha-delivery")),
    (IMPERVA, re.compile(r"incapsula|_incapsula_resource|imperva|pardon our interruption|visid_incap")),
    (KASADA, re.compile(r"ips\.js|x-kpsdk|kasada")),
    (CLOUDFLARE, re.compile(r"cf-chl|cf_chl_opt|just a moment|attention required! \| cloudflare|cdn-cgi/challenge-platform|cloudflare ray id|checking your browser before")),
    (AKAMAI, re.compile(r"errors\.edgesuite\.net|you don't have permission to access|reference #[0-9a-f]+\.[0-9a-f]+\.|_abck|akamai|bm-verify|ak_bmsc")),
]
_HEADER = {
    "server": [(AKAMAI, "akamaighost"), (CLOUDFLARE, "cloudflare")],
    "cf-ray": [(CLOUDFLARE, "")],
    "x-datadome": [(DATADOME, "")],
    "x-iinfo": [(IMPERVA, "")],
    "x-px-block": [(PERIMETERX, "")],
}
_COOKIE = [(AKAMAI, ("_abck", "bm_sz", "ak_bmsc", "bm_sv")), (CLOUDFLARE, ("__cf_bm", "cf_clearance")), (PERIMETERX, ("_px", "_pxhd", "_pxvid")),
           (DATADOME, ("datadome",)), (IMPERVA, ("incap_ses", "visid_incap", "nlbi_"))]


def detect(body: str = "", headers: Optional[Dict[str, str]] = None, cookie_names: Iterable[str] = ()) -> str:
    """The vendor whose signature the response carries, or "unknown". A body signature wins over weaker header/cookie hints."""
    text = (body or "")[:80_000].lower()
    for vendor, rx in _BODY:
        if rx.search(text):
            return vendor
    for name, value in (headers or {}).items():
        for vendor, needle in _HEADER.get(name.lower(), []):
            if needle in str(value).lower():
                return vendor
    names = " ".join(n.lower() for n in cookie_names)
    for vendor, prefixes in _COOKIE:
        if any(p in names for p in prefixes):
            return vendor
    return UNKNOWN
