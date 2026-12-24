"""
Measures which registry stores the scraper REALLY works on, instead of counting registry rows.

For each store domain it (1) finds real product pages on the live site, (2) runs the scraper cascade on them and
(3) classifies the outcome. Read-only GETs of public pages, at most ~6 discovery requests and 2 scrapes per store, and it is resumable.

    python scripts/measure_store_coverage.py --out coverage.jsonl [--limit 40] [--offset 0] [--concurrency 6] [--domains a.com,b.com]
    python scripts/measure_store_coverage.py --summarize coverage.jsonl
    python scripts/measure_store_coverage.py --public-http --pins pins.json --out public.jsonl --concurrency 4

Outcome classes (best first):
  VERIFIED_FEED     price equals the store's own public /products.json price (independent ground truth, Shopify only)
  STRUCTURED_OK     price from structured page data and the page's other price signals do not disagree
  DOM_CORROBORATED  a price read from visible markup that the page's own meta tags / microdata / embedded product data state identically
  ID_VERIFIED       a price read from the page's DOM where the product is proven by the URL's own id (Amazon ASIN fetched directly)
  DOM_ONLY          a price was read from visible markup only (plausible, not corroborated)
  WRONG             price disagrees with the independent feed
  OUT_OF_STOCK      the page was read and states the item is unavailable (no current price to record; the extractor worked)
  NO_PRICE          product pages were found and fetched but no price could be extracted (blocked, JS-only, or unsupported)
  NOT_A_PRODUCT     (page level only, never a store outcome) the page read is positively not a product page: an error page, an article, a collection, an age-verification prompt
  NO_PRODUCT_FOUND  no product page could be discovered, or every page tried was positively NOT a product page (a 404, an article, a category: coverage UNKNOWN, not a failure of the extractor)
  BLOCKED           the site answered 403/429/503 to discovery, or every product page tried came back as a bot wall (CAPTCHA / WAF challenge)
  UNREACHABLE       the site did not answer (timeout, DNS, TLS)
"""
import argparse
import asyncio
import gzip
import html as html_lib
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="coverage_"))

from curl_cffi.requests import AsyncSession  # noqa: E402
import httpx  # noqa: E402
from app.scraper.cascade import LAST_FAILURE_REASON, LAST_SEEN_PAGE  # noqa: E402
from app.scraper.browser_identity import CHROME_TARGET  # noqa: E402   (one Chrome identity everywhere: CLAUDE.md "Browser identity")

from app.core.config import settings  # noqa: E402
from app.scraper.cascade import ScraperCascade, _SSRF_GUARD_HOOKS  # noqa: E402
from app.scraper.html_decoding import decode_html  # noqa: E402
from app.scraper.page_type import declares_non_product_page, has_strong_product_evidence, looks_like_listing, url_declares_product  # noqa: E402
from app.scraper.trust import is_listing_url  # noqa: E402
from app.scraper.trust import registrable_site  # noqa: E402
from app.scraper.wall_pages import wall_page_reason  # noqa: E402
from app.scraper.corroboration import CONFLICT as CORROBORATION_CONFLICT  # noqa: E402
from app.services.store_registry import CANONICAL_STORES, is_genuine_product_pdp_url  # noqa: E402

PER_URL_TIMEOUT = 480   # longer than the cascade's own worst case (HTTP tiers, then the 240 s browser tier): quality over speed, a page that timed out HERE used to be scored as a failure the cascade never reached
MAX_PRODUCTS = 2     # priced results wanted per store
MAX_ATTEMPTS = 4     # candidate pages tried before giving up (one junk sample must not decide a store)
MAX_SKIPPED = 2      # extra pages allowed for ones that are positively NOT product pages (404, article, category): they do not use up a try, but each can cost a full PER_URL_TIMEOUT
STORE_TIMEOUT = 900 + MAX_SKIPPED * PER_URL_TIMEOUT   # one store's whole measurement; the skipped pages are budgeted on top of the original 900 s
WALL_FAILURES = frozenset({"CAPTCHA_TRIGGERED", "WAF_CHALLENGE_BLOCKED"})   # cascade FailureReason values that mean a bot wall, not a parser gap
CANDIDATES = 8       # candidate product URLs discovered per store
_LOC_RE = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)\s*(?:\]\]>)?\s*</loc>", re.I)   # CDATA-wrapped addresses are common
_HREF_RE = re.compile(r'href=["\']([^"\'#]+)["\']', re.I)


# -- Pages that are not product pages --------------------------------------------------------------------------------------------------------
# Discovery picks links from sitemaps, home pages and search results; many of them are editorial, campaign, seller-storefront or category pages that
# `is_genuine_product_pdp_url` lets through because its URL has a product-looking marker or a long slug (promo.11st.co.kr/view/p/<date>-<campaign>,
# sony.com/.../products/ps-lx3bt/video-transcript1). Scoring a store on such a page records "no price" for a page that never had one. This filter is
# harness-side on purpose: production code (the L0/L3 search resolvers) shares `is_genuine_product_pdp_url`, and only the coverage numbers need the stricter view.
# Every rule was checked against 272 pages the extractor prices (none rejected); over 1002 pinned URLs it rejects 13, all editorial, support or category pages (tests/test_coverage_harness.py).
_NON_PRODUCT_SUBDOMAINS = frozenset({
    "promo", "promos", "promotion", "promotions", "topics", "stores", "blog", "news", "help", "support", "community", "forum", "events", "magazine",
    "press", "careers", "investors", "click", "links", "email", "mail", "track", "tracking", "go", "redirect",
    "helpdesk", "helpcenter", "customerservice", "selfservice", "corporate",
    "local", "locations", "locator", "storelocator", "coop-ext",   # store-locator / vendor-form hosts (local.biglots.com/ok/yukon/<street> was pinned as a product page)
    "media", "img", "images", "static", "assets", "cdn",   # image / asset hosts (media.bergdorfgoodman.com/...jpg was pinned as a product page)
})
# Classified-ad / property / jobs sub-sites that live under a marketplace's own domain (deals.zm.jumia.com, house.dz.jumia.com): never the store's products.
_STORE_NON_PDP_SUBDOMAINS = {"jumia.com": frozenset({"deals", "house", "car", "cars", "jobs", "services", "travel", "food"})}
_NON_PRODUCT_SEGMENT_RE = re.compile(r"^(?:wiki|notices?|news[_-]events|newsroom|lp\d*|landing-?pages?|cid|scid|catid|category-?id|pedidos?|subpedido|orders?|my-?account|vendorcoopform|store-?locator)$")   # order / account / locator pages
_VIDEO_TRANSCRIPT_RE = re.compile(r"^(?:video-)?transcripts?\d*$")
_FACET_SLUG_RE = re.compile(r"-by-(?:product-)?(?:type|category|brand|price|size|colou?r|room|style|collection)$")
_GUIDE_SLUG_RE = re.compile(r"(?:^|-)(?:guide|how-to)$")
_LEGAL_SLUG_RE = re.compile(r"(?:^|[-_])(?:declaration-of-conformity|konformit\w*|conformit[e\u00e9]|impressum|datenschutz\w*|agb|cgv|cgu|mentions-legales|aviso-legal|privacidad|informativa)(?:[-_]|$)")
_LOCALE_SEGMENT_RE = re.compile(r"^[a-z]{2}(?:[-_][a-z]{2})?$")
# Company, support and editorial sections that discovery picked as "products" (lego.com/da-dk/aboutus/..., saatva.com/press-room/..., sealy.com/how-will-i-receive-my-card/).
# Exact path segments only, so a product slug that merely contains the word ("support-pillow") is never rejected.
_INFO_SEGMENT_RE = re.compile(
    r"^(?:about|about-us|aboutus|press|press-room|pressroom|investors?|investor-relations|sustainability|careers|jobs|corporate|store-locator|store-finder|"
    r"locations|community|science|clinical-and-science-experts|financing|support|help|faq|faqs|contact|contact-us|terms|privacy|legal|newsletter|"
    r"blog|blogs|stories|inspiration|lookbook|gift-guides?|resources|sizing|size-guide|announcements|company|"
    r"retailers?|stockists?|where-to-buy|find-a-retailer|dealers?|themes?)$"
)
_INFO_SLUG_RE = re.compile(r"^(?:how-(?:will|do|can|to|it)-[a-z0-9-]+|new-arrivals|best-?sellers|clearance|last-chance[a-z0-9-]*|[a-z0-9-]*exclusive-prices|shop-all|view-all"
                           r"|(?:acerca-de|sobre-nosotros|quienes-somos|a-propos|qui-sommes-nous|ueber-uns|uber-uns|chi-siamo|over-ons|om-oss|hakkimizda)(?:-[a-z0-9-]+)?"
                           r"|why-(?:choose|shop|buy)-[a-z0-9-]+|account-(?:verification|settings|login)|todays?-deals|limited-time-offers?|best-[a-z0-9-]+-of-\d{4})$")
_TEST_LISTING_RE = re.compile(r"(?:^|[-_])(?:do-not-buy|dont-buy)(?:[-_]|$)")   # a seller's own placeholder listing (lazada.sg "autolswtest-product-do-not-buy-...")
# A store whose "/buy/<phrase>" pages are search landing pages (Myer's products live under /p/); chemistwarehouse.com.au /buy/<id>/<slug> and footlocker are not affected.
# dji.com/altitude/<article> is DJI's blog (the saved page is "5 Things to Try With Your New Black Friday Phantom 3"); its products live under /<region>/<model>.
_STORE_NON_PDP_PATHS = {"myer.com.au": re.compile(r"^/buy/"), "dji.com": re.compile(r"^/altitude/")}


_NOT_A_GOOD_RE = re.compile(r"(?<![a-z])(?:geek-?squad|protection-?plan|care-?plan|accidental-?damage|extended-?warranty|warranty-?plan|gift-?card|e-?gift-?card|"
                            r"installation-?service|service-?plan|allstate|squaretrade|assurant)(?![a-z])", re.I)   # whole words only: "wine-gift-basket" and "skincare-planner" are products   # sold on a product-looking page, but not a product with a price of its own
# Locale of the address, taken from its first path segment: "en-us", "fr_fr", "ar-ae", or a bare country like "at" / "dz". Language-only segments ("en", "de") say nothing.
_BARE_COUNTRY_SEGMENTS = frozenset({"ae", "al", "at", "au", "bh", "br", "ca", "ch", "cn", "dz", "eg", "hk", "id", "il", "in", "jp", "ke", "kr", "kw", "ma", "mx", "my", "ng", "nz",
                                    "om", "ph", "qa", "sa", "sg", "th", "tn", "tr", "tw", "ua", "uk", "us", "vn", "za"})


_ISO_COUNTRIES = frozenset("ad ae af ag ai al am ao ar as at au aw ax az ba bb bd be bf bg bh bi bj bm bn bo br bs bt bw by bz ca cd cf cg ch ci ck cl cm cn co cr cu cv cw cy cz de dj dk dm do dz ec ee eg er es et fi fj fk fm fo fr ga gb gd ge gf gg gh gi gl gm gn gp gq gr gt gu gw gy hk hn hr ht hu id ie il im in iq ir is it je jm jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mg mk ml mm mn mo mq mr ms mt mu mv mw mx my mz na nc ne ng ni nl no np nr nz om pa pe pf pg ph pk pl pm pr ps pt pw py qa re ro rs ru rw sa sb sc sd se sg si sk sl sm sn so sr st sv sx sy sz tc td tg th tj tl tm tn to tr tt tv tw tz ua ug uk us uy uz va vc ve vg vi vn vu ws ye yt za zm zw".split())
_LANGUAGES = frozenset({"en", "fr", "de", "es", "it", "pt", "nl", "ja", "ko", "zh", "ar", "ru", "pl", "sv", "da", "no", "fi", "tr", "cs", "hu", "he", "th", "id", "vi"})


def url_locale_country(url: str) -> Optional[str]:
    segs = [seg for seg in urlparse(url).path.lower().split("/") if seg]
    if not segs:
        return None
    first = segs[0]
    m = re.fullmatch(r"([a-z]{2,3})[-_]([a-z]{2})", first)
    if m:
        lead, tail = m.group(1), m.group(2)
        if tail in _LANGUAGES and lead in _BARE_COUNTRY_SEGMENTS:
            return lead   # "us-en", "ae-en": country first, language second
        if lead in _LANGUAGES and tail in _ISO_COUNTRIES:
            return tail   # "en-us", "ar-ae", "fr-ca": language first, country second
        return None       # "pc-hd", "tv-lg", "pet-id", "new-in": a product-type word with two letters after a hyphen is not a locale
    if first in _BARE_COUNTRY_SEGMENTS:
        return first
    return None


def locale_reason(url: str, country: str) -> Optional[str]:
    """A US store's pinned page must not be its Austrian storefront, nor an Indian store's its Algerian one: the wrong market's page prices in another currency, is
    often a different catalogue, and often has no shop at all. Only US and IN registry entries are strict; GLOBAL stores are ranked, not rejected (see locale_rank)."""
    loc = url_locale_country(url)
    if loc is None or country not in ("US", "IN"):
        return None
    want = {"US": {"us"}, "IN": {"in"}}[country]
    return None if loc in want else f"/{loc}/ storefront for a {country} store"


def locale_rank(url: str, country: str) -> int:
    """0 = no locale or the store's own market, 1 = an English-language market, 2 = anything else (used to order candidates for GLOBAL stores)."""
    loc = url_locale_country(url)
    if loc is None or (country in ("US", "IN") and loc == country.lower()):
        return 0
    return 1 if loc in {"us", "uk", "gb", "au", "ca", "in", "nz", "ie", "sg", "za"} else 2


_COUNTRY_OF = {s["domain"]: str(getattr(s["country"], "value", s["country"])) for s in CANONICAL_STORES}


def choose_candidates(urls: list, domain: str, limit: int = 0) -> list:
    """From every address found for a store: drop the wrong market, then rank (own / English markets first) and sample evenly across what is left."""
    country = _COUNTRY_OF.get(domain, "GLOBAL")
    keep = [u for u in urls if not locale_reason(u, country) and not _NOT_A_GOOD_RE.search(urlparse(u).path) and not is_listing_url(u)]   # the trust gate's own listing families (team pages, themes, departments) are never candidates
    keep = sorted(keep, key=lambda u: locale_rank(u, country)) if country == "GLOBAL" else keep
    best_rank = locale_rank(keep[0], country) if keep and country == "GLOBAL" else None
    if best_rank is not None:
        keep = [u for u in keep if locale_rank(u, country) == best_rank]
    limit = limit or CANDIDATES
    return _sample_by_template(keep, limit)


def url_template(url: str) -> str:
    """The shape of an address with its variable parts blanked: /p/<slug>/<id> -> '/p/S/#'. A store's product pages share a few shapes and are by far its largest group;
    category, brand, editorial and help pages are many shapes of few pages each."""
    parts = []
    for seg in [x for x in urlparse(url).path.lower().split("/") if x]:
        if re.fullmatch(r"[a-z]{2,3}[-_][a-z]{2}", seg):
            parts.append("L")
        elif re.fullmatch(r"[0-9a-f]{8,}|[a-z]*\d[a-z0-9]{3,}|\d+", seg.split(".")[0]):
            parts.append("#")
        elif "-" in seg or "_" in seg:
            parts.append("S")   # any slug: "/shop/sonos-arc" and "/shop/airpods-pro" are the same shape
        else:
            parts.append(seg)
    return "/".join(parts)


def _sample_by_template(urls: list, limit: int) -> list:
    """Candidates spread over the store's biggest address shapes (the product-page shapes), largest first, instead of every Nth address of the whole list."""
    groups: dict = {}
    for u in urls:
        groups.setdefault(url_template(u), []).append(u)
    ranked = sorted(groups.values(), key=len, reverse=True)
    if ranked:
        floor = max(2, int(len(ranked[0]) * 0.2))
        ranked = [g for g in ranked if len(g) >= floor][:3] or ranked[:1]   # a shape with a couple of addresses next to a shape with hundreds is a section page, not a product shape
    picked = []
    cursors = [0] * len(ranked)
    while len(picked) < limit and any(c < len(g) for c, g in zip(cursors, ranked)):
        for i, g in enumerate(ranked):
            if cursors[i] < len(g) and len(picked) < limit:
                step = max(1, len(g) // max(1, limit // len(ranked)))
                picked.append(g[min(cursors[i] * step, len(g) - 1)] if cursors[i] * step < len(g) else g[-1])
                cursors[i] += 1
    return list(dict.fromkeys(picked))


def non_product_url_reason(url: str, base: str = "") -> Optional[str]:
    """Why this URL is not a product page (an editorial/campaign/seller/category address), or None when nothing says so. Never a guess about the page content."""
    parsed = urlparse(url)
    host = parsed.netloc.lower().split(":")[0]
    path = parsed.path.lower()
    base_host = urlparse(base).netloc.lower().split(":")[0] if base else ""
    labels = host.removeprefix("www.").split(".")
    if len(labels) >= 3 and host != base_host:
        hit = next((lab for lab in labels[:-2] if lab in _NON_PRODUCT_SUBDOMAINS), None)
        if hit:
            return f"{hit}. subdomain"
        for store, subs in _STORE_NON_PDP_SUBDOMAINS.items():
            if host.endswith("." + store) and labels[0] in subs:
                return f"{store} classifieds sub-site ({labels[0]}.)"
    for store, rx in _STORE_NON_PDP_PATHS.items():
        if (host == store or host.endswith("." + store)) and rx.search(path):
            return f"{store} landing page"
    segments = [seg for seg in path.split("/") if seg]
    if not segments:
        return "no path"
    if re.search(r"(?:^|[-_/])(?:do-?not-?buy|lswtest|test-?product|auto-produk-ujian)(?:[-_/.]|$)", path):
        return "placeholder test listing"      # a store's own QA item (Lazada "lswtest-product-do-not-buy"), never what a shopper buys
    if re.search(r",/(?:brand|category|shop),?/|/results\.html$", path):
        return "listing / search results"      # Overstock "/Linon-Home-Decor,/brand,/results.html?cid=..."
    last = segments[-1]
    for seg in segments:
        if _NON_PRODUCT_SEGMENT_RE.match(seg):
            return f"/{seg}/ section"
    if any(seg in ("department", "departments") for seg in segments) and not re.search(r"\d{4,}", last):
        return "department listing"   # B&Q's /departments/<slug>/<id>_BQ.prd carries an id and is a product
    head = segments[1:] if _LOCALE_SEGMENT_RE.match(segments[0]) and len(segments) > 1 else segments
    if head[0] == "catalog" and len(head) == 2 and not re.search(r"\d{4,}", head[1]):
        return "catalog landing page"   # Magento's /catalog/product/view/id/<n> has more segments
    if _VIDEO_TRANSCRIPT_RE.match(last):
        return "video transcript of a product"
    if _FACET_SLUG_RE.search(last) or (_GUIDE_SLUG_RE.search(last) and not re.search(r"\d", last)):
        return "category / guide slug"
    if _LEGAL_SLUG_RE.search(last):
        return "legal / compliance document"
    if _TEST_LISTING_RE.search(last):
        return "placeholder test listing"
    for seg in segments[:-1] if len(segments) > 1 else segments:
        if _INFO_SEGMENT_RE.match(seg) and not re.search(r"\d{5,}", last):
            return f"/{seg}/ company or support section"
    if _INFO_SEGMENT_RE.match(last):
        return f"/{last} company or support page"
    if _INFO_SLUG_RE.match(last):
        return "help / campaign slug"
    return None


# A store's own words for "we are gone / we are moving": such a page is a store-level fact (the registry entry is retired), not a failure of the extractor.
_STORE_CLOSED_RE = re.compile(r"\b(?:this\s+(?:site|store|website)\s+(?:has\s+been\s+)?(?:retired|closed|shut\s+down|discontinued)|(?:we(?:'|’)?re|we\s+are)\s+(?:now\s+)?(?:closed|shutting\s+down|closing\s+down|"
                              r"relaunching)|permanently\s+closed|site\s+(?:has\s+)?(?:retired|been\s+retired)|has\s+(?:now\s+)?(?:closed\s+down|ceased\s+trading)|no\s+longer\s+(?:trading|in\s+business)|"
                              r"(?:store|shop|site)\s+is\s+(?:now\s+)?closed)\b", re.I)
_ERROR_PAGE_RE = re.compile(r"\b(?:404|page not found|not found|something went wrong|we couldn.t find|no longer exists|error 404|site error|moved permanently)\b|^undefined$", re.I)
_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
_OG_ARTICLE_TAG_RE = re.compile(r"""property\s*=\s*["']og:type["']""", re.I)
_OG_ARTICLE_VALUE_RE = re.compile(r"""content\s*=\s*["'](?:article|blog|news)""", re.I)
# Steam answers a mature-rated app with its age-verification route: the page it serves is a birth-date prompt, not the app's store page. The page says so itself
# ("route":"/agecheck/:type/:id" in its server-rendered data); it carries no price because it is not the product page, so it must not be scored as one.
_AGE_GATE_RE = re.compile(r"""["']route["']\s*:\s*["']/agecheck/""")


def _declares_article(head: str) -> bool:
    return any(_OG_ARTICLE_TAG_RE.search(tag) and _OG_ARTICLE_VALUE_RE.search(tag) for tag in _META_TAG_RE.findall(head))


def non_product_page_reason(url: str, html: str) -> Optional[str]:
    """POSITIVE evidence that the page the cascade read is not a product page, or None. A page that merely lacks product markup (a JavaScript shell)
    is NOT evidence: those are real failures of the extractor and must stay NO_PRICE."""
    if not html:
        return None
    head = html[:600_000]
    if _AGE_GATE_RE.search(head):
        return "age verification page (route /agecheck/)"   # the page's own declaration, so it outranks what the URL suggests
    if has_strong_product_evidence(head) or url_declares_product(url):
        return None
    closed = _STORE_CLOSED_RE.search(re.sub(r"<script\b.*?</script>|<style\b.*?</style>", " ", head[:200_000], flags=re.I | re.S))
    if closed:
        return f"the store says it is closed ({closed.group(0)[:50]})"
    title = re.search(r"<title[^>]*>(.*?)</title>", head, re.I | re.S)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", head, re.I | re.S)
    for label, found in (("title", title), ("h1", h1)):
        text = re.sub(r"<[^>]+>|\s+", " ", found.group(1)).strip() if found else ""
        if text and len(text) <= 120 and _ERROR_PAGE_RE.search(text):
            return f"error page ({label}: {text[:60]})"
    if _declares_article(head):
        return "og:type article"
    if declares_non_product_page(head, url):
        return "page declares itself a collection / article / FAQ"
    if looks_like_listing(head, url):
        return "listing (many add-to-cart controls)"
    if is_listing_url(url):
        return "category URL"
    return None


async def _get(session, url: str, timeout: int = 20):
    """GET with redirects followed by hand: every hop must resolve to a public host (the addresses come from the store's own robots.txt / sitemaps)."""
    from app.services.image_resolver import is_safe_url_host_async
    try:
        target = url
        for _hop in range(6):
            if not await is_safe_url_host_async(target):
                return None
            resp = await session.get(target, timeout=timeout, allow_redirects=False)
            if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                target = urljoin(target, resp.headers["location"])
                continue
            return resp if resp.status_code == 200 and resp.text else None
        return None
    except Exception:
        return None


async def _shopify_products(session, base: str):
    resp = await _get(session, f"{base}/products.json?limit=40")
    if not resp:
        return []
    try:
        products = resp.json().get("products", [])
    except Exception:
        return []
    out = []
    for p in products:
        variants = p.get("variants", [])
        prices = {v.get("price") for v in variants}
        if variants and len(prices) == 1 and all(v.get("available") for v in variants):
            try:
                price = float(next(iter(prices)))
            except Exception:
                continue
            if price > 2:
                out.append({"url": f"{base}/products/{p['handle']}", "truth": price})
        if len(out) >= MAX_PRODUCTS:
            break
    return out


_PRODUCT_SITEMAP_RE = re.compile(r"product|prod[-_]|pdp|/p[-_]|item|sku|goods|artikel|produit|producto|prodotti|shohin|detail", re.I)
_NON_PRODUCT_SITEMAP_RE = re.compile(r"categor|collection|brand|blog|article|news|store-?locat|stores|pages?[-_.]|static|video|image|review|help|faq|content|landing|search|tag", re.I)
SITEMAP_FETCHES = 14


def _sitemap_text(resp) -> str:
    """Sitemaps are often served gzipped as files (sitemap-1.xml.gz): the HTTP layer does not undo that."""
    body = getattr(resp, "content", b"") or b""
    if body[:2] == b"\x1f\x8b":
        try:
            import zlib
            inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
            return inflater.decompress(body, 60 * 1024 * 1024).decode("utf-8", "replace")   # capped: a compression bomb in a sitemap must not fill the memory
        except Exception:
            return ""
    return resp.text or ""


def _sitemap_rank(url: str) -> tuple:
    name = url.lower().rsplit("/", 1)[-1].replace("sitemap", "")   # "sitemap" itself contains "item"
    return (0 if _PRODUCT_SITEMAP_RE.search(name) else (2 if _NON_PRODUCT_SITEMAP_RE.search(name) else 1), url)


async def _sitemap_products(session, base: str, prefix: str = ""):
    """Product pages from the store's own sitemaps (gzipped too). Product-named sitemaps are read first; every entry still needs positive product
    evidence in its URL (`is_genuine_product_pdp_url`)."""
    urls = []
    robots = await _get(session, f"{base}/robots.txt", 12)
    sitemaps = re.findall(r"(?im)^sitemap:\s*(\S+)", robots.text) if robots else []
    sitemaps = sorted(set(sitemaps), key=_sitemap_rank)[:12] or [f"{base}/sitemap.xml", f"{base}/sitemap_index.xml"]
    queue = list(sitemaps)
    seen = 0
    while queue and seen < SITEMAP_FETCHES and len(urls) < CANDIDATES * 4:
        sm = queue.pop(0)
        seen += 1
        resp = await _get(session, sm, 25)
        if not resp:
            continue
        text = _sitemap_text(resp)
        locs = [u.replace("&amp;", "&") for u in _LOC_RE.findall(text)]
        children = [u for u in locs if re.search(r"\.(?:xml|gz)(\?|$)", u.lower()) or "sitemap" in urlparse(u).path.lower()]
        if children and len(children) >= len(locs) // 2:
            children.sort(key=_sitemap_rank)
            productish = [c for c in children if _sitemap_rank(c)[0] == 0]
            # a product sitemap split into many files: sample a few spread across the set (the first files are often old/discontinued items)
            picks = (productish[:: max(1, len(productish) // 3)][:3] if productish else children[:3])
            queue = picks + queue
            continue
        for u in locs:
            if urlparse(u).netloc.removeprefix("www.") != urlparse(base).netloc.removeprefix("www."):
                continue
            if prefix and not urlparse(u).path.lower().startswith(prefix.lower()):
                continue   # a storefront scoped to a path (dell.com/en-in): only its own pages
            if is_genuine_product_pdp_url(u) and not non_product_url_reason(u, base):
                urls.append(u)
    if not urls:
        # the hand-written reader found nothing: Ultimate Sitemap Parser (robots.txt, nested indexes, RSS/Atom/text formats) over a Chrome-impersonating client
        from app.scraper.sitemap_discovery import sitemap_page_urls
        found = await asyncio.to_thread(sitemap_page_urls, base + (prefix or "") + "/")
        site = urlparse(base).netloc.removeprefix("www.")
        for u in found:
            if urlparse(u).netloc.removeprefix("www.") != site:
                continue
            if prefix and not urlparse(u).path.lower().startswith(prefix.lower()):
                continue
            if is_genuine_product_pdp_url(u) and not non_product_url_reason(u, base):
                urls.append(u)
            if len(urls) >= CANDIDATES * 4:
                break
    return urls


_SEARCH_PATHS = ("/search?q={q}", "/catalogsearch/result/?q={q}", "/search?text={q}", "/search/?q={q}")
_SEARCH_TERMS = ("shirt", "headphones")
# Stores whose search page lives at a non-standard address (checked by hand: each answers a normal request with product links).
_STORE_SEARCH_PAGES = {
    "rakuten.co.jp": ("https://search.rakuten.co.jp/search/mall/{q}/",),
    "zalando.de": ("https://www.zalando.de/herren/?q={q}",),
    "zalando.it": ("https://www.zalando.it/uomo/?q={q}",),
    "jp.mercari.com": ("https://jp.mercari.com/search?keyword={q}",),
    "falabella.com": ("https://www.falabella.com/falabella-cl/search?Ntt={q}",),
    "liverpool.com.mx": ("https://www.liverpool.com.mx/tienda?s={q}",),
    "sodimac.com": ("https://www.sodimac.cl/sodimac-cl/search?Ntt={q}",),
    "homecentre.in": ("https://www.homecentre.in/in/en/search?q={q}",),
    "lifestylestores.com": ("https://www.lifestylestores.com/in/en/search?q={q}",),
    "maxfashion.in": ("https://www.maxfashion.in/in/en/search?q={q}",),
}


async def _search_api_products_raw(session, domain: str) -> list:
    """Stores whose own search API (the one their search box calls) answers a normal request: product page URLs straight from it."""
    try:
        if domain == "bestbuy.ca":
            resp = await _get(session, "https://www.bestbuy.ca/api/v2/json/search?query=headphones&lang=en-CA&page=1&pageSize=12")
            return ["https://www.bestbuy.ca" + p["productUrl"] for p in (resp.json().get("products") or []) if p.get("productUrl")][:CANDIDATES] if resp else []
        if domain in ("uniqlo.com/jp", "gu-global.com/jp"):
            host = domain.split("/")[0]
            resp = await _get(session, f"https://www.{host}/jp/api/commerce/v5/ja/products?q=shirt&limit=12")
            items = ((resp.json().get("result") or {}).get("items") or []) if resp else []
            return [f"https://www.{host}/jp/ja/products/{i['productId']}/00" for i in items if i.get("productId")][:CANDIDATES]
        if domain in ("asos.com", "asos.com/gb"):
            resp = await _get(session, "https://www.asos.com/api/product/search/v2/?q=shirt&store=COM&lang=en-GB&currency=GBP&limit=12&offset=0")
            return ["https://www.asos.com/" + p["url"].split("#")[0] for p in (resp.json().get("products") or []) if p.get("url")][:CANDIDATES] if resp else []
        # Magento 2 storefronts answer a public GraphQL product search
        host = domain.split("/")[0]
        query = "%7Bproducts(search%3A%22a%22%2CpageSize%3A12)%7Bitems%7Burl_key%20url_suffix%7D%7D%7D"
        resp = await _get(session, f"https://www.{host}/graphql?query={query}", 10)
        if resp and resp.text.lstrip().startswith("{") and '"url_key"' in resp.text:
            items = ((resp.json().get("data") or {}).get("products") or {}).get("items") or []
            return [f"https://www.{host}/{i['url_key']}{i.get('url_suffix') or '.html'}" for i in items if i.get("url_key")][:CANDIDATES]
    except Exception:
        return []
    return []


async def _search_api_products(session, domain: str) -> list:
    """The store's own API answers, minus pages that are not products: the same filters every other discovery source gets (fluance.com's search API answered with its extended-warranty pages)."""
    base = f"https://{domain.split('/')[0]}"
    return [u for u in await _search_api_products_raw(session, domain)
            if not _NOT_A_GOOD_RE.search(urlparse(u).path) and not non_product_url_reason(u, base) and not is_listing_url(u)]


async def _search_products(session, base: str, domain: str, cascade=None):
    """Product pages linked from the store's OWN search results (Amazon /s?k=, Magento /catalogsearch, ...): the way a shopper finds them."""
    from app.scraper.all_850_stores import ALL_850_STORE_REGISTRY
    host = domain.split("/")[0].removeprefix("www.")
    api_found = await _search_api_products(session, domain)
    if api_found:
        return api_found
    templates = [t for t in _STORE_SEARCH_PAGES.get(domain, ())]
    cfg = ALL_850_STORE_REGISTRY.get(host)
    if cfg and getattr(cfg, "search_url_template", "") and urlparse(cfg.search_url_template).netloc.removeprefix("www.") == host:
        templates.append(cfg.search_url_template.replace("{query}", "{q}"))
    if host.startswith("amazon."):
        templates.append(f"{base}/s?k={{q}}")
    templates += [base + p for p in _SEARCH_PATHS]
    for template in templates[:4]:
        for term in _SEARCH_TERMS:
            search_url = template.format(q=term)
            resp = await _get(session, search_url, 20)
            text = resp.text if resp else ""
            if not text and cascade is not None:
                text, _layer = await cascade.fetch_html(search_url)
                text = text or ""
            found = _product_links(text, search_url, search_url) if text else []
            if found:
                return found
    return []


async def _status(session, url: str):
    try:
        resp = await session.get(url, timeout=20, allow_redirects=True)
        return resp.status_code
    except Exception:
        return None


async def _homepage_products(session, base: str, cascade=None):
    resp = await _get(session, base + "/")
    page_url, text = (str(resp.url), resp.text) if resp else (base + "/", "")
    if not text and cascade is not None:
        # the plain discovery session was refused: try the scraper's own fetch layers (TLS impersonation profiles, retries)
        html, _layer = await cascade.fetch_html(base + "/")
        text = html or ""
    if not text:
        return [], False
    found = _product_links(text, page_url, base)
    if not found and cascade is not None and settings.ENABLE_BROWSER_FALLBACK:
        # a JavaScript storefront: its links exist only after rendering
        rendered = await cascade._layer_4_camoufox(base + "/", None)
        if rendered:
            found = _product_links(rendered, base + "/", base)
            text = rendered
    if not found:
        # nothing product-like on the home page: open a few of its category pages (a plain request each) and take their product links
        for category in _category_links(text, page_url, base):
            resp = await _get(session, category)
            if resp and resp.text:
                found = _product_links(resp.text, str(resp.url), base)
                if found:
                    break
    return found, True


_CATEGORY_HINT_RE = re.compile(r"(?:^|/)(?:men|mens|women|womens|kids|shop|collections?|categor(?:y|ies)|c|products?|new|all|electronics|home|beauty|shoes|clothing|accessories)(?:/|$|-)", re.I)
_STATIC_PATH_RE = re.compile(r"\.(?:jpe?g|png|gif|svg|webp|css|js|pdf|xml|ico|woff2?)$", re.I)
CATEGORY_HOPS = 4   # category pages opened from a home page that shows no product links (one cheap request each)


def _category_links(text: str, page_url: str, base: str) -> list:
    """Same-store links that look like category pages (1-3 path segments, not a product, not a company/support page), the most category-like first."""
    base_host = urlparse(base).netloc.removeprefix("www.")
    found, seen = [], set()
    for href in _HREF_RE.findall(text):
        href = html_lib.unescape(href)   # markup carries &amp; for &: a link written that way must be read back as the real address
        absolute = urljoin(page_url, href).split("#")[0].split("?")[0]
        parsed = urlparse(absolute)
        link_host = parsed.netloc.removeprefix("www.")
        if not link_host or (link_host != base_host and not link_host.endswith("." + base_host)):
            continue
        segments = [seg for seg in parsed.path.split("/") if seg]
        if not 1 <= len(segments) <= 3 or absolute in seen or _STATIC_PATH_RE.search(parsed.path):
            continue
        seen.add(absolute)
        if is_genuine_product_pdp_url(absolute) or non_product_url_reason(absolute, base):
            continue
        found.append(absolute)
    found.sort(key=lambda u: 0 if _CATEGORY_HINT_RE.search(urlparse(u).path) else 1)
    return found[:CATEGORY_HOPS]


def _product_links(text: str, page_url: str, base: str) -> list:
    found = []
    for href in _HREF_RE.findall(text):
        absolute = urljoin(page_url, html_lib.unescape(href))   # &amp; in markup is "&" in the address
        link_host, base_host = urlparse(absolute).netloc.removeprefix("www."), urlparse(base).netloc.removeprefix("www.")
        if link_host and link_host != base_host and not link_host.endswith("." + base_host):
            continue   # another site (a store's own subdomain such as item.rakuten.co.jp is the same store)
        if is_genuine_product_pdp_url(absolute) and not non_product_url_reason(absolute, base) and absolute not in found:
            found.append(absolute)
        if len(found) >= CANDIDATES * 3:
            break
    # links whose URL names one product by id first (they are the least likely to be category or campaign pages)
    found.sort(key=lambda u: 0 if url_declares_product(u) else 1)
    return found[:CANDIDATES]


async def _archive_products(domain: str) -> list:
    from app.scraper import archive_discovery
    if not archive_discovery.available():
        return []
    host = "https://" + domain.split("/")[0]
    prefix = "/" + domain.split("/", 1)[1].strip("/") if "/" in domain else ""
    urls = [u for u in await archive_discovery.archive_urls(domain) if not non_product_url_reason(u, host) and urlparse(u).path.startswith(prefix or "/")]
    return choose_candidates([u for u in urls if is_genuine_product_pdp_url(u)], domain)


async def discover(session, domain: str, cascade=None):
    """Returns (list of {url, truth?}, reachable, method). `reachable` False means no usable answer; method 'blocked' means HTTP 403/429/503.
    A registry domain may carry a path (dell.com/en-in, mi.com/in): robots and sitemaps live at the host root, pages are kept to the path."""
    blocked = reachable_any = False
    if domain in WALL_DOMAINS:
        # Known to refuse non-browser clients (scripts/validate_urls.py): every guessed sitemap / robots / feed / search address would be one more 403 against an address
        # that is already under suspicion. Ask the public archives instead; the store is touched only when its product pages are scraped.
        archived = await _archive_products(domain)
        return ([{"url": u} for u in archived], True, "archive") if archived else ([], False, "blocked")
    api_found = await _search_api_products(session, domain)
    if api_found:
        return [{"url": u} for u in api_found], True, "store_api"
    host_part, _, path_part = domain.partition("/")
    prefix = ("/" + path_part.strip("/")) if path_part else ""
    for host in (host_part, "www." + host_part.removeprefix("www.")):
        base = f"https://{host}"
        if not prefix:
            shop = await _shopify_products(session, base)
            if shop:
                return shop, True, "shopify_feed"
        sitemap = await _sitemap_products(session, base, prefix)
        chosen_sitemap = choose_candidates(sitemap, domain) if sitemap else []
        if chosen_sitemap:
            return [{"url": u} for u in chosen_sitemap], True, "sitemap"
        home, reachable = await _homepage_products(session, base + prefix, cascade)
        home = choose_candidates(home, domain) if home else home
        if home:
            return [{"url": u} for u in home], True, "homepage_links"
        reachable_any = reachable_any or reachable
        if reachable:
            searched = await _search_products(session, base + prefix, domain, cascade)
            searched = choose_candidates(searched, domain) if searched else searched
            if searched:
                return [{"url": u} for u in searched], True, "store_search"
        if not reachable and await _status(session, base + prefix + "/") in (401, 403, 429, 451, 503):
            blocked = True
    # Nothing usable from the store itself (walled sitemap/home/search, or no links): ask the public archives for its product addresses. This never contacts the
    # store; the pages are still scraped, gated and scored like any other candidate, so a walled store simply fails there and a readable one is found here.
    archived = await _archive_products(domain)
    if archived:
        return [{"url": u} for u in archived], True, "archive"
    if reachable_any:
        return [], True, "none"
    return [], False, ("blocked" if blocked else "none")


def wall_failure_for_page(failure: str, html: str):
    """(failure, reason). A page the cascade read that is itself a wall (human check, bot block, Akamai sensor shell, maintenance notice) is a wall, not
    "a real page with no price": its failure becomes a WALL_FAILURES value so the store is labelled BLOCKED instead of NO_PRICE. A failure the cascade already
    reported as a wall is kept; a page with product evidence is never relabelled (see scraper/wall_pages.py)."""
    if failure in WALL_FAILURES:
        return failure, None
    reason = wall_page_reason(html)
    if not reason:
        return failure, None
    return ("CAPTCHA_TRIGGERED" if reason.startswith(("human check", "classifier: CAPTCHA")) else "WAF_CHALLENGE_BLOCKED"), reason


_USD_INR: Optional[float] = None


def _usd_inr() -> float:
    """INR per USD (the live rate the app keeps, 88 when it cannot be read): a USD feed shown in rupees to an Indian visitor differs from the feed by about this factor. A 100x paisa/rupee
    error is NOT this factor, so it stays WRONG (EUR and GBP feeds also read as WRONG, on purpose: wrong means "look at this one")."""
    global _USD_INR
    if _USD_INR is None:
        try:
            from app.services.currency import convert_currency
            _USD_INR = float(convert_currency(1.0, "USD", "INR") or 88.0)
        except Exception:
            _USD_INR = 88.0
    return _USD_INR


def classify(result: dict, truth) -> str:
    price = result.get("price")
    if price is None:
        if result.get("out_of_stock"):
            return "OUT_OF_STOCK"
        return "NOT_A_PRODUCT" if result.get("not_product_page") else "NO_PRICE"
    if truth is not None:
        if abs(price - truth) / truth <= 0.01:
            return "VERIFIED_FEED"
        orig = result.get("original_price")
        if orig and abs(orig - truth) / truth <= 0.01 and price < truth:
            return "VERIFIED_FEED"  # on sale: the feed lists the list price, the page sells for less and states both
        if (result.get("currency") or "").upper() == "INR" and not result.get("domain", "").endswith(".in") and abs(price / truth - _usd_inr()) / _usd_inr() <= 0.06:
            pass  # the store localised to an Indian visitor: the USD / EUR / GBP feed is not comparable, but ONLY when the gap is the size of an exchange rate (INR is roughly 85 to 115 per unit);
                  # any other gap is a wrong price (gynoveda.com: ours 20,634.8 against the feed's 499.0 was counted as working)
        else:
            return "WRONG"
    if result.get("source") == "PAGE_STRUCTURED" and result.get("corroboration") != CORROBORATION_CONFLICT:
        return "STRUCTURED_OK"
    if result.get("corroboration") == "agree":
        return "DOM_CORROBORATED"   # read from visible markup AND stated identically by the page's own meta/microdata/embedded product data
    if result.get("identity_verified") and result.get("corroboration") != CORROBORATION_CONFLICT:
        return "ID_VERIFIED"   # read from the page's own DOM, and the product is proven by the URL's own id (e.g. Amazon: the exact ASIN was fetched)
    return "DOM_ONLY"


HTML_DIR: Optional[Path] = None   # failed pages: the HTML the cascade itself saw is saved here for diagnose_failures.py (set from --out)


def save_failed_html(url: str, html: str) -> None:
    if HTML_DIR is None or not html:
        return
    import hashlib
    folder = HTML_DIR / (urlparse(url).netloc.lower().removeprefix("www.") or "unknown")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / (hashlib.sha1(url.encode()).hexdigest()[:12] + ".html")).write_text(html[:2_000_000], encoding="utf-8", errors="replace")   # whole page: a price near the end of the document must not be cut off


def save_priced_html(url: str, html: str) -> None:
    """The page a price was read from, gzip-compressed next to the failed pages, so scripts/audit_saved_pages.py can re-check every stored price offline."""
    if HTML_DIR is None or not html:
        return
    import hashlib
    folder = HTML_DIR / (urlparse(url).netloc.lower().removeprefix("www.") or "unknown")
    folder.mkdir(parents=True, exist_ok=True)
    with gzip.open(folder / (hashlib.sha1(url.encode()).hexdigest()[:12] + ".html.gz"), "wt", encoding="utf-8", errors="replace") as fh:
        fh.write(html[:2_000_000])


async def scrape_one(cascade: ScraperCascade, product: dict) -> dict:
    started = time.time()
    async def scrape_and_capture():
        # read the task-local page the cascade saw (browser-rendered preferred) in the SAME task that scraped
        LAST_FAILURE_REASON.set("")
        result = await cascade.scrape(product["url"])
        return result, (LAST_SEEN_PAGE.get(), LAST_FAILURE_REASON.get())

    seen_html, failure = "", ""
    try:
        (data, layer), (seen_html, failure) = await asyncio.wait_for(scrape_and_capture(), PER_URL_TIMEOUT)
    except Exception as exc:
        return {"url": product["url"], "price": None, "error": type(exc).__name__, "seconds": round(time.time() - started, 1)}
    from app.services.coverage_queue import oos_page_is_a_product
    if data and not data.price and data.title and data.in_stock is False and oos_page_is_a_product(product["url"], data.title):
        # the page was read, is a product page (not a landing / promo / error page: see oos_page_is_a_product) and says the item is unavailable:
        # the extractor worked, there is just no current price to record
        return {"url": product["url"], "price": None, "out_of_stock": True, "title": data.title[:80], "layer": layer,
                "seconds": round(time.time() - started, 1)}
    if not data or not data.price:
        save_failed_html(product["url"], seen_html)
        failure, wall_reason = wall_failure_for_page(failure, seen_html)
        result = {"url": product["url"], "price": None, "layer": layer, "failure": failure or None, "seconds": round(time.time() - started, 1)}
        if wall_reason:
            result["wall_page"] = wall_reason   # the page the cascade read was a wall: labelled from the page itself
        not_product = None if failure in WALL_FAILURES else non_product_page_reason(product["url"], seen_html)
        if not_product:
            result["not_product_page"] = not_product   # positive evidence only (404 / article / collection): see non_product_page_reason
        return result
    try:
        save_priced_html(product["url"], seen_html)
    except OSError:
        pass   # evidence only: a full disk must not turn a priced page into a failure
    return {"url": product["url"], "price": data.price, "original_price": data.original_price, "currency": data.currency, "title": (data.title or "")[:80], "layer": layer,
            "source": getattr(data, "price_source", None), "corroboration": getattr(data, "price_corroboration", None),
            "identity_verified": bool(getattr(data, "identity_verified", False)),
            "condition": getattr(data, "condition", None), "seconds": round(time.time() - started, 1)}


PUBLIC_HTTP_MAX_BYTES = 8_000_000
_PUBLIC_STORE_SITE: ContextVar[str] = ContextVar("public_store_site", default="")


class OffSiteRedirect(ValueError):
    pass


async def _check_public_store_request(request: httpx.Request):
    if request.url.scheme not in ("http", "https") or request.url.username or request.url.password:
        raise ValueError("expected a public product URL without credentials")
    if registrable_site(request.url.host) != _PUBLIC_STORE_SITE.get():
        raise OffSiteRedirect()
    for guard in _SSRF_GUARD_HOOKS["request"]:
        await guard(request)


async def public_http_page(client, cascade, url: str, domain: str) -> dict:
    """Read one pinned page. HTTP status, extraction and stock are observations from this request."""
    row = {"url": url, "checked_utc": datetime.now(timezone.utc).isoformat(), "price": None, "stock": "unknown"}
    host = urlparse(url).hostname
    store_site = registrable_site(domain.partition("/")[0])
    if not host or registrable_site(host) != store_site:
        return {**row, "outcome": "OFF_SITE"}
    token = _PUBLIC_STORE_SITE.set(store_site)
    try:
        async with client.stream("GET", url) as response:
            row["http_status"] = response.status_code
            # Redirect query strings can contain session or verification tokens.
            row["final_page"] = str(response.url.copy_with(query=None, fragment=None))
            if response.status_code in (401, 403, 429, 451):
                return {**row, "outcome": "BLOCKED"}
            if response.status_code != 200:
                return {**row, "outcome": "HTTP_ERROR"}
            if registrable_site(response.url.host) != store_site:
                return {**row, "outcome": "OFF_SITE"}
            content_type = response.headers.get("content-type", "")
            if content_type.partition(";")[0].strip().lower() not in ("text/html", "application/xhtml+xml"):
                return {**row, "outcome": "NON_HTML"}
            body = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=65_536):
                if len(body) + len(chunk) > PUBLIC_HTTP_MAX_BYTES:
                    return {**row, "outcome": "BODY_TOO_LARGE"}
                body.extend(chunk)
    except OffSiteRedirect:
        return {**row, "outcome": "OFF_SITE"}
    except (httpx.HTTPError, ValueError) as exc:
        return {**row, "outcome": "UNREACHABLE", "error": type(exc).__name__}
    finally:
        _PUBLIC_STORE_SITE.reset(token)
    html = decode_html(bytes(body), content_type)
    try:
        data, layer = await asyncio.to_thread(cascade.extract_from_rendered_html, html, url)
    except Exception as exc:
        return {**row, "outcome": "PARSER_ERROR", "error": type(exc).__name__}
    row["layer"] = layer
    if data:
        row.update(title=data.title, price=data.price, currency=data.currency if data.price else None,
                   stock=data.stock_status, availability_detail=data.availability_detail, source=data.price_source)
    if row["price"]:
        save_priced_html(url, html)
        return {**row, "outcome": "PRICE_RETURNED"}
    save_failed_html(url, html)
    if row["stock"] == "out_of_stock":
        return {**row, "outcome": "OUT_OF_STOCK"}
    reason = wall_page_reason(html)
    if reason:
        return {**row, "outcome": "BLOCKED", "wall_page": reason}
    reason = non_product_page_reason(url, html)
    return {**row, "outcome": "NOT_A_PRODUCT" if reason else "NO_PRICE"}


async def public_http_store(client, cascade, store, urls):
    pages = [await public_http_page(client, cascade, url, store["domain"]) for url in urls]
    outcomes = {page["outcome"] for page in pages}
    if "PRICE_RETURNED" in outcomes:
        outcome = "PRICE_RETURNED"
    elif "OUT_OF_STOCK" in outcomes:
        outcome = "OUT_OF_STOCK"
    else:
        outcome = pages[0]["outcome"] if len(outcomes) == 1 else "MIXED_FAILURES"
    return {"name": store["name"], "domain": store["domain"], "discovery": "pinned",
            "transport": "public_http", "outcome": outcome, "pages": pages}


def write_json_atomic(path: str, data) -> None:
    """Temp file + replace: a kill in the middle of a write can never leave a truncated pins file (the next start would crash on it)."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=0)
    os.replace(tmp, path)


WALL_DOMAINS: set = set()   # stores validate_urls.py found to refuse non-browser clients: discovery does not probe them
PINS: dict = {}   # domain -> [product page URLs]; loaded from --pins so every run measures the SAME pages (re-discovery changes the sample each time)


OTHER_MARKET_PINS: dict = {}   # domain -> product pages of ANOTHER market of the same store (a US store's UAE page): they prove the extractor works there, not that the US page works


def archive_row(rec: dict, out_path: str, loop=None) -> None:
    """Additive permanent-archive hook: file this store row under DATA_DIR/store_archive. Off with PRICEHOUND_ARCHIVE=0; never raises,
    never changes the result, and runs in a worker thread so the measurement is not slowed."""
    try:
        if os.getenv("PRICEHOUND_ARCHIVE", "1").strip() in ("0", "false", "off", "no"):
            return
        from app.services.store_archive import record_store_result
        run_id = f"{Path(out_path).name}@{RUN_STAMP}"
        fn = lambda: record_store_result(rec, run_id, source_file=Path(out_path).name)
        (loop or asyncio.get_running_loop()).run_in_executor(None, fn)
    except Exception:
        pass


RUN_STAMP = time.strftime("%Y%m%dT%H%M%S")


async def measure_store(store: dict, session, cascade: ScraperCascade, ignore_pin: bool = False, sink: Optional[list] = None) -> dict:
    """The store's own market first. When that gives no price and an earlier run priced a page of another market of the same store, those pages are tried and the
    result is labelled discovery='other_market_pin', so the report can say 'works, but only seen on another market'."""
    record = await _measure_store(store, session, cascade, ignore_pin, sink)
    domain = store["domain"]
    if record.get("outcome") in ("NO_PRICE", "NO_PRODUCT_FOUND", "UNREACHABLE", "BLOCKED") and OTHER_MARKET_PINS.get(domain) and not ignore_pin:
        saved = PINS.get(domain)
        PINS[domain] = list(OTHER_MARKET_PINS[domain])[:MAX_ATTEMPTS]
        try:
            extra = await _measure_store(store, session, cascade, False, None, allow_other_market=True)
        finally:
            if saved is None:
                PINS.pop(domain, None)
            else:
                PINS[domain] = saved
        if extra.get("outcome") in ("STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "OUT_OF_STOCK"):
            return {**extra, "discovery": "other_market_pin"}
    return record


async def _measure_store(store: dict, session, cascade: ScraperCascade, ignore_pin: bool = False, sink: Optional[list] = None, allow_other_market: bool = False) -> dict:
    domain = store["domain"]
    pinned = None if ignore_pin else PINS.get(domain)
    if pinned:
        # a page pinned by an earlier run that the filter now recognises as editorial/category is dropped; with nothing left, discover again
        pinned = [u for u in pinned if not non_product_url_reason(u, f"https://{domain.split('/')[0]}")
                  and (allow_other_market or not locale_reason(u, _COUNTRY_OF.get(domain, "GLOBAL"))) and not _NOT_A_GOOD_RE.search(urlparse(u).path) and not is_listing_url(u)] or None
    if pinned:
        products, reachable, method = [{"url": u} for u in pinned], True, "pinned"
    else:
        products, reachable, method = await discover(session, domain, cascade)
    if not reachable and method not in ("blocked", "pinned"):
        await asyncio.sleep(20)   # one retry: under load a store can time out once; a second miss is recorded as unreachable
        products, reachable, method = await discover(session, domain, cascade)
    record = {"name": store["name"], "domain": domain, "country": str(getattr(store["country"], "value", store["country"])), "group": store.get("group"), "discovery": method}
    if not reachable:
        return {**record, "outcome": "BLOCKED" if method == "blocked" else "UNREACHABLE", "pages": []}
    if not products:
        return {**record, "outcome": "NO_PRODUCT_FOUND", "pages": []}
    pages = sink if sink is not None else []
    attempts = walled = 0
    for product in products[:MAX_ATTEMPTS + MAX_SKIPPED]:
        if attempts >= MAX_ATTEMPTS:
            break
        result = await scrape_one(cascade, product)
        result["domain"] = domain
        result["class"] = classify(result, product.get("truth"))
        result["truth"] = product.get("truth")
        pages.append(result)
        if result["class"] != "NOT_A_PRODUCT":
            attempts += 1   # a page that was positively not a product (404, article, category) is not a try at the store: look at the next candidate
        if sum(1 for p in pages if p["class"] not in ("NO_PRICE", "NOT_A_PRODUCT")) >= MAX_PRODUCTS:
            break
        if result.get("failure") in WALL_FAILURES:
            walled += 1
            if walled >= 2:
                break   # two pages in a row answered with a bot wall: more pages in the same minute only make it stricter (and cost minutes of browser time)
    rank = ["WRONG", "VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "OUT_OF_STOCK", "NO_PRICE"]
    classes = {p["class"] for p in pages}
    real = classes - {"NOT_A_PRODUCT"}
    if not real:
        # every page read was positively not a product page: nothing was measured about the extractor, so the coverage is UNKNOWN rather than NO_PRICE
        if method == "pinned":
            fresh = await _measure_store(store, session, cascade, ignore_pin=True, sink=sink)
            if fresh.get("pages"):
                return {**fresh, "discovery": "pinned_stale"}
        return {**record, "outcome": "NO_PRODUCT_FOUND", "pages": pages}
    outcome = "WRONG" if "WRONG" in real else next(c for c in rank if c in real and c != "WRONG")
    if real == {"NO_PRICE"} and pages and all(p.get("failure") in WALL_FAILURES for p in pages if p["class"] == "NO_PRICE"):
        return {**record, "outcome": "BLOCKED", "pages": pages}   # the product pages themselves were walled (discovery got through)
    if method == "pinned" and real == {"NO_PRICE"}:
        # every pinned page now gives nothing (delisted since the pin was taken?): look for current product pages instead of scoring the store on dead ones forever
        fresh = await _measure_store(store, session, cascade, ignore_pin=True)
        if fresh.get("pages"):
            return {**fresh, "discovery": "pinned_stale"}
    return {**record, "outcome": outcome, "pages": pages}


def summarize(path: str, diagnosis_path: str = "") -> None:
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    if rows and all(row.get("transport") == "public_http" for row in rows):
        print(f"Pinned stores checked with ordinary HTTP: {len(rows)}")
        for outcome, count in sorted(Counter(row["outcome"] for row in rows).items()):
            print(f"  {outcome:18} {count:4}")
        print("Independent price and stock verification: not performed by this transport check.")
        return
    walled = set()
    if diagnosis_path and os.path.exists(diagnosis_path):
        # diagnose_failures.py found a bot wall (Akamai, PerimeterX, Cloudflare, CAPTCHA ...) on these stores: they need the browser extension, not a scraper fix
        walled = {s["domain"] for s in json.load(open(diagnosis_path, encoding="utf-8"))["stores"] if str(s["verdict"]).startswith("WALL")}
    counts = Counter(r["outcome"] for r in rows)
    working = counts["VERIFIED_FEED"] + counts["STRUCTURED_OK"] + counts["DOM_CORROBORATED"] + counts["ID_VERIFIED"] + counts["OUT_OF_STOCK"]
    print(f"stores measured: {len(rows)}")
    for key in ("VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "WRONG", "OUT_OF_STOCK", "NO_PRICE", "NO_PRODUCT_FOUND", "BLOCKED", "UNREACHABLE"):
        print(f"  {key:17} {counts[key]:4}")
    print(f"working (verified/corroborated price, or page read and stated out of stock): {working} ({100 * working // max(1, len(rows))}%)")
    # Two honest views. Walls are not the scraper's failure, but they are not coverage either: the extension number is separate and must be measured on its own.
    wall_rows = [r for r in rows if r["outcome"] == "BLOCKED" or (r["domain"] in walled and r["outcome"] not in ("VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "OUT_OF_STOCK"))]
    unknown = [r for r in rows if r["outcome"] in ("NO_PRODUCT_FOUND", "UNREACHABLE") and r not in wall_rows]
    testable = len(rows) - len(wall_rows) - len(unknown)
    print(f"bot-walled (needs the browser extension): {len(wall_rows)}" + ("" if walled else "  [pass --diagnosis diagnosis.json to also catch walls recorded as NO_PRICE]"))
    print(f"coverage unknown (no product page found / site unreachable): {len(unknown)}")
    print(f"success on the stores a server could test: {working} of {testable} ({100 * working // max(1, testable)}%)")
    by_method = Counter((r["discovery"], r["outcome"]) for r in rows)
    print("by discovery method:", dict(by_method))


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="coverage.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--domains", default="")
    ap.add_argument("--summarize", default="")
    ap.add_argument("--diagnosis", default="", help="diagnosis.json from diagnose_failures.py: stores it found bot-walled are reported separately in --summarize")
    ap.add_argument("--pins", default="", help="JSON {domain: [urls]}: measure exactly these pages; domains without pins are discovered and their pages are written back")
    ap.add_argument("--public-http", action="store_true",
                    help="Use ordinary HTTP and HTML extraction on the URLs in --pins only. Does not discover URLs or verify returned offers.")
    ap.add_argument("--max-attempts", type=int, default=0, help="pages tried per store before giving up (default 4)")
    ap.add_argument("--max-products", type=int, default=0, help="priced pages wanted per store before it stops (default 2); 1 for stores already verified twice")
    ap.add_argument("--count", action="store_true", help="print how many stores would be measured and exit")
    ap.add_argument("--targets", default="", help="docs/TARGET_STORES.json: measure the target list (IN/US/WORLD groups) instead of the whole registry")
    args = ap.parse_args()
    global HTML_DIR
    HTML_DIR = Path(args.out + ".html")
    if args.count and not args.public_http:
        print(len(json.load(open(args.targets, encoding="utf-8"))["stores"]) if args.targets else len(CANONICAL_STORES))
        return 0
    if args.summarize:
        summarize(args.summarize, args.diagnosis)
        return 0
    if args.public_http and (not args.pins or not Path(args.pins).is_file()):
        ap.error("--public-http requires an existing --pins file")
    if args.concurrency < 1:
        ap.error("--concurrency must be positive")
    other_file = BACKEND_DIR.parent / "docs" / "coverage" / "pinned_pages_other_market.json"
    if other_file.exists():
        try:
            OTHER_MARKET_PINS.update(json.load(open(other_file, encoding="utf-8")))
        except ValueError:
            pass
    walls_file = BACKEND_DIR / "validated_urls.json"
    if walls_file.exists():
        try:
            WALL_DOMAINS.update(d for d, r in json.load(open(walls_file, encoding="utf-8")).items() if r.get("home_verdict") == "WALL" or r.get("verdict") == "WALL")
        except ValueError:
            pass
    if args.pins and os.path.exists(args.pins):
        try:
            PINS.update(json.load(open(args.pins, encoding="utf-8")))
        except ValueError:
            if args.public_http:
                ap.error("could not read the public HTTP pin file")
            print(f"{args.pins} is unreadable (interrupted write?): starting without pins", flush=True)
    global MAX_PRODUCTS, MAX_ATTEMPTS
    if args.max_products:
        MAX_PRODUCTS = args.max_products
    if args.max_attempts:
        MAX_ATTEMPTS = args.max_attempts
    stores = CANONICAL_STORES
    if args.targets:
        stores = json.load(open(args.targets, encoding="utf-8"))["stores"]
    if args.public_http:
        if not PINS or any(not isinstance(urls, list) or not urls or not all(isinstance(u, str) and u for u in urls)
                           for urls in PINS.values()):
            ap.error("--public-http expects pins in the form {domain: [url, ...]}")
        known = {s["domain"]: s for s in stores}
        stores = [known.get(domain, {"name": domain, "domain": domain}) for domain in PINS
                  if not args.targets or domain in known]
    if args.domains:
        wanted = {d.strip().lower() for d in args.domains.split(",") if d.strip()}
        stores = [s for s in stores if s["domain"] in wanted]
    stores = stores[args.offset:]
    if args.limit:
        stores = stores[: args.limit]
    if args.public_http and args.count:
        print(len(stores))
        return 0
    done = set()
    if os.path.exists(args.out):
        for line in Path(args.out).read_text(encoding="utf-8").splitlines():
            if line.strip():
                old = json.loads(line)
                if (old.get("transport") == "public_http") != args.public_http:
                    ap.error("choose a separate output file for each transport mode")
                done.add(old["domain"])
    todo = [s for s in stores if s["domain"] not in done]
    print(f"{len(todo)} stores to measure ({len(done)} already in {args.out})", flush=True)
    sem = asyncio.Semaphore(args.concurrency)
    cascade = ScraperCascade()
    lock = asyncio.Lock()
    finished = 0
    client = (httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8), follow_redirects=True, max_redirects=8,
                                event_hooks={"request": [_check_public_store_request]}, headers={"Accept-Encoding": "identity"})
              if args.public_http else AsyncSession(impersonate=CHROME_TARGET))
    async with client as session:
        async def run(store):
            nonlocal finished
            async with sem:
                sink: list = []
                try:
                    if args.public_http:
                        urls = PINS[store["domain"]][:args.max_attempts or None]
                        rec = await public_http_store(session, cascade, store, urls)
                    else:
                        rec = await asyncio.wait_for(measure_store(store, session, cascade, sink=sink), STORE_TIMEOUT)
                except Exception as exc:
                    rec = {"name": store["name"], "domain": store["domain"], "discovery": "none", "outcome": "UNREACHABLE", "pages": [], "error": type(exc).__name__}
                    if args.public_http:
                        rec.update(transport="public_http", discovery="pinned", outcome="ERROR")
                    measured = [p for p in sink if p.get("class")]
                    if measured:   # the store ran out of time AFTER some pages were measured: keep them (they used to be thrown away and the store scored UNREACHABLE)
                        real = {p["class"] for p in measured} - {"NOT_A_PRODUCT"}
                        order = ["WRONG", "VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "OUT_OF_STOCK", "NO_PRICE"]
                        rec["pages"] = measured
                        rec["outcome"] = next((c for c in order if c in real), "NO_PRODUCT_FOUND")
                        rec["discovery"] = "timeout_partial"
            async with lock:
                with open(args.out, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
                if not args.public_http:
                    archive_row(rec, args.out)
                priced_pages = [p["url"] for p in rec.get("pages", []) if p.get("url") and p.get("price")]
                if args.pins and not args.public_http and rec.get("discovery") != "pinned" and priced_pages:
                    # only pages that really returned a price are pinned: a failed or non-product page pinned once would be measured (and fail) forever
                    PINS[rec["domain"]] = priced_pages[:MAX_ATTEMPTS]
                    write_json_atomic(args.pins, PINS)
                finished += 1
                if finished % 10 == 0:
                    print(f"  {finished}/{len(todo)} done", flush=True)
        await asyncio.gather(*(run(s) for s in todo))
    summarize(args.out, args.diagnosis)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
