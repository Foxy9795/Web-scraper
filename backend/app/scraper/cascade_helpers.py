"""Pure helper functions for the scrape cascade (challenge-page detection, URL keyword extraction). Re-exported by app.scraper.cascade."""
from typing import Optional
from typing import Tuple
from urllib.parse import urlparse
import importlib.util
import re
import urllib.parse

from app.scraper.antibot_detector import antibot_detector
from app.scraper.cascade_data import STRICT_CHALLENGE_SIGNATURES, CHALLENGE_SIGNATURES


def _strip_scripts_and_styles(html: str) -> str:
    """Remove <script> and <style> blocks to get only visible text for challenge detection."""
    cleaned = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r'<style[^>]*>.*?</style>', '', cleaned, flags=re.DOTALL | re.IGNORECASE)
    return cleaned

def decodable_accept_encoding() -> str:
    """
    The Accept-Encoding an httpx request may advertise: only the codings THIS install can undo. httpx decodes gzip/deflate itself, `br` needs the
    `brotli`/`brotlicffi` package and `zstd` the `zstandard` package; without the package it hands the compressed bytes back as if they were text
    (jdsports.com answered the browser-style "gzip, deflate, br, zstd" with Brotli and layer 1 returned 969 characters of binary as the page).
    """
    def has(module: str) -> bool:
        try:
            return importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            return False

    codings = ["gzip", "deflate"]
    if has("brotli") or has("brotlicffi"):
        codings.append("br")
    if has("zstandard"):
        codings.append("zstd")
    return ", ".join(codings)


UNDECODED_CONTROL_RATIO = 0.05   # recorded: 22% for an undecoded Brotli body, at most 0.25% over 426 real pages


def looks_like_undecoded_body(text: str) -> bool:
    """
    True when the "text" is a compressed or binary body whose Content-Encoding was never undone, not a document. Real markup, JSON and plain text carry
    almost no control characters (C0 except tab/CR/LF, DEL, C1, U+FFFD); a compressed stream decoded as text is about a fifth control characters.
    """
    sample = (text or "")[:4000]
    if len(sample) < 100:
        return False
    controls = sum(1 for c in sample if (ord(c) < 32 and c not in "\t\n\r") or 0x7F <= ord(c) <= 0x9F or c == "\ufffd")
    return controls / len(sample) > UNDECODED_CONTROL_RATIO


_HUMAN_CHECK_TITLE = re.compile(
    r"human verification|are you a (?:robot|human)|verify (?:real visitors|you are (?:a )?human|that you are human)|thank you for your patience|pardon our interruption|"
    r"request unsuccessful|checking your browser|please verify you|one more step|you have been blocked|unusual traffic|just a moment|attention required|security check|"
    r"potvrďte|アクセスを遮断|접속이 잠시 제한|não é possível acessar|site is currently unavailable|this page isn't working|"
    r"jūs neesat robots|вы не робот|ar esate robotas|oletko robotti|czy jesteś robotem|sind sie ein roboter|êtes-vous un robot|eres un robot|sei un robot|ben je een robot",
    re.I
)


def _has_priced_product(html: str) -> bool:
    from app.scraper.page_type import has_priced_product_jsonld
    return has_priced_product_jsonld(html)



def is_browser_error_page(html: str) -> bool:
    """
    True when the page is Chromium's or Firefox's internal connection error page
    (e.g. chrome-error://chromewebdata/, net::ERR_*, DNS failure, proxy refusal).
    These contain the target domain in the title but are NOT real rendered product pages.
    """
    if not html:
        return True
    sample = html[:10000].lower()
    error_patterns = [
        'chrome-error://',
        'this site can’t be reached',
        'this site cannot be reached',
        'no internet',
        'err_connection_refused',
        'err_proxy_connection_failed',
        'err_proxy_connection_refused',
        'err_name_not_resolved',
        'err_tunnel_connection_failed',
        'err_empty_response',
        'err_timed_out',
        'err_connection_reset',
        'err_connection_closed',
        'err_aborted',
        'dns_probe_finished_nxdomain',
        'server not found',
        'the connection was reset',
        'the proxy server is refusing connections',
    ]
    return any(p in sample for p in error_patterns)


def is_cdn_security_block(html: str) -> bool:
    """
    True when a CDN (Akamai, CloudFront, DataDome, Kasada) returns an edge block,
    security failover, or access denied interstitial.
    """
    if not html:
        return True
    sample = html[:25000].lower()
    
    # Akamai edge blocks & security failover
    if '/securityfailover/' in sample:
        return True
    if 'akamai reference id' in sample or 'errors.edgesuite.net' in sample:
        return True
    if 'reference #' in sample and ('access denied' in sample or 'edgesuite' in sample):
        return True
    if 'sierra.com: something went wrong' in sample and 'ref#:' in sample:
        return True
    if 'id="ref-id"' in sample or "id='ref-id'" in sample:
        return True
        
    # CloudFront 403 request blocked
    if 'generated by cloudfront' in sample and ('403 error' in sample or 'request blocked' in sample or 'request could not be satisfied' in sample):
        return True
        
    # DataDome interstitials & tags
    if 'datadome device check' in sample or 'geo.captcha-delivery.com' in sample or 'ct.captcha-delivery.com' in sample:
        return True
    if 'window.ddjskey' in sample or 'dd.neimanmarcus.com' in sample:
        return True
        
    # Kasada interstitials
    if 'sec-if-cpt-container' in sample or 'sec-bc-button-parent' in sample:
        return True
        
    # Maintenance wall pages (e.g. Patagonia bot interstitial)
    if 'maintenance / closed notice' in sample or "we're currently making updates to our website" in sample:
        return True
        
    return False

def is_challenge_page(html: str, status_code: int = 200, headers: Optional[dict] = None) -> bool:
    """
    Detects whether the returned HTML is an anti-bot challenge / captcha / block page.
    Delegates to the enterprise antibot_detector engine with two-tier regex fallback.
    """
    if is_browser_error_page(html):
        return True
    if is_cdn_security_block(html):
        return True

    diagnosis = antibot_detector.diagnose(html=html, status_code=status_code, headers=headers)
    if diagnosis.is_blocked:
        return True

    if status_code in [403, 429, 503]:
        return True
    if not html or len(html) < 400:
        return True

    html_lower = html.lower()
    is_large_page = len(html) > 10000
    if len(html) < 60000 or not _has_priced_product(html):
        # Interstitials that announce themselves in the title (seen on Coolblue, Digitec, Galaxus, Newegg, Dr. Martens, COS in measured runs): they were being read as
        # "a real page with no price", which hid the wall and let the browser tier count them toward its stop rule.
        title = re.search(r"<title[^>]*>(.*?)</title>", html_lower, re.S)
        if title and _HUMAN_CHECK_TITLE.search(title.group(1)):
            return True

    search_target = html_lower
    if is_large_page:
        # Strip script and style tags to prevent CDN analytics scripts from causing false positives
        search_target = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', html_lower, flags=re.DOTALL)

    # Core signatures: check against stripped text for large pages
    for sig in CHALLENGE_SIGNATURES:
        if re.search(sig, search_target if not sig.startswith("<title") else html_lower):
            return True

    # Broad terms such as "blocked" and "perimeter" are only reliable on
    # small interstitial pages. Provider-specific checks above handle large
    # challenge documents without flagging legitimate product copy.
    if not is_large_page:
        for sig in STRICT_CHALLENGE_SIGNATURES:
            if re.search(sig, html_lower):
                return True

    return False

def _extract_amazon_asin_or_keywords(url: str) -> Tuple[str, str]:
    """Extracts ASIN (e.g. B0...) and fallback title keywords from Amazon URLs."""
    m = re.search(r"/(?:dp|gp/product|p|product)/([A-Z0-9]{10})", url, re.IGNORECASE)
    asin = m.group(1).upper() if m else ""
    if not asin:
        m2 = re.search(r"/([A-Z0-9]{10})(?:[/?]|$)", url)
        asin = m2.group(1).upper() if m2 else ""

    parsed = urlparse(url)
    query_params = urllib.parse.parse_qs(parsed.query)
    for key in ["k", "keywords", "field-keywords", "q", "query"]:
        if key in query_params and query_params[key][0]:
            return asin, query_params[key][0].replace("+", " ")

    slug = parsed.path.strip("/").split("/")[0].replace("-", " ")
    if slug == "s":
        slug = ""
    return asin, slug

def _extract_keywords_from_url(url: str) -> str:
    """
    Extracts human-readable product keywords from any e-commerce URL path.
    Works for Walmart, Nike, Best Buy, Flipkart, Newegg, B&H Photo, Amazon, etc.
    
    Examples:
        /ip/Sony-WH-1000XM5-.../141014169 → "Sony WH 1000XM5 Wireless Noise Canceling Headphones"
        /t/vomero-18-mens-road-running-shoes-wid → "vomero 18 mens road running shoes"
        /sony-wh-1000xm5-active-noise-.../p/itm5e4905cf71ba8 → "sony wh 1000xm5 active noise cancellation"
        /dp/B09XS7JWHH → "B09XS7JWHH" (ASIN used as search keyword)
    """
    parsed = urlparse(url)
    path = parsed.path.strip("/")

    # Also extract query parameters (many stores put search keywords in query parameters)
    query_params = urllib.parse.parse_qs(parsed.query)
    for key in ["q", "query", "name", "searchTerm", "keyword", "keywords", "k", "st", "_nkw", "d", "Ntt", "text", "term", "searchText", "search", "search_query"]:
        if key in query_params and query_params[key] and query_params[key][0].strip():
            return query_params[key][0].strip().replace("+", " ")


    # Remove file extensions
    path = re.sub(r"\.(html|htm|php|asp|aspx|jsp|p)$", "", path)

    # Split path into segments
    segments = [s for s in path.split("/") if s]

    # Filter out short/ID-like segments and path noise
    candidates = []
    for seg in segments:
        # Skip pure numeric segments and common path prefixes
        if re.match(r"^[0-9]+$", seg):
            continue
        if seg.lower() in {"dp", "ip", "gp", "product", "p", "c", "t", "w", "s", "site", "itm", "pd", "pdp", "search", "searchpage", "buy"}:
            continue
        if re.match(r"^itm[a-f0-9]+$", seg, re.IGNORECASE):
            continue
        candidates.append(seg)

    if not candidates:
        # Check for Amazon-style ASIN or eBay item ID
        for i, seg in enumerate(segments):
            if seg.lower() in {"dp", "gp"} and i + 1 < len(segments):
                asin = segments[i + 1]
                if re.match(r"^[A-Z0-9]{10}$", asin, re.IGNORECASE):
                    return asin.upper()
            if seg.lower() == "itm" and i + 1 < len(segments):
                return segments[i + 1]
        return ""

    # Pick the longest descriptive segment (most likely the product slug)
    best = max(candidates, key=len)
    best = re.sub(r"\.product\.\d+", "", best, flags=re.IGNORECASE)
    best = re.sub(r"\.p\.\d+", "", best, flags=re.IGNORECASE)

    # If the only candidate is an ASIN or Newegg ID, return it directly
    if re.match(r"^[A-Z0-9]{10}$", best, re.IGNORECASE) or re.match(r"^N[0-9E]+$", best):
        return best.upper()

    # Clean up: replace hyphens, underscores with spaces; remove trailing IDs
    cleaned = re.sub(r"[-_/.]+", " ", best)
    # Remove trailing numeric IDs like /141014169 or /6505727
    cleaned = re.sub(r"\s+\d{5,}$", "", cleaned)
    # Remove leading/trailing generic terms
    cleaned = re.sub(r"\b(REG|reg|SKU|sku|product|prod)\b", "", cleaned, flags=re.IGNORECASE)

    return cleaned.strip()


# Statuses a store (or the tool's navigation) may report on a page that nevertheless rendered a complete product page.
RENDERED_DESPITE_STATUS = (403, 503)


def rendered_product_despite_status(html: str, status: int) -> bool:
    """
    True when a browser tool reported an error status but handed back a large page whose own JSON-LD declares a priced Product and that is not a
    challenge page. Such a body is a rendered product page (BarkBox), so `_read` must not discard it as an error page. A real challenge/maintenance body
    never carries priced Product JSON-LD, so it stays discarded; which product the page is about is still decided by the redirect check and the trust gate.
    """
    from app.scraper.response_classifier import is_rich_priced_product_page   # local import: response_classifier does not import this module, keep it that way
    return status in RENDERED_DESPITE_STATUS and is_rich_priced_product_page(html) and not is_challenge_page(html)


_CANONICAL_RE = re.compile(r"""<link[^>]+rel=["']canonical["'][^>]*href=["']([^"']+)["']|<link[^>]+href=["']([^"']+)["'][^>]*rel=["']canonical["']""", re.I)
_OG_URL_RE = re.compile(r"""<meta[^>]+property=["']og:url["'][^>]*content=["']([^"']+)["']""", re.I)


def _site_key(host: str) -> str:
    from app.scraper.trust import registrable_site
    return registrable_site((host or "").lower().removeprefix("www."))


def _slug_tokens(path: str) -> set:
    last = [seg for seg in (path or "").strip("/").split("/") if seg][-1:] or [""]
    return {tok for tok in re.split(r"[^a-z0-9]+", last[0].lower().rsplit(".", 1)[0]) if len(tok) >= 3 or tok.isdigit()}


def canonical_points_elsewhere(html: str, url: str) -> bool:
    """
    True when the page names a canonical address on ANOTHER site whose last path segment shares nothing with the requested product's: the store redirected this product
    to a different site's page. The same slug on a sister site (jbl.com/1046.html -> harmanaudio.com/1046.html) is the same product and is kept.
    """
    if not html or not url:
        return False
    head = html[:200_000]
    m = _CANONICAL_RE.search(head) or _OG_URL_RE.search(head)
    if not m:
        return False
    canonical = next((g for g in m.groups() if g), "")
    try:
        c, u = urlparse(canonical), urlparse(url)
    except ValueError:
        return False
    if not c.netloc or not u.netloc:
        return False
    if _site_key(c.netloc) == _site_key(u.netloc):
        return False
    return not (_slug_tokens(c.path) & _slug_tokens(u.path))
