import re
import logging
from enum import Enum
from dataclasses import dataclass
from typing import Optional, Dict

from app.scraper.antibot_detector import interstitial_wall
from app.scraper.page_type import has_priced_product_jsonld

logger = logging.getLogger("pricehound.response_classifier")


class ResponseCategory(str, Enum):
    VALID_PRODUCT_PAGE = "VALID_PRODUCT_PAGE"
    PARTIAL_PRODUCT_PAGE = "PARTIAL_PRODUCT_PAGE"
    JS_SHELL = "JS_SHELL"
    EMPTY_SHELL = "EMPTY_SHELL"
    LOGIN_WALL = "LOGIN_WALL"
    CONSENT_WALL = "CONSENT_WALL"
    COOKIE_REQUIRED = "COOKIE_REQUIRED"
    RATE_LIMITED = "RATE_LIMITED"
    SOFT_BLOCK = "SOFT_BLOCK"
    GEO_BLOCK = "GEO_BLOCK"
    REGION_MISMATCH = "REGION_MISMATCH"
    LANGUAGE_REDIRECT = "LANGUAGE_REDIRECT"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    API_BLOCKED = "API_BLOCKED"
    BROWSER_REQUIRED = "BROWSER_REQUIRED"
    PRODUCT_REMOVED = "PRODUCT_REMOVED"
    STALE_CACHE_PAGE = "STALE_CACHE_PAGE"
    TEMPORARY_SERVER_ERROR = "TEMPORARY_SERVER_ERROR"
    CAPTCHA_CHALLENGE = "CAPTCHA_CHALLENGE"
    NETWORK_FAILURE = "NETWORK_FAILURE"
    NOT_FOUND = "NOT_FOUND"


@dataclass
class ClassificationResult:
    category: ResponseCategory
    confidence: float
    reason: str
    challenge_type: Optional[str] = None
    suggested_next_layer: Optional[str] = None
    canonical_url: Optional[str] = None
    redirect_url: Optional[str] = None
    has_jsonld: bool = False
    has_nextdata: bool = False
    has_price_pattern: bool = False
    has_title_pattern: bool = False
    is_out_of_stock: bool = False
    is_discontinued: bool = False
    content_length: int = 0


# Exact signature patterns for challenges
CHALLENGE_PATTERNS = [
    ("CLOUDFLARE_TURNSTILE", re.compile(r"(?:challenge-platform/h/|cf-browser-verification|just a moment\.\.\.|checking your browser|cf-mitigated=[\"']challenge[\"']|<title>[^<]*(?:Just a moment|Attention Required! \| Cloudflare)[^<]*</title>)", re.I)),
    ("DATADOME", re.compile(r"(?:datadome|captcha-delivery\.com|dd_cookie|geo\.captcha-delivery\.com|<title>[^<]*DataDome[^<]*</title>)", re.I)),
    ("PERIMETERX", re.compile(r"(?:perimeterx|px-captcha|_px3|_pxhd|humansecurity\.com|<title>[^<]*(?:Access to this page has been denied|PerimeterX)[^<]*</title>)", re.I)),
    ("AKAMAI", re.compile(r"(?:akamai-bot|ak_bmsc|ak-bm-telemetry|akamaihd\.net/challenge|Reference&#32;&#35;18)", re.I)),
    ("KASADA", re.compile(r"(?:kasada|kpsdk|k-inline-script)", re.I)),
    ("AMAZON_CAPTCHA", re.compile(r"(?:enter the characters you see below|robot check|api-services-support@amazon\.com)", re.I)),
    ("WALMART_SHIELD", re.compile(r"(?:verify your identity|shield\.target\.com|sec-cpt-if|sec-if-cpt-container|robot or human\?)", re.I)),
    ("GENERIC_CAPTCHA", re.compile(r"(?:g-recaptcha|hcaptcha|cf-turnstile|geetest|funcaptcha)", re.I)),
]

GEO_BLOCK_PATTERNS = [
    re.compile(r"(?:not available in your (?:country|region|location)|shipping restrictions apply to your location|we do not ship to your country)", re.I),
    re.compile(r"(?:geoblocked|geo-restricted|access from your territory is restricted|restricted region)", re.I),
]

PRODUCT_REMOVED_PATTERNS = [
    re.compile(r"(?:this product is no longer available|discontinued by manufacturer|item has been removed|product unavailable|out of catalog)", re.I),
    re.compile(r"(?:page you requested cannot be found|looking for something\? we're sorry|404 - page not found)", re.I),
]

LOGIN_WALL_PATTERNS = [
    re.compile(r"(?:sign in to view|log in to see price|members only price|please log in to continue|exclusive for members)", re.I),
    re.compile(r"(?:auth0|clerk\.com|accounts\.google\.com/signin|oauth/authorize)", re.I),
]

CONSENT_WALL_PATTERNS = [
    re.compile(r"(?:onetrust-consent-sdk|cookiebot|didomi|cookie-consent-modal|accept all cookies to proceed)", re.I),
]

COOKIE_REQUIRED_PATTERNS = [
    re.compile(r"(?:cookies (?:must be|are) enabled|please enable cookies|browser does not support cookies)", re.I),
]

SOFT_BLOCK_PATTERNS = [
    re.compile(r"(?:access to this page has been denied|pardon our interruption|temporarily unavailable|unusual traffic detected|ip address blocked)", re.I),
    re.compile(r"(?:403 forbidden|access denied|request blocked|forbidden by administrative rules)", re.I),
]

PRICE_PATTERNS = [
    re.compile(r"[\$₹€£¥]\s*\d+(?:[.,]\d{2})?"),
    re.compile(r"\b(?:USD|INR|EUR|GBP|CAD|AUD|JPY)\s*\d+(?:[.,]\d{2})?", re.I),
    re.compile(r'"price"\s*:\s*"?\d+(?:\.\d+)?"?'),
    re.compile(r'"lowPrice"\s*:\s*"?\d+(?:\.\d+)?"?'),
]

TITLE_PATTERNS = [
    re.compile(r'<meta\s+property=["\']og:title["\']\s+content=["\']([^"\']+)["\']', re.I),
    re.compile(r'<h1[^>]*>([^<]+)</h1>', re.I),
    re.compile(r'"name"\s*:\s*"([^"]+)"'),
]


_EXPLICIT_CHALLENGE_TITLE = re.compile(r'<title>[^<]*(?:Just a moment|Attention Required|Access to this page has been denied|Robot or human|Robot Check|Security Check|Security Challenge)[^<]*</title>', re.I)
_ACTIVE_TURNSTILE = re.compile(r"""cf-mitigated=['"]challenge['"]|id=['"]challenge-stage['"]""", re.I)
RICH_PRODUCT_PAGE_MIN_CHARS = 25000


def is_rich_priced_product_page(html: str) -> bool:
    """
    A large document whose own JSON-LD declares a Product with a priced offer, and which does not announce itself as a challenge, is a product page
    whatever tokens it carries (reCAPTCHA field names in a form helper, an auth0 data attribute for the account menu) and whatever status the tool
    reported. A real challenge or maintenance page is small and never carries priced Product JSON-LD. (BarkBox: 700 KB page, $29/$24, had been
    classed CAPTCHA/LOGIN_WALL on those tokens.) Which product it is stays the trust gate's question.
    """
    if not html or len(html) <= RICH_PRODUCT_PAGE_MIN_CHARS:
        return False
    if _EXPLICIT_CHALLENGE_TITLE.search(html) or _ACTIVE_TURNSTILE.search(html):
        return False
    return has_priced_product_jsonld(html)


class ResponseClassifier:
    """
    Intelligent response classification engine analyzing HTTP status, HTML content,
    headers, and DOM features to categorize responses and steer escalation.
    """

    @staticmethod
    def classify(
        status_code: int,
        html: str = "",
        headers: Optional[Dict[str, str]] = None,
        content_length: int = 0,
        url: str = ""
    ) -> ClassificationResult:
        content_len = len(html) if html else content_length
        rich_product = bool(html) and is_rich_priced_product_page(html)
        h_lower = {k.lower(): v for k, v in (headers or {}).items()}

        # 1. Check for Meta Refresh / Canonical Redirects
        canonical_url = None
        redirect_url = None
        if html:
            m_can = re.search(r'<link\s+rel=["\']canonical["\']\s+href=["\']([^"\']+)["\']', html, re.I)
            if m_can:
                canonical_url = m_can.group(1).strip()

            m_ref = re.search(r'<meta\s+http-equiv=["\']refresh["\']\s+content=["\'][^;]+;\s*url=([^"\']+)["\']', html, re.I)
            if m_ref:
                redirect_url = m_ref.group(1).strip()

        # 2. Network / Server Failure
        if status_code in (0, 502, 503, 504, 521, 522, 524):
            if html and not rich_product and any(p[1].search(html) for p in CHALLENGE_PATTERNS):
                return ClassificationResult(
                    category=ResponseCategory.CAPTCHA_CHALLENGE,
                    confidence=0.95,
                    reason="Cloudflare / WAF 503 challenge page",
                    challenge_type="CLOUDFLARE_503",
                    suggested_next_layer="L2_CURL_CFFI_OR_CAMOUFOX",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )
            return ClassificationResult(
                category=ResponseCategory.TEMPORARY_SERVER_ERROR if status_code in (502, 503, 504) else ResponseCategory.NETWORK_FAILURE,
                confidence=0.9,
                reason=f"Server/Network error status code: {status_code}",
                suggested_next_layer="RETRY_BACKOFF",
                canonical_url=canonical_url,
                redirect_url=redirect_url,
                content_length=content_len
            )

        # 3. Not Found
        if status_code in (404, 410):
            return ClassificationResult(
                category=ResponseCategory.NOT_FOUND,
                confidence=0.98,
                reason=f"HTTP status code: {status_code} (Product page not found)",
                suggested_next_layer="DISCOVER_COMPETITOR_STORES",
                canonical_url=canonical_url,
                redirect_url=redirect_url,
                content_length=content_len
            )

        # 4. Rate Limited
        if status_code == 429 or "retry-after" in h_lower:
            return ClassificationResult(
                category=ResponseCategory.RATE_LIMITED,
                confidence=0.99,
                reason=f"HTTP 429 Too Many Requests (Rate limited by {url})",
                suggested_next_layer="PACER_BACKOFF_OR_PROXY_ROTATE",
                canonical_url=canonical_url,
                redirect_url=redirect_url,
                content_length=content_len
            )

        # 5. Deep Body Analysis
        if html:
            # A0. Interstitial walls: a tiny challenge / queue document (Akamai bm-verify, AWS WAF, Alibaba punish, "Client Challenge", Baleen, F5 Shape ...)
            wall = interstitial_wall(html)
            if wall:
                return ClassificationResult(
                    category=ResponseCategory.CAPTCHA_CHALLENGE,
                    confidence=0.95,
                    reason=f"Detected anti-bot interstitial: {wall['provider']}",
                    challenge_type=wall["provider"].upper(),
                    suggested_next_layer="L5_CAMOUFOX_OR_PLAYWRIGHT",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

            # A. Anti-Bot Challenges (CAPTCHA / Turnstile / DataDome / PerimeterX)
            for c_name, pattern in CHALLENGE_PATTERNS:
                if pattern.search(html):
                    # Guard against false positives on rich HTTP 200 catalog pages with passive scripts
                    if rich_product:
                        continue   # a priced Product in the page's own JSON-LD: the token is ambient, at any status
                    if status_code in (200, 201, 202, 204) and content_len > 25000:
                        is_explicit_challenge_title = bool(re.search(r'<title>[^<]*(?:Just a moment|Attention Required|Access to this page has been denied|Robot or human|Robot Check|Security Check|Security Challenge)[^<]*</title>', html, re.I))
                        is_active_turnstile = bool(re.search(r'cf-mitigated=[\'"]challenge[\'"]|id=[\'"]challenge-stage[\'"]', html, re.I))
                        if not is_explicit_challenge_title and not is_active_turnstile:
                            # Rich, 200 OK page with ambient CDN/script token — not a blocking interstitial
                            continue

                    return ClassificationResult(
                        category=ResponseCategory.CAPTCHA_CHALLENGE,
                        confidence=0.95,
                        reason=f"Detected anti-bot security challenge: {c_name}",
                        challenge_type=c_name,
                        suggested_next_layer="L5_CAMOUFOX_OR_PLAYWRIGHT",
                        canonical_url=canonical_url,
                        redirect_url=redirect_url,
                        content_length=content_len
                    )

            # B. Geo-Block Detection
            for p in GEO_BLOCK_PATTERNS:
                if p.search(html):
                    return ClassificationResult(
                        category=ResponseCategory.GEO_BLOCK,
                        confidence=0.92,
                        reason="Content blocked by regional/territory geo-fencing",
                        suggested_next_layer="GEO_PROXY_OR_VAULT",
                        canonical_url=canonical_url,
                        redirect_url=redirect_url,
                        content_length=content_len
                    )

            # C. Product Removed / Discontinued Detection
            for p in PRODUCT_REMOVED_PATTERNS:
                if p.search(html) and content_len < 15000 and not any(pt.search(html) for pt in PRICE_PATTERNS):
                    return ClassificationResult(
                        category=ResponseCategory.PRODUCT_REMOVED,
                        confidence=0.9,
                        reason="Product has been permanently removed or discontinued by retailer",
                        is_discontinued=True,
                        suggested_next_layer="DISCOVER_COMPETITOR_STORES",
                        canonical_url=canonical_url,
                        redirect_url=redirect_url,
                        content_length=content_len
                    )

            # D. Soft Blocks (HTTP 200/401/403/418/451 with access denied messages or status)
            if not rich_product and (status_code in (401, 403, 418, 451) or (status_code == 200 and content_len < 15000)):
                for p in SOFT_BLOCK_PATTERNS:
                    if p.search(html):
                        return ClassificationResult(
                            category=ResponseCategory.SOFT_BLOCK,
                            confidence=0.92,
                            reason="Soft block: Access Denied / Unusual Traffic message",
                            challenge_type="SOFT_BLOCK",
                            suggested_next_layer="L2_TLS_IMPERSONATION",
                            canonical_url=canonical_url,
                            redirect_url=redirect_url,
                            content_length=content_len
                        )
                if status_code in (401, 403, 418, 451):
                    is_geo = status_code == 418 or "unavailable" in (html or "").lower()
                    return ClassificationResult(
                        category=ResponseCategory.GEO_BLOCK if is_geo else ResponseCategory.SOFT_BLOCK,
                        confidence=0.90,
                        reason=f"HTTP {status_code} client rejection / WAF block without product markup",
                        challenge_type=f"HTTP_{status_code}_WAF_BLOCK",
                        suggested_next_layer="GEO_PROXY_OR_VAULT" if is_geo else "L2_TLS_IMPERSONATION",
                        canonical_url=canonical_url,
                        redirect_url=redirect_url,
                        content_length=content_len
                    )

            # E. Cookie Required
            if any(p.search(html) for p in COOKIE_REQUIRED_PATTERNS) and content_len < 10000:
                return ClassificationResult(
                    category=ResponseCategory.COOKIE_REQUIRED,
                    confidence=0.9,
                    reason="Retailer requires browser cookies to be enabled",
                    suggested_next_layer="COOKIE_BOOTSTRAP_AND_RENDER",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

            # F. Login Walls
            if not rich_product and any(p.search(html) for p in LOGIN_WALL_PATTERNS):
                return ClassificationResult(
                    category=ResponseCategory.LOGIN_WALL,
                    confidence=0.88,
                    reason="Product requires user authentication or member login",
                    suggested_next_layer="SESSION_VAULT_INJECT",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

            # G. Consent Walls
            if any(p.search(html) for p in CONSENT_WALL_PATTERNS) and content_len < 8000:
                return ClassificationResult(
                    category=ResponseCategory.CONSENT_WALL,
                    confidence=0.85,
                    reason="Blocked by cookie/GDPR consent interstitial wall",
                    suggested_next_layer="COOKIE_BOOTSTRAP_AND_RENDER",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

            # H. JS Shell / Empty Client-Side App
            has_nextdata = "__NEXT_DATA__" in html
            has_jsonld = 'application/ld+json' in html
            has_price = any(p.search(html) for p in PRICE_PATTERNS)
            has_title = any(p.search(html) for p in TITLE_PATTERNS)

            # React/Vue/SPA JS Shell check
            is_spa_shell = bool(re.search(r'<div\s+id=["\'](?:root|app|__next)["\']', html, re.I)) or bool(re.search(r'<script[^>]+src=["\'][^"\']*(?:bundle|app|main|chunk)[^"\']*\.js["\']', html, re.I))
            if content_len < 10000 and not has_price and not has_jsonld and is_spa_shell:
                return ClassificationResult(
                    category=ResponseCategory.JS_SHELL,
                    confidence=0.9,
                    reason="Client-side SPA shell without SSR hydrated product state",
                    has_nextdata=has_nextdata,
                    has_jsonld=has_jsonld,
                    has_price_pattern=has_price,
                    has_title_pattern=has_title,
                    suggested_next_layer="L5_CAMOUFOX_RENDER",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

            # Empty shell check: <500 bytes with no structure
            if content_len < 500 and not has_price and not has_title:
                return ClassificationResult(
                    category=ResponseCategory.EMPTY_SHELL,
                    confidence=0.95,
                    reason="Empty response shell with zero markup structure",
                    suggested_next_layer="L5_CAMOUFOX_RENDER",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )


            # I. Valid or Partial Product Page
            if (has_jsonld or has_nextdata or has_price) and has_title:
                return ClassificationResult(
                    category=ResponseCategory.VALID_PRODUCT_PAGE,
                    confidence=0.96,
                    reason="Complete product page with valid title and price structures",
                    has_nextdata=has_nextdata,
                    has_jsonld=has_jsonld,
                    has_price_pattern=has_price,
                    has_title_pattern=has_title,
                    suggested_next_layer=None,
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

            if has_title or has_price:
                return ClassificationResult(
                    category=ResponseCategory.PARTIAL_PRODUCT_PAGE,
                    confidence=0.8,
                    reason="Partial product content found (missing either title or price node)",
                    has_nextdata=has_nextdata,
                    has_jsonld=has_jsonld,
                    has_price_pattern=has_price,
                    has_title_pattern=has_title,
                    suggested_next_layer="HYDRATE_AND_EXTRACT",
                    canonical_url=canonical_url,
                    redirect_url=redirect_url,
                    content_length=content_len
                )

        # Fallback for 401/403 Forbidden / Soft Block
        if status_code in (401, 403):
            return ClassificationResult(
                category=ResponseCategory.SOFT_BLOCK,
                confidence=0.88,
                reason=f"Access forbidden by WAF or security rule (HTTP {status_code})",
                suggested_next_layer="L2_TLS_IMPERSONATION",
                canonical_url=canonical_url,
                redirect_url=redirect_url,
                content_length=content_len
            )

        # Default fallback if 200 OK
        if status_code == 200:
            return ClassificationResult(
                category=ResponseCategory.VALID_PRODUCT_PAGE,
                confidence=0.75,
                reason="HTTP 200 OK response",
                canonical_url=canonical_url,
                redirect_url=redirect_url,
                content_length=content_len
            )

        return ClassificationResult(
            category=ResponseCategory.NETWORK_FAILURE,
            confidence=0.5,
            reason=f"Unknown response condition (status {status_code})",
            canonical_url=canonical_url,
            redirect_url=redirect_url,
            content_length=content_len
        )

