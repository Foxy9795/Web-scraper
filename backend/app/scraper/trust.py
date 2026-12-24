"""
trust.py — the single gate every scraped result must pass before the cascade accepts it.

Principle: a price is only stored if it came from the product page itself (or the store's own API) and is
internally consistent. "Unknown" beats a guess. Nothing in here invents a value; it only rejects or *removes*
fields (e.g. an implausible MRP) that cannot be trusted.

Provenance tiers (`ScrapedData.price_source`):
  PAGE_STRUCTURED   JSON-LD / microdata / embedded state read from the product page
  PAGE_DOM          store parser or DOM heuristics on the product page
  OFFICIAL_API      the retailer's own product/pricing endpoint
  SEARCH_CARD       a card on the retailer's own search page (needs a verified product identity)
  THIRD_PARTY_READER the product page read through a third-party reader (needs a title/slug match)
  SEARCH_SNIPPET    text from a public search engine result — never accepted as a price
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import parse_qs, urlparse, unquote

logger = logging.getLogger("pricehound.trust")

PAGE_STRUCTURED = "PAGE_STRUCTURED"
PAGE_DOM = "PAGE_DOM"
OFFICIAL_API = "OFFICIAL_API"
SEARCH_CARD = "SEARCH_CARD"
THIRD_PARTY_READER = "THIRD_PARTY_READER"
SEARCH_SNIPPET = "SEARCH_SNIPPET"

TRUSTED_PAGE_SOURCES = {PAGE_STRUCTURED, PAGE_DOM, OFFICIAL_API}
NEEDS_IDENTITY_SOURCES = {SEARCH_CARD, THIRD_PARTY_READER}

# Titles that describe a page, not a product. Compared against the whole normalised title.
_GENERIC_TITLE_RE = re.compile(
    r"^(?:home(?:page)?|welcome|sale|shop(?: now| all| new arrivals)?|new arrivals|official (?:site|store|website)|"
    r"online shopping|best sellers?|deals?|categories|all products|products?|store|search(?: results?)?|"
    r"page not found|404.*|access denied|just a moment.*|robot check|attention required.*|sign in|log ?in|"
    r"verified product|tracked product|product details?|product page|item details?|untitled|loading.*|error)$",
    re.IGNORECASE,
)
_PAGE_TITLE_FRAGMENTS = (
    "site unavailable", "service unavailable", "temporarily unavailable", "something went wrong", "pardon our interruption",
    "internal server error", "bad gateway", "403 forbidden", "request blocked", "request unsuccessful", "under maintenance",
    "homepage", "home page", "search results", "official site", "official website", "online shopping",
    "page not found", "access denied", "just a moment", "are you a human", "captcha", "robot check",
    "shop and save at", "shop new arrivals", "free shipping on orders", "buy online at",
    "official online store", "official store", "online store |", "| online store",
)

# Per-currency plausibility ceilings for a single consumer product (anything above is a scale/parse error).
_MAX_PRICE = {
    "USD": 50_000, "EUR": 50_000, "GBP": 40_000, "CAD": 65_000, "AUD": 75_000, "CHF": 45_000, "SGD": 65_000,
    "INR": 4_000_000, "JPY": 7_000_000, "KRW": 65_000_000, "CNY": 350_000, "MXN": 900_000, "BRL": 250_000,
}
_DEFAULT_MAX_PRICE = 10_000_000.0

# Unambiguous country-code TLD -> currency. (.com / .net / .org say nothing, so they are never forced.)
_TLD_CURRENCY = (
    (".co.uk", "GBP"), (".uk", "GBP"), (".in", "INR"), (".co.in", "INR"), (".ca", "CAD"), (".com.au", "AUD"),
    (".au", "AUD"), (".co.nz", "NZD"), (".de", "EUR"), (".fr", "EUR"), (".it", "EUR"), (".es", "EUR"),
    (".nl", "EUR"), (".ie", "EUR"), (".co.jp", "JPY"), (".jp", "JPY"), (".com.mx", "MXN"), (".com.br", "BRL"),
    (".sg", "SGD"), (".ch", "CHF"),
)

_STOP = {
    "the", "and", "for", "with", "from", "new", "buy", "shop", "online", "product", "products", "item", "items",
    "detail", "details", "pdp", "html", "htm", "ref", "www", "com", "pack", "set", "inch", "black", "white",
}


@dataclass
class TrustVerdict:
    ok: bool
    reason: str = ""


def currency_for_domain(domain: str) -> Optional[str]:
    d = (domain or "").lower().removeprefix("www.")
    for suffix, cur in _TLD_CURRENCY:
        if d.endswith(suffix):
            return cur
    return None


_LOCALE_CODES = {
    "en", "us", "uk", "gb", "in", "ca", "au", "nz", "ie", "de", "fr", "es", "it", "nl", "be", "at", "ch", "se", "no",
    "dk", "fi", "pl", "pt", "cz", "gr", "tr", "ru", "za", "ae", "sa", "sg", "hk", "tw", "kr", "jp", "cn", "th", "id",
    "my", "ph", "vn", "br", "mx", "ar", "cl", "co",
}


def is_homepage_url(url: str) -> bool:
    """A store root or locale root ("/", "/in", "/en-gb/") is a landing page, never a single product."""
    path = (urlparse(url or "").path or "").strip("/").lower()
    if path == "":
        return True
    m = re.fullmatch(r"([a-z]{2})(?:[-_]([a-z]{2}))?", path)
    return bool(m) and m.group(1) in _LOCALE_CODES and (m.group(2) is None or m.group(2) in _LOCALE_CODES)


def registrable_site(host: str) -> str:
    """Rough registrable domain of a host ("store.nintendo.com" and "www.nintendo.com" -> "nintendo.com"; "www.jdsports.co.uk" -> "jdsports.co.uk")."""
    parts = (host or "").lower().removeprefix("www.").split(":")[0].split(".")
    return ".".join(parts[-3:] if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "org", "net"} else parts[-2:])


_LISTING_SEGMENTS = frozenset({"cat", "category", "categories", "plp", "browse", "shop-all", "c",
                               "editorial", "edito", "magazine", "inspiration", "lookbook", "stories", "blog", "guides", "sets"})   # "/c/<slug>" is the category prefix on many stores (boulanger, lidl, vans ...)
_PRODUCT_SEGMENTS = frozenset({"product", "products", "p", "pd", "pdp", "dp", "item", "items", "ip", "prod", "detail"})


_PROMO_SLUG_RE = re.compile(r"(?:^|[-_])(?:offers?|sale|deals?|promo|promotions?|campaign|black-friday|cyber-monday|clearance|outlet)(?:\.html?)?$", re.I)


_NON_PRODUCT_SEGMENTS = frozenset({"branches", "press-and-media", "newsroom", "trade-in", "trade-in-and-trade-up", "beautyservices", "store-locator", "stores-locator", "sections"})


def is_listing_url(url: str) -> bool:
    """A category/listing page ("/bedding/cat/bedding-c29047.html", "/plp/..."): its first price is some product's, not the page's.
    Deliberately narrow: a category marker only counts when the path has no product marker and no product id."""
    path = (urlparse(url or "").path or "").lower()
    if re.search(r"/product\.do$|/productpage\.\d+\.html$", path):
        return False   # Gap Inc. /browse/product.do?pid=..., H&M productpage.<id>.html: product pages under listing-like prefixes
    if re.search(r"-c\d{5,}\.html?$", path):
        return True
    segments = [seg for seg in path.strip("/").split("/") if seg]
    # Listing families seen in measured runs (their "price" was a tile of the page, not the page's product):
    #   Fanatics / NFL Shop / MLB Shop / NHL Shop / NBA Store: ".../t-36820470+br-621144+ga-12+z-991-3570635625" is a team or category page; a product page also carries "+p-<id>" or "o-<id>"
    #   LEGO "/themes/<name>", Abercrombie / Hollister "/shop/wd/<department>", HSN "/shop/customer-picks/<n>", Estee Lauder ".../product-catalog/..."
    if segments and re.search(r"\+z-\d", segments[-1]) and not re.search(r"(?:^|\+)(?:p|o)-\d+", segments[-1]):
        return True
    host = (urlparse(url or "").netloc or "").lower()
    if "esteelauder." in host and "/product-catalog/" in path:
        return True
    if re.match(r"(?:www\.)?alternate\.(?:de|nl|at|be|ch|es|it|fr|co\.uk)$", host) and "/product/" not in path and "/html/product/" not in path:
        return True   # alternate.de "/Apple/iPhone-17-Pro" is a category page: its product pages carry ".../html/product/<id>"
    # measured on the owner's saved pages: breuninger ".../anniversary/anniversary-campaign-women/" and umart "/product-keyword/10000mAh" were priced from a tile
    if not re.search(r"\d{6,}", path) and (any(re.search(r"(?:^|[-_])campaign(?:[-_]|$)", seg) for seg in segments) or "product-keyword" in segments or "keyword" in segments):
        return True
    # Pages that are not products at all, found priced in the second-reader check of 2026-11-01 (a trade-in promo, a store-branch page, a press page, a salon booking page, a filtered
    # category): site sections by a whole path segment, and WooCommerce attribute-filter queries ("?pa_solid_wood=massiv" is a filtered LIST).
    carries_product_proof = any(seg in _PRODUCT_SEGMENTS for seg in segments) or bool(segments and re.search(r"\d{6,}", segments[-1]))       # a product marker or a product id wins
    if not carries_product_proof and any(seg in _NON_PRODUCT_SEGMENTS for seg in segments):
        return True
    if not carries_product_proof and any(key.startswith("pa_") or key in ("filter", "filters", "facet") for key in parse_qs(urlparse(url or "").query)):
        return True
    if any(seg in _PRODUCT_SEGMENTS for seg in segments):
        return False
    if re.search(r"/shop/wd/[^/]+/?$|/shop/customer-picks/", path):
        return True   # Abercrombie / Hollister department pages ("/shop/wd/p/<product>" has a product marker and returned above), HSN picks
    if "lego." in host and re.search(r"/themes?/[^/]+/?$", path):
        return True
    if len(segments) >= 2 and re.search(r"-collections?$", segments[-1]) and not re.search(r"\d{4,}", segments[-1]):
        return True   # "/mattresses/rejuvenate-collection": a collection page under a section, its first price is one product's "starting at"
    # A campaign page ("/labor-day-mattress-sale/", "/2026-gaming-pc-offer"): its slug ENDS in a promo word and the path has no product marker or id.
    if segments and _PROMO_SLUG_RE.search(segments[-1]) and not re.search(r"\d{6,}", segments[-1]):
        return True
    if not any(seg in _LISTING_SEGMENTS for seg in segments):
        return False
    return not re.search(r"\d{6,}", segments[-1]) if segments else True


_CURRENCY_EVIDENCE = (
    re.compile(r'"priceCurrency"\s*:\s*"([A-Za-z]{3})"'),
    re.compile(r"""itemprop=["']priceCurrency["'][^>]*content=["']([A-Za-z]{3})["']""", re.I),
    re.compile(r"""<meta[^>]+(?:og:price:currency|product:price:currency)[^>]+content=["']([A-Za-z]{3})["']""", re.I),
    re.compile(r'Shopify\.currency\s*=\s*\{[^}]*"active"\s*:\s*"([A-Za-z]{3})"'),
)


def detect_page_currency(html: str) -> Optional[str]:
    """Currency the page itself declares (structured data / meta tags / Shopify), or None. Never guessed."""
    if not html:
        return None
    from collections import Counter
    votes: Counter = Counter()
    for rx in _CURRENCY_EVIDENCE:
        for m in rx.finditer(html[:600_000]):
            votes[m.group(1).upper()] += 1
    if not votes:
        return None
    code, _ = votes.most_common(1)[0]
    return code if code in _MAX_PRICE or code in {"NZD", "AED", "SAR", "HKD", "SEK", "NOK", "DKK", "PLN", "ZAR", "THB", "TRY"} else None


_INVISIBLE_CHARS_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")
_BIDI_EDGE_RE = re.compile(r"^[\u200e\u200f\u202a-\u202e\s]+|[\u200e\u200f\u202a-\u202e\s]+$")


def clean_title_text(title: Optional[str]) -> Optional[str]:
    """A page title without zero-width characters (Converse ships a zero-width space before "Go 2 Backpack") and without direction marks at its ends; inner text is untouched."""
    if not title:
        return title
    return _BIDI_EDGE_RE.sub("", _INVISIBLE_CHARS_RE.sub("", title))


def is_generic_title(title: Optional[str], domain: str = "") -> bool:
    """True when the 'title' is a page/brand/boilerplate title rather than a product name."""
    t = re.sub(r"\s+", " ", (title or "")).strip()
    if len(t) < 3:
        return True
    low = t.lower()
    if _GENERIC_TITLE_RE.match(low):
        return True
    if any(f in low for f in _PAGE_TITLE_FRAGMENTS):
        return True
    # The title is just the store's own name (e.g. "MANGO", "Flannels", "Namshi Online Shopping").
    label = re.sub(r"^www\.", "", (domain or "").lower()).split(".")[0]
    if label:
        stripped = re.sub(r"[^a-z0-9]", "", low.replace("&", "and"))
        if stripped in (label, label + "com", label + "official", label + "store", label + "onlineshopping"):
            return True
    return False


def _slug_tokens(url: str) -> list:
    path = unquote(urlparse(url or "").path or "")
    parts = [p for p in re.split(r"[/]+", path) if p]
    # choose the most descriptive path segment (longest slug with letters)
    best = ""
    for p in parts:
        if len(re.findall(r"[a-zA-Z]{3,}", p)) > len(re.findall(r"[a-zA-Z]{3,}", best)):
            best = p
    toks = [t.lower() for t in re.split(r"[-_+\s.]+", best) if re.fullmatch(r"[a-zA-Z0-9]{2,}", t) and not t.isdigit()]
    return [t for t in toks if t not in _STOP]


def _capacities(text: str) -> list:
    out = []
    for n, unit in re.findall(r"(\d{1,4})[\s_-]?(gb|tb)\b", (text or "").lower()):
        out.append(int(n) * (1024 if unit == "tb" else 1))
    return out


def search_card_mismatch(url: str, title: str) -> Optional[str]:
    """Why a search-card title is NOT the product the URL names, or None. Used only when no id proves identity."""
    toks = _slug_tokens(url)
    if not toks:
        return None
    low = re.sub(r"[^a-z0-9 ]", " ", (title or "").lower())
    words = set(low.split())
    lead = toks[0]
    if not (lead in words or any(w.startswith(lead) or lead.startswith(w) for w in words if len(w) >= 4) or lead in low.replace(" ", "")):
        return f"leading slug word {lead!r} is not in the title"
    try:
        from app.scraper.entity_invariants import conflict
        return conflict(" ".join(toks), title or "", None)
    except Exception:
        return None


def slug_matches_title(url: str, title: str, minimum: float = 0.5) -> Optional[bool]:
    """
    Does the scraped title plausibly describe the page the URL points at?
    Returns None when the URL carries no usable slug (e.g. /dp/B0XXXX), so the caller must rely on an id match.
    """
    # A different storage/memory size is a different product (and price), whatever else the words share.
    want = set(_capacities(unquote(urlparse(url or "").path or "")))
    got = set(_capacities(title or ""))
    if want and got and want.isdisjoint(got):
        return False
    toks = _slug_tokens(url)[:6]
    if len(toks) < 2:
        return None
    low = re.sub(r"[^a-z0-9 ]", " ", (title or "").lower())
    words = set(low.split())
    hit = sum(1 for t in toks if t in words or any(w.startswith(t) or t.startswith(w) for w in words if len(w) >= 4))
    return (hit / len(toks)) >= minimum


def validate_scraped(data, url: str, domain: str) -> Tuple[Optional[object], TrustVerdict]:
    """
    Returns (clean_data, verdict). `clean_data` is the same object with untrustworthy *optional* fields removed
    (never invented), or None when the result must be rejected so the cascade keeps looking / reports an honest gap.
    """
    if data is None:
        return None, TrustVerdict(False, "no result")

    source = getattr(data, "price_source", None) or PAGE_DOM
    layer = getattr(data, "resolution_layer", "") or ""
    if getattr(data, "title", None):
        data.title = clean_title_text(data.title)

    if source == SEARCH_SNIPPET:
        return None, TrustVerdict(False, "search-engine snippet prices are never accepted")

    # A page that only says it cannot be delivered to the location it was rendered for (ships_to_location False) is kept as a location fact, with no price.
    gated_only = (bool(getattr(data, "is_member_only", False)) or (not getattr(data, "in_stock", True) and not data.price)
                  or (getattr(data, "ships_to_location", None) is False and not data.price))
    if is_homepage_url(url):
        return None, TrustVerdict(False, "URL is a store/locale homepage, not a product page")
    target_url = getattr(data, "resolved_url", None) or url
    if is_listing_url(target_url):
        return None, TrustVerdict(False, "URL is a category/listing page, not a single product")
    if is_generic_title(getattr(data, "title", None), domain):
        return None, TrustVerdict(False, f"title is a page/brand title, not a product: {getattr(data, 'title', None)!r}")

    price = data.price
    if price is None or price <= 0:
        if gated_only:
            return data, TrustVerdict(True, "no price (gated/out of stock)")
        return None, TrustVerdict(False, "no price")

    cur = (data.currency or "").upper() or "USD"
    ceiling = _MAX_PRICE.get(cur, _DEFAULT_MAX_PRICE)
    if price > ceiling:
        return None, TrustVerdict(False, f"price {price} {cur} exceeds the plausible ceiling {ceiling}")
    if price < 0.5:
        return None, TrustVerdict(False, f"price {price} is below any real retail price")
    if price <= 2.0 and source not in (PAGE_STRUCTURED, OFFICIAL_API):
        return None, TrustVerdict(False, f"placeholder-looking price {price} from an unstructured source ({layer})")

    if source in NEEDS_IDENTITY_SOURCES:
        slug_ok = slug_matches_title(url, data.title or "")
        if not getattr(data, "identity_verified", False):
            if slug_ok is not True:
                return None, TrustVerdict(False, f"{source} result is not verified to be this product")
            # Shared generic words ("solid men round neck") are not identity: the slug's leading word (the brand / product line on marketplace
            # URLs) must be in the title, and nothing may mark them as different products.
            reason = search_card_mismatch(url, data.title or "")
            if reason:
                return None, TrustVerdict(False, f"{source} result is a different product: {reason}")
        if slug_ok is False:
            return None, TrustVerdict(False, f"{source} title does not match the URL slug")

    # Currency: structured/API data states its own currency and is trusted; elsewhere a country-code domain wins
    # over the silent USD default (this is what labelled Indian stores as USD).
    expected = currency_for_domain(domain)
    labelled_offer = getattr(data, "displayed_offer", None) == (price, cur) and source == PAGE_DOM
    if expected and cur != expected and source not in (PAGE_STRUCTURED, OFFICIAL_API) and not labelled_offer:
        is_browser = ("BROWSER_EXTENSION" in str(source) or "BROWSER_EXTENSION" in str(getattr(data, "resolution_layer", "")) or "BROWSER_EXTENSION" in str(getattr(data, "price_source", "")))
        if cur == "USD":
            data.currency = expected
        elif is_browser:
            from app.services.currency import convert_for_storage as convert_currency      # stale or built-in rates never become a stored price
            converted_price = convert_currency(data.price, cur, expected)
            if converted_price and converted_price > 0:
                data.price = round(converted_price, 2)
                if data.original_price:
                    converted_orig = convert_currency(data.original_price, cur, expected)
                    if converted_orig and converted_orig > 0:
                        data.original_price = round(converted_orig, 2)
                data.currency = expected
            else:
                return None, TrustVerdict(False, f"currency {cur} contradicts the {domain} storefront ({expected})")
        else:
            return None, TrustVerdict(False, f"currency {cur} contradicts the {domain} storefront ({expected})")

    # Optional fields that cannot be trusted are dropped rather than guessed.
    if data.original_price is not None:
        op = data.original_price
        if op <= 0 or op < data.price or op > data.price * 10:
            data.original_price = None
    return data, TrustVerdict(True, "ok")
