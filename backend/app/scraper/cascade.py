import asyncio
import os
import contextvars
import logging
import random
import re
import json
import time
import urllib.parse
from typing import Optional, Tuple, Dict, List
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup

from app.core.config import settings
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.stores import get_parser_for_url
from app.scraper.stock_signals import page_says_unavailable, page_says_not_yet_available, data_says_unavailable, infer_stock_from_page, visible_evidence_overrides_schema_out_of_stock, has_active_purchase_control, product_stock_soup, stock_badge_says_unavailable, pending_stock_detail
from app.scraper.provenance import build_price_witness
from app.services.telemetry_stream import emit_scrape_event
from app.scraper import embedded_by_id, list_price, page_type, platform_currency
from app.services.currency import infer_currency_from_domain_or_text
from app.services.store_registry import ASSET_EXT_RE, is_genuine_product_pdp_url
from app.scraper.official_api_resolvers import OfficialApiResolvers
from app.scraper.platform_apis import PlatformApis, shopify_handle
from app.scraper.platform_apis_extra import PlatformApisExtra
from app.scraper.proxy_rotator import proxy_manager
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.polite_scraper import circuit_breaker, scrape_lock_manager, rate_limiter, robots_policy, scrape_cache
from app.scraper.adaptive_locator import adaptive_locator
from app.scraper.captcha_sidecar_bridge import captcha_sidecar
from app.scraper.akamai_sensor import akamai_sensor
from app.scraper.antibot_detector import antibot_detector
from app.scraper.ad_blocker import ad_blocker
from app.scraper.browser_profile_storage import browser_profile_storage
from app.scraper.managed_scraper_bridge import managed_scraper
from app.scraper.smart_header_generator import SmartHeaderGenerator
from app.scraper.diagnostic_logger import diagnostic_collector, ScrapeDiagnostic, FailureReason
from app.scraper.newegg_solver import newegg_solver
from app.scraper.response_classifier import ResponseCategory, ResponseClassifier
from app.scraper.session_manager import session_manager
from app.scraper.autoscaled_pool import autoscaled_pool
from app.scraper.html_product_engine import extract_from_html
from app.scraper import api_miner, offer_details, selector_memory
from app.scraper.corroboration import assess as assess_corroboration, CONFLICT as CORROBORATION_CONFLICT
from app.scraper import browser_setup, browser_tools, wall_vendor
from app.scraper.cascade_data import (  # noqa: F401  (re-exported: other modules and tests import these from cascade)
    STRICT_CHALLENGE_SIGNATURES,
    CHALLENGE_SIGNATURES,
    HARD_ANTI_BOT_DOMAINS,
    STORE_SEARCH_ENDPOINTS,
    STORE_SEARCH_PRICE_SELECTORS,
    STORE_SEARCH_TITLE_SELECTORS,
    STORE_SEARCH_IMAGE_SELECTORS,
)
from app.scraper.cascade_helpers import (  # noqa: F401
    _strip_scripts_and_styles,
    decodable_accept_encoding,
    looks_like_undecoded_body,
    is_challenge_page,
    rendered_product_despite_status,
    canonical_points_elsewhere,
    _extract_amazon_asin_or_keywords,
    _extract_keywords_from_url,
)
from app.scraper.fetch_policy import get_with_retry, parse_retry_after, retry_optional, redirect_is_suspicious, retry_after_registry, retry_fetch
from app.scraper.trust import (
    validate_scraped, detect_page_currency, PAGE_STRUCTURED, PAGE_DOM, OFFICIAL_API, SEARCH_CARD, THIRD_PARTY_READER,
)
from app.services.image_resolver import (
    extract_product_image_candidates,
    is_safe_url_host_async,
    is_valid_product_image_url,
)

from app.scraper.progress import report as _report  # noqa: E402
from app.scraper.browser_identity import CHROME_TARGET, CHROME_PREV_TARGET, CHROME_WIN_UA, CHROME_MAC_UA, EDGE_WIN_UA


def _response_text(resp) -> str:
    """The response body as text, decoded robustly (BOM, header, <meta charset>, UTF-8, legacy CJK/Latin encodings); falls back to the client's own `.text`."""
    content = getattr(resp, "content", None)
    if isinstance(content, (bytes, bytearray)):
        try:
            from app.antigravity_port.charset_normalizer import CharsetNormalizer
            domain_url = str(getattr(resp, "url", "") or "")
            return CharsetNormalizer.decode_response(bytes(content), getattr(resp, "headers", None) or {}, domain_url)
        except Exception:
            pass
        try:
            from app.scraper.html_decoding import decode_html
            return decode_html(bytes(content), (getattr(resp, "headers", None) or {}).get("content-type"))
        except Exception:
            logger.debug("cascade._response_text: ignored error", exc_info=True)
    return resp.text


logger = logging.getLogger("pricehound.cascade")

# True while a read must use the plain URL engine only (HTTP layers and the store's own APIs): no browser, no third-party reader. Set by `scrape_url_only`.
URL_ONLY: contextvars.ContextVar = contextvars.ContextVar("ph_url_only", default=False)


_LAYER_ERRORS_SEEN: set = set()


def _log_layer_error(layer: str, where: str, exc: BaseException) -> None:
    """First occurrence of each (layer, exception type) is a WARNING so a broken layer is visible; repeats stay at DEBUG to keep logs quiet."""
    key = (layer, type(exc).__name__)
    if key in _LAYER_ERRORS_SEEN:
        logger.debug("[%s] %s: %s", layer, where, exc)
    else:
        _LAYER_ERRORS_SEEN.add(key)
        logger.warning("[%s] %s failed (%s: %s). Further identical errors are logged at DEBUG.", layer, where, type(exc).__name__, exc)


async def _block_unsafe_request(request: httpx.Request) -> None:
    """
    httpx request hook: refuses any request (including every redirect hop) whose host is not a
    public address, so a user-supplied product URL cannot be used to reach internal services.
    """
    if not await is_safe_url_host_async(str(request.url)):
        raise httpx.RequestError(f"Blocked request to non-public host '{request.url.host}'", request=request)


_SSRF_GUARD_HOOKS = {"request": [_block_unsafe_request]}

# Raw HTML of the latest successful L1/L2 fetch. Task-local on purpose: the scheduler shares one cascade
# instance across concurrent scrapes, and an instance attribute would leak one product's page into another's.
_LAST_HTML: contextvars.ContextVar = contextvars.ContextVar("pricehound_last_html", default="")
# The selector that read this listing's price last time (StoreProduct.winning_selector); set by the scheduler per task.
SELECTOR_HINT: contextvars.ContextVar = contextvars.ContextVar("pricehound_selector_hint", default=None)
# Set by callers that need a LIVE page (scheduler, rescrape button): bypasses the short-lived scrape cache.
FORCE_FRESH: contextvars.ContextVar = contextvars.ContextVar("pricehound_force_fresh", default=False)
LAST_FAILURE_REASON: contextvars.ContextVar = contextvars.ContextVar("pricehound_last_failure", default="")   # why the last scrape() in this task returned nothing (FailureReason value)
LAST_SEEN_PAGE: contextvars.ContextVar = contextvars.ContextVar("pricehound_last_seen_page", default="")   # best page ANY layer fetched for this scrape (browser-rendered preferred); read by the coverage harness


def note_seen_page(html: str, rendered: bool = False) -> None:
    """Remember the page a layer saw, for diagnosing a failed scrape: a rendered non-challenge page beats anything earlier, a real page beats a challenge page."""
    if not html:
        return
    current = LAST_SEEN_PAGE.get()
    if not current or (rendered and not is_challenge_page(html)) or (is_challenge_page(current) and not is_challenge_page(html)):
        LAST_SEEN_PAGE.set(html)
_PROXY_USED: contextvars.ContextVar = contextvars.ContextVar("pricehound_proxy_used", default=None)
# Failure reasons that mean "the site is blocking / failing us" (they feed the circuit breaker). A page that simply is not a product
# (gate rejection, no price selector) must not trip the breaker for the whole domain.
BLOCKING_FAILURES = frozenset({"CAPTCHA_TRIGGERED", "WAF_CHALLENGE_BLOCKED", "HTTP_NON_200", "DNS_OR_NETWORK_ERROR", "TIMEOUT", "EMPTY_RESPONSE_BODY"})


# Global process semaphore for headless browser automation (allows controlled concurrency on Windows)
_BROWSER_PROCESS_LOCK = asyncio.Semaphore(3)


# Realistic desktop User-Agents for rotation
DESKTOP_USER_AGENTS = [
    CHROME_WIN_UA,
    CHROME_MAC_UA,
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:128.0) Gecko/20100101 Firefox/128.0",
    EDGE_WIN_UA,
]

# TLS impersonation profile rotation pool for curl_cffi
TLS_IMPERSONATE_PROFILES = [
    CHROME_TARGET,
    CHROME_PREV_TARGET,
    "safari17_0",
    "edge101",
]


# Adaptive Fast-Path Layer Cache: remembers the winning layer per domain across requests
_DOMAIN_FAST_PATH_LAYER: Dict[str, str] = {}
_WALL_COOLDOWN: Dict[str, float] = {}   # domain -> monotonic time before which the browser tier is not tried again (every participant just got a challenge page)
from app.scraper import memory_guard  # noqa: E402


def _browser_tier_usable() -> bool:
    """True when at least one browser participant can run here (without one, skipping the plain HTTP tiers would leave the store unread)."""
    if browser_setup.camoufox_ready() or browser_setup.playwright_ready() or browser_setup.zendriver_ready():
        return True
    return any(n not in browser_tools.BUILTIN for n in browser_tools.ordered("", None, None))


_BROWSER_SLOTS: Dict[int, asyncio.Semaphore] = {}   # event loop id -> the semaphore that caps live browsers (a semaphore belongs to one loop)


async def _slot(runner):
    """Run one browser participant once a slot is free: at most settings.BROWSER_MAX_CONCURRENT browsers are alive across every concurrent scrape."""
    if memory_guard.low_memory():
        return None        # not enough free memory for another browser: skip this participant
    sem = _BROWSER_SLOTS.setdefault(id(asyncio.get_running_loop()), asyncio.Semaphore(max(1, settings.BROWSER_MAX_CONCURRENT)))
    async with sem:
        return await asyncio.wait_for(runner(), settings.BROWSER_TOOL_TIMEOUT + 30)


_NO_SHOPIFY_FEED: Dict[str, float] = {}   # domain -> monotonic time its /products/<handle>.js feed last answered nothing


class _SkipLayer(Exception):
    """Control flow: a layer that has nothing to add for this URL."""


class ScraperCascade:
    """
    Enterprise 8-Layer Anti-Bot Scraper Cascade:
    - Layer 1: Async httpx (HTTP/2 Fast Path)
    - Layer 2: curl_cffi TLS Fingerprint & JA3 Impersonation
    - Layer 3: Amazon Live Search Card Resolver (Bypasses PDP Captchas)
    - Layer 3B: Universal Store Search Resolver (For non-Amazon enterprise stores)
    - Layer 3C: Google Web Cache Fallback (Free cached HTML without WAF)
    - Layer 3D: DuckDuckGo Meta-Search Price Extractor (Universal fallback)
    - Layer 4: Playwright Stealth Chromium
    - Layer 5: Honest Failure Gap (Zero-Fabrication Guarantee)
    """

    def __init__(self, parser: Optional[BaseStoreParser] = None):
        self.parser = parser

    @property
    def _last_html(self) -> str:
        """Raw HTML of the most recent successful L1/L2 page fetch in the current task (gateway / custom rules)."""
        return _LAST_HTML.get()

    @_last_html.setter
    def _last_html(self, value: str) -> None:
        _LAST_HTML.set(value or "")
        note_seen_page(value or "")

    def extract_from_rendered_html(self, html: str, url: str, other_offers: Optional[list] = None) -> Tuple[Optional[ScrapedData], str]:
        """
        Extraction for a page the USER'S OWN browser already rendered (the extension): the same pipeline and trust gate as a server scrape, no network.
        A store that blocks our server is reachable this way because the user's browser has already passed whatever the store asks of a human.
        """
        parsed = urlparse(url or "")
        domain = (parsed.netloc or "").lower().removeprefix("www.").strip()
        if not html or not domain or ASSET_EXT_RE.search(parsed.path or ""):
            return None, "FAILED"
        self._last_html = html
        if canonical_points_elsewhere(html, url):
            # The store sent this address to another site's page, or to a campaign landing page, whose price is not this product's (barkbox.com -> bark.co "join-superchewer",
            # vitaminshoppe.com -> a brand's own store): it is not read as the requested product.
            return None, "REDIRECTED_AWAY"
        data, tag = self._extract_product_from_html(html, url, domain, get_parser_for_url(url), "BROWSER_EXTENSION")
        if other_offers and (data is None or not data.price):
            # "See All Buying Options": the pipeline drops a priceless page, so the store parser's own title/stock record is taken and given the cheapest NEW offer of the panel
            # the extension opened (that panel is part of the page), before the trust gate.
            from app.scraper.buying_options import apply_offer_price
            if data is None:
                try:
                    data = get_parser_for_url(url).parse(html, url)
                except Exception:
                    logger.debug("cascade.extract_from_rendered_html: store parser failed for the offers read", exc_info=True)
                    data = None
            if apply_offer_price(data, other_offers) and not getattr(data, "price_source", None):
                data.price_source = PAGE_DOM
        data = self._gate(data, url, domain)
        if data is not None:
            self._finalize_images_locally(data, html, url)
        return data, tag

    @staticmethod
    def _finalize_images_locally(data: ScrapedData, html: str, url: str) -> None:
        """Image hygiene without any network call (the extension already holds the rendered page): drop placeholders/chrome, fill a missing image from the page, rank by the product's own id."""
        from app.services.image_resolver import (
            extract_amazon_gallery, is_amazon_host, is_valid_product_image_url, merge_gallery, rank_image_candidates, upgrade_cdn_image_url, coherent_gallery,
        )
        if data.image_url and not is_valid_product_image_url(data.image_url):
            data.image_url = None
        data.image_candidates = [c for c in (data.image_candidates or []) if is_valid_product_image_url(c)]
        if is_amazon_host(url):
            data.image_candidates = merge_gallery(data.image_url, data.image_candidates, extract_amazon_gallery(html))
        if not data.image_url or not data.image_candidates:
            try:
                for candidate in extract_product_image_candidates(BeautifulSoup(html, "lxml"), url):
                    if candidate not in data.image_candidates:
                        data.image_candidates.append(candidate)
            except Exception:
                logger.debug("cascade._finalize_images_locally: ignored error", exc_info=True)
        if is_amazon_host(url) and data.image_candidates and extract_amazon_gallery(html):
            data.image_url = data.image_candidates[0]      # Amazon: the store's own first picture, never re-ranked
        else:
            data.image_candidates = coherent_gallery(rank_image_candidates(data.image_candidates, url))
        if data.image_candidates and data.image_url not in data.image_candidates:
            data.image_url = data.image_candidates[0]   # the page's first picture was a banner, an ad or another item
        if not data.image_url and data.image_candidates:
            data.image_url = data.image_candidates[0]
        if data.image_url:
            data.image_url = upgrade_cdn_image_url(data.image_url)

    async def fetch_html(self, url: str) -> Tuple[Optional[str], str]:
        """
        Fetches the raw page HTML (L1 httpx, then L2 TLS-impersonation) without product parsing.
        Returns (html, layer_name) or (None, "FAILED"). Non-public hosts are refused.
        """
        if not url or not await is_safe_url_host_async(url):
            return None, "FAILED"
        if not await self._robots_ok(url):
            return None, "FAILED"
        for layer_name, fetcher in (("L1_HTTPX", self._layer_1_httpx), ("L2_CURL_CFFI", self._layer_2_curl_cffi)):
            try:
                html, status = await fetcher(url, None)
            except Exception as exc:
                logger.debug(f"[fetch_html {layer_name}] {url}: {exc}")
                continue
            if html and status < 400 and not looks_like_undecoded_body(html) and not is_challenge_page(html, status):
                return html, layer_name
        return None, "FAILED"

    async def _robots_ok(self, url: str) -> bool:
        """robots.txt policy (ENFORCE_ROBOTS_TXT): refuse disallowed paths and apply Crawl-delay as the domain's pacing floor."""
        if not settings.ENFORCE_ROBOTS_TXT:
            return True
        try:
            if not await robots_policy.is_allowed(url):
                logger.info(f"[Cascade Robots] {url[:150]} is disallowed by robots.txt; not scraping.")
                return False
            delay = robots_policy.crawl_delay_for(url)
            if delay:
                rate_limiter.set_min_delay(urlparse(url).netloc, delay)
        except Exception as exc:  # a robots.txt fetch problem must not block scraping
            logger.debug(f"[Cascade Robots] check failed open for {url[:120]}: {exc}")
        return True

    async def scrape(self, url: str) -> Tuple[Optional[ScrapedData], str]:
        """
        Executes the 8-layer cascade against the target URL.
        Guarded by concurrency lock and domain circuit breaker.
        Returns (ScrapedData, layer_name_used).
        If scrape fails or is blocked, returns (None, 'FAILED').
        """
        if not url:
            return None, "FAILED"


        from app.services.store_registry import unwrap_tracking_url
        url = unwrap_tracking_url(url)
        from app.services import store_ban
        if store_ban.is_banned(url):
            logger.info("[Cascade] %s banned this address: not contacted", url[:100])
            return None, "BANNED"

        # SSRF guard: only public http(s) hosts may be scraped (blocks localhost, RFC1918, cloud metadata, ...).
        if not await is_safe_url_host_async(url):
            logger.warning(f"[Cascade SSRF Guard] Refusing to scrape non-public or invalid URL: {url[:200]}")
            return None, "FAILED"

        parsed_url = urlparse(url)
        domain = (parsed_url.netloc or "").lower().removeprefix("www.").strip()
        self._last_html = ""  # never let a previous scrape's page leak into this one
        LAST_SEEN_PAGE.set("")
        if ASSET_EXT_RE.search(parsed_url.path or ""):
            logger.info(f"[Cascade] {url[:150]} is a static asset (font/image/script/feed), not a product page.")
            return None, "FAILED"


        if not await self._robots_ok(url):
            return None, "FAILED:ROBOTS_DISALLOWED"

        # 1. Concurrency Scrape Lock per URL
        lock = await scrape_lock_manager.get_lock(url)

        async with lock:
            # Short-lived dedupe: a second caller that waited on the lock (or arrives within CACHE_TTL_SECONDS) reuses the result.
            if settings.CACHE_TTL_SECONDS > 0 and not FORCE_FRESH.get():
                cached = await scrape_cache.get(url)
                if cached is not None:
                    self._last_html = ""
                    return cached, (cached.resolution_layer or "CACHE")

            # 2. Check Circuit Breaker State
            if not circuit_breaker.can_request(domain):
                logger.info(f"[Cascade CircuitBreaker] Domain '{domain}' is OPEN (cooling down from repeated anti-bot blocks). Skipping scrape.")
                return None, "CIRCUIT_BREAKER_OPEN"

            wait_left = retry_after_registry.remaining(domain)
            if wait_left > 0:
                logger.info(f"[Cascade RetryAfter] {domain} asked us to wait {wait_left:.0f}s more; skipping.")
                return None, "FAILED:HTTP_NON_200:429:RETRY_AFTER"

            # 3. Execute Multi-Layer Cascade
            start_t = time.time()
            data, layer = await self._execute_cascade(url, domain)
            duration_ms = (time.time() - start_t) * 1000.0

            if data:
                data = await self._maybe_llm_verify(data)
            if data:
                data = await self._finalize_scraped_data(data, url, domain)
            if data and data.price and data.price_witness is None:
                data.price_witness = build_price_witness(self._last_html, data.price, data.currency)
            if data and data.price and not data.variants_json and self._last_html:
                from app.services.variants_store import snapshot_from_html
                data.variants_json = snapshot_from_html(self._last_html, url)

            if data and data.title and len(data.title) >= 3 and ((data.price and data.price > 0) or data.is_member_only or not data.in_stock):
                circuit_breaker.record_success(domain)
                if settings.CACHE_TTL_SECONDS > 0:
                    try:
                        await scrape_cache.set(url, data, settings.CACHE_TTL_SECONDS)
                    except Exception as exc:
                        logger.debug(f"[Cascade] cache store skipped: {exc}")
                try:
                    session_manager.record_strategy_success(domain, layer, int(duration_ms))
                except Exception as exc:
                    logger.debug(f"[Cascade] Could not persist winning strategy for {domain}: {exc}")
                diagnostic_collector.record(ScrapeDiagnostic(
                    url=url,
                    domain=domain,
                    success=True,
                    price_extracted=data.price,
                    currency_extracted=data.currency,
                    title_extracted=data.title[:60] if data.title else None,
                    winning_layer=layer,
                    duration_ms=duration_ms,
                    failure_reason=FailureReason.NONE
                ))
                emit_scrape_event(domain=domain, url=url, success=True, layer=layer, latency_ms=duration_ms)
                return data, layer
            else:
                failure_reason = FailureReason.MISSING_DOM_SELECTOR
                failure_status = None
                waf_detected = None
                if layer.startswith("FAILED:"):
                    _, reason_value, status_value, waf_value = (layer.split(":", 3) + [""] * 4)[:4]
                    try:
                        failure_reason = FailureReason(reason_value)
                    except ValueError:
                        pass
                    try:
                        failure_status = int(status_value) if status_value else None
                    except ValueError:
                        pass
                    waf_detected = waf_value or None

                if failure_reason.value in BLOCKING_FAILURES:
                    circuit_breaker.record_failure(domain, reason=f"all cascade layers exhausted ({failure_reason.value})")
                else:
                    # not a block: the page was reachable but is not a (priced) product. Release a half-open probe without penalising the domain.
                    circuit_breaker._probe_started.pop(domain, None)
                diagnostic_collector.record(ScrapeDiagnostic(
                    url=url,
                    domain=domain,
                    success=False,
                    winning_layer="FAILED",
                    duration_ms=duration_ms,
                    failure_reason=failure_reason,
                    failure_stage="CASCADE_EXHAUSTED",
                    status_code=failure_status,
                    waf_detected=waf_detected,
                    suggested_action=(
                        "Retry later or use a retailer-supported data source"
                        if failure_reason in (FailureReason.CAPTCHA_TRIGGERED, FailureReason.WAF_CHALLENGE_BLOCKED)
                        else "Verify live store URL structure or inspect JSON-LD blocks"
                    )
                ))
                LAST_FAILURE_REASON.set(failure_reason.value)
                emit_scrape_event(
                    domain=domain, url=url, success=False, layer=layer, latency_ms=duration_ms,
                    status_code=failure_status, blocked=failure_reason.value in BLOCKING_FAILURES,
                    reason=failure_reason.value, waf=waf_detected,
                )
                return None, "FAILED"

    async def _maybe_llm_verify(self, data: ScrapedData) -> Optional[ScrapedData]:
        """
        Optional verify-only check (scraper/price_verifier.py): only for readings the cheaper checks doubt. `confirmed` upgrades
        the corroboration to "agree"; `rejected` drops the reading (an honest gap, never a replacement price); `unsure` changes nothing.
        """
        if not settings.ENABLE_LLM_PRICE_VERIFY or not data.price:
            return data
        if data.price_corroboration != CORROBORATION_CONFLICT and data.price_source != THIRD_PARTY_READER:
            return data
        html = self._last_html
        if not html:
            return data
        from app.scraper import price_verifier
        verdict = await price_verifier.verify_price(data.title or "", data.price, data.currency, html, price_verifier.gemini_generate)
        logger.info(f"[Cascade LLMVerify] {data.title[:40] if data.title else ''}: {verdict.status} ({verdict.reason})")
        if verdict.status == price_verifier.CONFIRMED:
            data.price_corroboration = "agree"
        elif verdict.status == price_verifier.REJECTED:
            return None
        return data

    async def _enrich_image_if_missing(self, data: ScrapedData, url: str):
        """Ensures authentic product imagery is attached even if an earlier layer (e.g. meta search) lacked images."""
        if not data:
            return
        if data.image_url and data.image_candidates and len(data.image_candidates) > 0:
            return

        from app.services.image_resolver import upgrade_cdn_image_url

        def _adopt(candidates: List[str]) -> None:
            for candidate in candidates:
                if candidate not in data.image_candidates:
                    data.image_candidates.append(candidate)
            if not data.image_url and data.image_candidates:
                data.image_url = data.image_candidates[0]

        try:
            # 0. Reuse the page already fetched by L1/L2 (no extra request, no extra anti-bot exposure)
            if self._last_html:
                _adopt(extract_product_image_candidates(BeautifulSoup(self._last_html, "lxml"), url))
                if data.image_url:
                    return

            # 1. Shopify fast-path: /products/{handle}.json for authentic multi-image extraction
            if "/products/" in url:
                try:
                    parsed_u = urllib.parse.urlparse(url)
                    m_handle = re.search(r"/products/([a-zA-Z0-9_-]+)", parsed_u.path)
                    if m_handle:
                        json_endpoint = f"{parsed_u.scheme}://{parsed_u.netloc}/products/{m_handle.group(1)}.json"
                        async with httpx.AsyncClient(timeout=4.0, follow_redirects=True, event_hooks=_SSRF_GUARD_HOOKS) as client:
                            resp = await client.get(json_endpoint, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
                            if resp.status_code == 200:
                                p_data = resp.json().get("product", {})
                                shopify_images = []
                                for im in p_data.get("images", []):
                                    src = im.get("src") if isinstance(im, dict) else (str(im) if isinstance(im, str) else None)
                                    if src and is_valid_product_image_url(src):
                                        shopify_images.append(upgrade_cdn_image_url(src))
                                _adopt(shopify_images)
                                if data.image_url:
                                    return
                except Exception:
                    logger.debug("cascade._enrich_image_if_missing: ignored error", exc_info=True)

            # 2. Fast DOM / gallery / OpenGraph GET (relative, lazy-loaded and srcset images are resolved)
            try:
                async with httpx.AsyncClient(timeout=5.0, follow_redirects=True, event_hooks=_SSRF_GUARD_HOOKS) as client:
                    resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
                    if resp.status_code == 200 and resp.text:
                        _adopt(extract_product_image_candidates(BeautifulSoup(resp.text, "lxml"), str(resp.url)))
                        if data.image_url:
                            return
            except Exception:
                logger.debug("cascade._enrich_image_if_missing: ignored error", exc_info=True)   # plain httpx is often refused by stores that expect a browser-like TLS fingerprint: fall through to the impersonating fetch
            # 2B. The same page through the TLS-impersonating layer (what L2 uses), when the plain fetch failed or showed no product image
            html_b, status_b = await self._layer_2_curl_cffi(url, None)
            if html_b and status_b < 400:
                _adopt(extract_product_image_candidates(BeautifulSoup(html_b, "lxml"), url))
                if data.image_url:
                    return
        except Exception:
            logger.debug("cascade._enrich_image_if_missing: ignored error", exc_info=True)
        # 3. Third-party edge reader fallback for authentic product imagery (privacy: opt-out via settings)
        if not data.image_url and settings.ALLOW_THIRD_PARTY_READERS:
            try:
                jina_url = f"https://r.jina.ai/{url}"
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(jina_url, headers={"Accept": "text/html,application/xhtml+xml,text/plain"})
                    if resp.status_code == 200 and resp.text:
                        img_tuples = re.findall(r'!\[(.*?)\]\((https?://[^\s)]+\.(?:jpg|png|webp|jpeg|svg)[^\s)]*)\)', resp.text, re.IGNORECASE)
                        title_lower = (data.title or "").lower()

                        conflicting_hardware_terms = []
                        if any(k in title_lower for k in ["memory", "ram", "ddr4", "ddr5"]):
                            conflicting_hardware_terms = ["graphics card", "radeon", "geforce", "rtx", "rx 90", "rx 70", "power supply", "psu", "motherboard", "case"]
                        elif any(k in title_lower for k in ["ssd", "nvme", "m.2", "hard drive", "storage"]):
                            conflicting_hardware_terms = ["graphics card", "geforce", "radeon", "motherboard", "power supply"]

                        from rapidfuzz import fuzz
                        ranked_images = []
                        for alt, img_url in img_tuples:
                            img_lower = img_url.lower()
                            alt_lower = alt.lower()
                            if any(k in img_lower for k in ["logo", "icon", "banner", "spark", "promotions", "badge", "btn", "qr", "app", "anniversary", "autor", "d2c"]):
                                continue
                            if any(k in alt_lower for k in ["newegg", "logo", "icon", "banner", "subscribe", "app", "anniversary", "chest", "avatar", "empty"]):
                                continue
                            score = 0
                            if alt:
                                score += fuzz.token_set_ratio(alt_lower, title_lower)
                                if "main image" in alt_lower or "primary" in alt_lower:
                                    score += 50
                            if any(t in alt_lower for t in conflicting_hardware_terms):
                                score -= 200
                            if "productimage" in img_lower or "product" in img_lower:
                                score += 20
                            if "nb640" in img_lower or "nb1280" in img_lower:
                                score += 20
                            upgraded = upgrade_cdn_image_url(img_url)
                            if is_valid_product_image_url(upgraded):
                                ranked_images.append((score, upgraded))

                        ranked_images.sort(key=lambda x: x[0], reverse=True)
                        for _, upgraded in ranked_images[:5]:
                            if not data.image_url:
                                data.image_url = upgraded
                            if upgraded not in data.image_candidates:
                                data.image_candidates.append(upgraded)
            except Exception:
                logger.debug("cascade._enrich_image_if_missing: ignored error", exc_info=True)


    async def _finalize_scraped_data(self, data: Optional[ScrapedData], url: str, domain: str) -> Optional[ScrapedData]:
        if not data:
            return None
        from app.services.image_resolver import (
            extract_amazon_gallery, is_amazon_host, is_valid_product_image_url, merge_gallery, upgrade_cdn_image_url,
        )

        # Discard invalid / logo image URLs extracted by preliminary parsers
        if data.image_url and not is_valid_product_image_url(data.image_url):
            data.image_url = None
        if data.image_candidates:
            data.image_candidates = [c for c in data.image_candidates if is_valid_product_image_url(c)]
            if not data.image_url and data.image_candidates:
                data.image_url = data.image_candidates[0]

        # Amazon: the page's own gallery (selected variant) replaces the single landing image
        if is_amazon_host(url):
            page_html = self._last_html
            if not page_html and len(data.image_candidates or []) < 2:   # answered by a search-card resolver: no product page was read, fetch it once for the gallery
                try:
                    from curl_cffi.requests import AsyncSession
                    async with AsyncSession(impersonate=CHROME_TARGET) as session:
                        resp = await session.get(url, timeout=15, allow_redirects=False, headers={"Accept-Language": "en"})
                    page_html = resp.text if resp.status_code == 200 else None
                except Exception:
                    page_html = None
            data.image_candidates = merge_gallery(data.image_url, data.image_candidates or [], extract_amazon_gallery(page_html or ""))
            if not data.image_url and data.image_candidates:
                data.image_url = data.image_candidates[0]

        # Enrich image if missing or discarded
        if not data.image_url or not data.image_candidates:
            await self._enrich_image_if_missing(data, url)

        # Ensure upgraded studio CDN image
        if data.image_url:
            data.image_url = upgrade_cdn_image_url(data.image_url)


        return data

    @staticmethod
    def _rate_limited_result(domain: str, observed_failure: tuple) -> Tuple[None, str]:
        """A genuine HTTP 429 means the IP is being throttled: stop escalating so we do not make it worse."""
        reason, status, detector = observed_failure
        logger.warning(f"[Cascade RATE LIMITED] {domain} returned {status}; backing off instead of escalating layers.")
        return None, f"FAILED:{reason.value}:{status or ''}:{detector or ''}"

    @staticmethod
    def _gate(data: Optional[ScrapedData], url: str, domain: str, source: Optional[str] = None) -> Optional[ScrapedData]:
        """
        Trust gate (scraper/trust.py): every layer's result passes through here before it is accepted.
        A rejected result is dropped so the cascade keeps looking or reports an honest gap — it is never stored.
        """
        if data is None:
            return None
        if source and not data.price_source:
            data.price_source = source
        clean, verdict = validate_scraped(data, url, domain)
        if clean is None:
            logger.info(f"[Cascade TrustGate REJECT] {domain} ({data.resolution_layer or source}): {verdict.reason}")
            return None
        from app.services.stock_inference import assume_in_stock
        assume_in_stock(clean, domain)      # one shared place for every layer: a clean store-page price with no unavailability signal is a purchasable item
        return clean

    @staticmethod
    def _mine_price_call(html: str, url: str, data: Optional[ScrapedData]) -> None:
        """After a browser tier read the page: if one of the page's own JSON calls states exactly this price, remember it (scraper/api_miner.py) so the next read is plain HTTP."""
        try:
            if data and data.price and api_miner.NETWORK_TAG in html and getattr(data, "price_corroboration", None) != "conflict":
                recipe = api_miner.mine(html, url, data)
                if recipe:
                    api_miner.remember(url, recipe)
        except Exception as exc:
            logger.debug(f"[Cascade] price-call mining skipped: {exc}")

    @staticmethod
    def _usable_product(data: Optional[ScrapedData]) -> bool:
        if not data or not data.title or len(data.title) < 3:
            return False
        return bool((data.price and data.price > 0) or data.is_member_only or not data.in_stock or data.ships_to_location is False)

    def _extract_from_html(
        self,
        html: str,
        url: str,
        domain: str,
        parser: Optional[BaseStoreParser],
    ) -> Optional[ScrapedData]:
        """Consensus extraction: runs every independent extractor and merges the best-scored candidate."""
        return extract_from_html(html, url, domain, parser)

    def _extract_product_from_html(
        self,
        html: str,
        url: str,
        domain: str,
        parser: BaseStoreParser,
        layer_label: str,
    ) -> Tuple[Optional[ScrapedData], str]:
        """The extraction below, plus stock read from what the page shows when the markup stated none (a priced page with a working add-to-cart control is in stock; the
        shop's own out-of-stock wording with no such control is out of stock), in the shop's own language."""
        if domain == "ikea.com":
            from app.services.store_registry import ikea_reshop_offer_fragment
            if ikea_reshop_offer_fragment(urlparse(url)):
                from app.scraper.ikea_reshop import read_offer
                offer = read_offer(html, url, layer_label)
                return self._gate(offer, url, domain, PAGE_DOM), layer_label
        data, tag = self._extract_product_from_html_priced(html, url, domain, parser, layer_label)
        try:
            if data is not None and not data.in_stock_known and data.price:
                seen = infer_stock_from_page(html)
                if seen is not None:
                    data.in_stock = seen
        except Exception:
            logger.debug("[Cascade] stock inference skipped", exc_info=True)
        try:
            # stale structured data: schema says OutOfStock, the visible page has a working buy button and says "in stock" (strict rule, measured: stock_signals)
            if (data is not None and data.price and data.in_stock_known and data.in_stock is False and getattr(data, "availability_detail", None) in (None, "", "out_of_stock")
                    and re.search(r'"availability"\s*:\s*"?(?:https?:)?(?://schema.org/)?(?:OutOfStock|SoldOut)', html[:2_000_000], re.I)
                    and visible_evidence_overrides_schema_out_of_stock(html)):
                data.in_stock = True
                data.availability_detail = None
                logger.info("[Cascade] %s: schema.org says out of stock but the page shows a buy button and 'in stock'; read as in stock", url[:100])
            elif (data is not None and data.price and data.in_stock_known and data.in_stock is False and getattr(data, "availability_detail", None) in (None, "", "out_of_stock")
                    and re.search(r'"availability"\s*:\s*"?(?:https?:)?(?://schema.org/)?(?:OutOfStock|SoldOut)', html[:2_000_000], re.I)
                    and has_active_purchase_control(self._without_related_blocks(html))):
                # The store's data and its visible page disagree (schema.org: OutOfStock on every offer, yet an enabled add-to-cart control): neither is stated as fact.
                data.in_stock = True
                object.__setattr__(data, "in_stock_known", False)
                data.availability_detail = "stock_conflict"
                logger.info("[Cascade] %s: schema.org says out of stock but the page has a working buy button; stock left unknown", url[:100])
        except Exception:
            logger.debug("[Cascade] stock override skipped", exc_info=True)
        pending = pending_stock_detail(html) if data is not None else None
        if data is not None and domain == "ouraring.com":
            from app.scraper.stock_signals import oura_retail_partner_market
            market = oura_retail_partner_market(html)
            if market:
                pending = "retail_partners_only"
                data.location_used = market
        if pending:
            data.in_stock = True
            data.in_stock_known = False
            data.availability_detail = pending
        try:
            if data is not None and data.price:
                from app.services.size_prices import read_size_prices
                sizes = read_size_prices(html)
                if sizes:
                    object.__setattr__(data, "size_prices", sizes)      # persist_scraped picks the tracked size's price from it
        except Exception:
            logger.debug("[Cascade] size prices skipped", exc_info=True)
        return data, tag

    @staticmethod
    def _without_related_blocks(html: str):
        """The page as a soup with its recommendation / carousel / financing blocks removed: their "Add to cart" buttons belong to OTHER products."""
        soup = BeautifulSoup(html, "html.parser")
        try:
            from app.scraper.price_sanitizer import strip_related_containers
            return strip_related_containers(soup)
        except Exception:
            logger.debug("related blocks not stripped", exc_info=True)
            return soup

    def _extract_product_from_html_priced(
        self,
        html: str,
        url: str,
        domain: str,
        parser: BaseStoreParser,
        layer_label: str,
    ) -> Tuple[Optional[ScrapedData], str]:
        """Extraction pipeline + selector memory + offer details (shipping, seller, condition, coupons) stated on the page."""
        if page_type.served_landing_page_for_product_url(html, url):
            # The store answered a product URL with its own home / section page (a discontinued product): its tiles' prices are not this product's.
            logger.info(f"[Cascade PageType] {domain}: canonical is a parent landing page, not the requested product ({url[:120]})")
            return None, layer_label
        _report("reading", "Reading the price and title from the page")
        from app.scraper.inactive_buybox import inactive_buybox
        handled, status = inactive_buybox(html, domain)
        if handled:
            if status is not None:
                status.resolution_layer = layer_label
                status = self._gate(status, url, domain, PAGE_DOM)
            return status, layer_label
        data, tag = self._extract_with_selector_memory(html, url, domain, parser, layer_label)
        if (data is None or not data.price) and html and not page_type.declares_non_product_page(html, url) and not page_type.looks_like_listing(html, url):
            # JavaScript storefronts: the product's own record in the page's embedded state / its own API responses, tied by the URL's id
            hit = embedded_by_id.product_by_url_id(html, url)
            if hit:
                name, price, currency = hit
                embedded = ScrapedData(
                    title=name, price=price, currency=currency or infer_currency_from_domain_or_text(domain, html[:200_000]),
                    resolution_layer=f"{layer_label}_EMBEDDED_ID", winning_selector="embedded:url-id", price_source=PAGE_STRUCTURED,
                    identity_verified=True,
                )
                embedded = self._gate(embedded, url, domain, PAGE_STRUCTURED)
                if embedded:
                    logger.info(f"[Cascade EmbeddedId] {domain}: {name[:40]} {embedded.currency} {price} from the page's own data for this id")
                    data, tag = embedded, f"{layer_label}_EMBEDDED_ID"
        if data is not None and (data.price or not data.is_member_only) and page_type.declares_non_product_page(html, url):
            # also for a price-less "out of stock" record: an article that happens to say "sold out" (AbeBooks: "limited editions that sold out on release")
            # is not an unavailable product
            logger.info(f"[Cascade PageType] {domain}: the page's own markup declares a collection/listing/article, not a product ({url[:120]})")
            return None, tag
        if data is not None and data.price and data.price_source == PAGE_DOM and not page_type.has_product_evidence(html) and not page_type.url_declares_product(url):
            # A price read from visible markup is only believable on a product page: terms pages, articles and promo landing pages have prices too.
            logger.info(f"[Cascade PageType] {domain}: DOM price {data.price} on a page with no product evidence; not a product page ({url[:120]})")
            return None, tag
        if data is not None and data.price and data.price_source == PAGE_DOM:
            # A store parser may know a layout trap its generic readers fall into (Newegg: a sponsored product's price in a band above the title).
            guard = getattr(parser, "dom_price_is_in_product_area", None)
            if guard is not None and not guard(html, data.price):
                logger.info(f"[Cascade ProductArea] {domain}: DOM price {data.price} is not in the product's own area of the page; refused ({url[:120]})")
                return None, tag
        if data is not None and data.price and data.price_source == PAGE_DOM and not (domain.startswith("amazon.") and re.search(r"^/(?:[^/]+/)*(?:dp|gp/product)/[A-Z0-9]{10}(?:[/?]|$)", urlparse(url or "").path)) and page_type.looks_like_listing(html, url):      # an Amazon /dp/<ASIN> address is one product, whatever its carousels' buy buttons look like
            logger.info(f"[Cascade PageType] {domain}: DOM price {data.price} on a page with many buy buttons and no product markup: a listing ({url[:120]})")
            return None, tag
        if data is not None and (data.price or data.is_member_only):
            try:
                platform_cur = platform_currency.platform_currency_for_price(html, data.price)
                if platform_cur and platform_cur != (data.currency or "").upper():
                    logger.info(f"[Cascade Currency] {domain}: markup says {data.currency}, the storefront platform states {platform_cur} for {data.price}")
                    data.currency = platform_cur
                if data.price and (not data.original_price or data.original_price <= data.price):
                    stated = list_price.list_price_from_markup(html, data.price, data.currency or "USD")
                    if stated:
                        data.original_price = stated
                page_details = offer_details.details_from_html(html, data.currency or "USD", domain, data.title)
                offer_details.apply_to_scraped(data, page_details)      # structured data (already on `data`) wins over page text
            except Exception as exc:  # advisory: never lose a price because a promo regex misbehaved
                logger.debug(f"[Cascade] offer details skipped for {domain}: {exc}")
        return data, tag

    def _extract_with_selector_memory(
        self,
        html: str,
        url: str,
        domain: str,
        parser: BaseStoreParser,
        layer_label: str,
    ) -> Tuple[Optional[ScrapedData], str]:
        """Shared extraction pipeline plus selector memory (drift detection and last-known-selector fallback)."""
        data, tag = self._extract_product_from_html_core(html, url, domain, parser, layer_label)
        hint = SELECTOR_HINT.get()
        if not selector_memory.replayable(hint):
            # No replayable selector on record (first scrape, or the price came from structured data): learn one, so the NEXT scrape
            # can detect drift and has a fallback. Only kept if replaying it on this very page reproduces the price.
            if data is not None and data.price and not selector_memory.replayable(data.winning_selector):
                induced = selector_memory.induce_selector(html, data.price, data.currency or "USD", domain)
                if induced:
                    data.winning_selector = induced
            return data, tag
        cur = (data.currency if data else None) or "USD"
        hint_price = selector_memory.replay_price(html, hint, cur, domain)
        if data is not None and data.price:
            data.selector_status = selector_memory.compare(hint_price, data.price)
            if data.selector_status == selector_memory.STABLE:
                data.winning_selector = hint          # keep the proven selector instead of overwriting it with a descriptive tag
            else:
                logger.info(f"[Cascade SelectorMemory] {domain}: remembered selector {hint!r} is {data.selector_status} (page price {data.price}, selector {hint_price})")
                # Healing: the old selector no longer reads this price, so learn the new location now.
                induced = selector_memory.induce_selector(html, data.price, data.currency or "USD", domain)
                if induced:
                    data.winning_selector = induced
            return data, tag
        if hint_price:
            # Generic extraction found nothing, but the selector that worked last time still reads a price: use it, with
            # the title from the parser/OG tags, and let the trust gate and corroboration judge the result.
            title = None
            try:
                title = (parser.parse(html, url) or ScrapedData()).title
            except Exception:
                title = None
            if not title:
                m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
                title = re.sub(r"<[^>]+>|\s+", " ", m.group(1)).strip() if m else None
            if title:
                fb = ScrapedData(title=title, price=hint_price, currency=cur, winning_selector=hint, price_source=PAGE_DOM,
                                 resolution_layer=layer_label, selector_status=selector_memory.STABLE)
                fb.price_corroboration = assess_corroboration(fb.price, html, fb.currency)
                fb = self._gate(fb, url, domain, PAGE_DOM)
                if fb:
                    logger.info(f"[Cascade SelectorMemory] {domain}: generic extraction failed; remembered selector {hint!r} recovered {hint_price}")
                    return fb, f"{layer_label}_SELECTOR_MEMORY"
        return data, tag

    def _extract_product_from_html_core(
        self,
        html: str,
        url: str,
        domain: str,
        parser: BaseStoreParser,
        layer_label: str,
    ) -> Tuple[Optional[ScrapedData], str]:
        """
        Shared extraction pipeline for any layer that yields raw HTML (L1 httpx, L2 curl_cffi, L4 browsers).
        Order: cheap schema.org JSON-LD -> store-specific parser -> embedded JSON / DOM heuristics ->
        multi-extractor consensus. Returns (ScrapedData | None, tag describing the winning path).
        """
        from app.scraper.jsonld_extractor import extract_schema_jsonld

        jsonld_quick = extract_schema_jsonld(html, url)
        if jsonld_quick and jsonld_quick.price and jsonld_quick.price > 0:
            if not jsonld_quick.in_stock_known:
                # Only when the markup states no availability: whole-page text is a weak signal (another variant's swatch, a related
                # product or a footer can say "sold out"), so it must never override an explicit schema.org availability.
                soup_pre = product_stock_soup(html)
                if page_says_unavailable(soup_pre, ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"]):
                    jsonld_quick.in_stock = False
                if stock_badge_says_unavailable(soup_pre):
                    jsonld_quick.in_stock = False
            elif jsonld_quick.in_stock:
                # The markup says InStock, but a visible "Available soon / Notify me" with no add-to-cart means the price is greyed (Lenovo): not purchasable.
                soup_pre = product_stock_soup(html)
                if page_says_not_yet_available(soup_pre):
                    jsonld_quick.in_stock = False
                    # "Email me when it's back in stock" next to a plain "Out of stock" (Currys) is out of stock, not "available soon"
                    if not page_says_unavailable(soup_pre, ["out of stock", "sold out", "currently unavailable"]):
                        jsonld_quick.availability_detail = "coming_soon"
                elif data_says_unavailable(html):
                    jsonld_quick.in_stock = False
            if not jsonld_quick.original_price:
                jsonld_quick.original_price = jsonld_quick.price
            jsonld_quick.resolution_layer = f"{layer_label}_JSONLD"
            jsonld_quick.winning_selector = "jsonld:schema.org/Product"
            jsonld_quick.price_source = jsonld_quick.price_source or PAGE_STRUCTURED
            jsonld_quick.price_corroboration = assess_corroboration(
                jsonld_quick.price, html, jsonld_quick.currency, also_ok=[jsonld_quick.original_price]
            )
            jsonld_quick = self._gate(jsonld_quick, url, domain)
            if jsonld_quick and jsonld_quick.price_corroboration == CORROBORATION_CONFLICT:
                # JSON-LD and the page's other price signals disagree: let the store parser / DOM path read the page too.
                logger.info(f"[Cascade Corroboration] {domain}: JSON-LD price {jsonld_quick.price} conflicts with on-page meta/microdata")
                conflicted_jsonld = jsonld_quick
                jsonld_quick = None
            else:
                conflicted_jsonld = None
            if jsonld_quick:
                return jsonld_quick, f"{layer_label}_JSONLD"
        else:
            conflicted_jsonld = None

        data = parser.parse(html, url)
        tag = layer_label
        if not data or (not data.price and not data.is_member_only and data.in_stock and data.ships_to_location is not False):
            soup = BeautifulSoup(html, "lxml")
            data = (
                self._extract_first_product_json_ld(soup, html, domain)
                or self._extract_next_data_product(html, domain)
                or self._parse_rendered_dom_for_price(soup, domain)
                or self._extract_from_html(html, url, domain, parser)
            )
            if not data or (not data.price and not data.is_member_only):
                try:
                    from app.antigravity_port.opengraph_microdata_extractor import OpenGraphMicrodataExtractor
                    og_data = OpenGraphMicrodataExtractor.extract(html, url, domain)
                    if og_data and ((og_data.price and og_data.price > 0) or og_data.title):
                        data = og_data
                except Exception:
                    pass
            if not data or (not data.price and not data.is_member_only):
                try:
                    from app.antigravity_port.semantic_buybox_engine import SemanticBuyBoxGraphEngine
                    sb_res = SemanticBuyBoxGraphEngine.extract_buybox(html, url, domain)
                    if sb_res and sb_res.price and sb_res.price > 0:
                        data = ScrapedData(
                            title=sb_res.title or "",
                            price=sb_res.price,
                            original_price=sb_res.price,
                            currency=detect_page_currency(html) or "USD",
                            in_stock=True,
                            price_source=PAGE_DOM,
                            resolution_layer=f"{layer_label}_SEMANTIC_BUYBOX",
                        )
                except Exception:
                    pass
            tag = f"{layer_label}_FALLBACK"
        if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and (not data.in_stock or data.ships_to_location is False))):
            if not data.original_price and data.price:
                data.original_price = data.price
            data.resolution_layer = layer_label
            # Prefer the currency the page itself declares over the domain/default guess (labelled .com Indian stores USD).
            page_cur = detect_page_currency(html)
            if page_cur and page_cur != (data.currency or "").upper():
                # Only a DEFAULT guess (nothing or "USD") is replaced by what the page declares. Two real, different currency labels are a conflict: the amount is never converted
                # (a "¥" page would be divided by a yen rate) and the price keeps its own source, so the page-evidence and wrong-price guards still apply to it.
                if (data.currency or "").upper() in ("", "USD") and data.displayed_offer != (data.price, data.currency):
                    data.currency = page_cur
            data = self._gate(data, url, domain, PAGE_DOM)
            if data:
                # Enrich with volume tiers, promotions, and marketplace seller intel
                try:
                    soup_en = soup if 'soup' in locals() else BeautifulSoup(html, "lxml")
                    from app.antigravity_port.volume_tier_pricing import VolumeTierPricingExtractor
                    vol_p = VolumeTierPricingExtractor.extract_profile(soup_en, html)
                    if vol_p and vol_p.tiers:
                        data.volume_pricing = [{"min_quantity": t.min_quantity, "unit_price": t.unit_price} for t in vol_p.tiers]
                except Exception:
                    pass
                try:
                    from app.antigravity_port.promotion_stacking_engine import PromotionStackingEngine
                    promo_p = PromotionStackingEngine.evaluate_promotions(html, data.price or 0.0)
                    if promo_p and promo_p.discounts_applied:
                        data.promotions = promo_p.discounts_applied
                except Exception:
                    pass
                try:
                    soup_en = soup if 'soup' in locals() else BeautifulSoup(html, "lxml")
                    from app.antigravity_port.buybox_marketplace_engine import BuyBoxMarketplaceEngine
                    bb_p = BuyBoxMarketplaceEngine.extract_buybox_report(html, url, data.currency or "USD")
                    if bb_p and bb_p.competing_offers:
                        data.marketplace_offers = [{"seller": o.seller_name, "price": o.price} for o in bb_p.competing_offers]
                except Exception:
                    pass
                data.price_corroboration = assess_corroboration(data.price, html, data.currency, also_ok=[data.original_price], title=data.title or "", url=url)
                if data.price_corroboration == CORROBORATION_CONFLICT and conflicted_jsonld is not None:
                    # Neither reading is confirmed by the page's other signals: keep the structured one but flagged,
                    # so the scheduler holds a changed price until a second reading confirms it.
                    return conflicted_jsonld, f"{layer_label}_JSONLD"
                return data, tag
        if conflicted_jsonld is not None:
            return conflicted_jsonld, f"{layer_label}_JSONLD"
        return None, tag

    async def _execute_cascade(self, url: str, domain: str) -> Tuple[Optional[ScrapedData], str]:
        """Runs the layers, then feeds the outcome back into proxy health and the per-domain preferred-layer memory."""
        fast_path = _DOMAIN_FAST_PATH_LAYER.get(domain) or session_manager.get_preferred_layer(domain)
        token = _PROXY_USED.set(None)
        try:
            data, layer = await self._execute_cascade_inner(url, domain)
        finally:
            proxy = _PROXY_USED.get()
            _PROXY_USED.reset(token)
        try:
            if proxy:
                (proxy_manager.report_success if data else proxy_manager.report_failure)(proxy)
            if fast_path and (not data or layer != fast_path) and not str(layer).startswith("FAILED:ROBOTS"):
                session_manager.record_strategy_failure(domain, fast_path)   # the remembered layer did not win this time
                _DOMAIN_FAST_PATH_LAYER.pop(domain, None) if not data else None
        except Exception as exc:
            logger.debug(f"[Cascade] outcome feedback skipped: {exc}")
        data, layer = await self._cross_check_shopify_feed(data, layer, url, domain)
        if data is None and settings.ENABLE_GEMINI_READER:
            data, layer = await self._gemini_read_fallback(url, domain, layer)
        return data, layer

    async def _gemini_read_fallback(self, url: str, domain: str, layer: str) -> Tuple[Optional[ScrapedData], str]:
        """The page loaded (a real, non-wall, non-listing product page) but nothing extracted a price: let Gemini point at it, and believe it only when the quote
        is verbatim on the page (scraper/gemini_reader.py). The reading is a single DOM reading, so coverage counts it as plausible, never as verified."""
        try:
            html = LAST_SEEN_PAGE.get()
            if (not html or is_challenge_page(html) or not is_genuine_product_pdp_url(url)
                    or page_type.declares_non_product_page(html, url) or page_type.looks_like_listing(html, url)):
                return None, layer
            from app.scraper import gemini_reader, price_verifier
            data = await gemini_reader.read_price(html, url, domain, price_verifier.gemini_generate)
            if data is None:
                return None, layer
            self._last_html = html
            data = self._gate(data, url, domain, PAGE_DOM)
            if data and data.price and data.price > 0:
                logger.info(f"[Cascade L3 Gemini reader] {domain} -> {data.title[:40]} ({data.currency} {data.price})")
                return data, "L3_GEMINI_READER"
        except Exception as exc:
            _log_layer_error("L3G", f"Gemini reader for {domain}", exc)
        return None, layer

    async def _cross_check_shopify_feed(self, data: Optional[ScrapedData], layer: str, url: str, domain: str) -> Tuple[Optional[ScrapedData], str]:
        """
        A price read from the page's visible markup alone (PAGE_DOM, not agreed by structured data) on a Shopify-shaped /products/<handle> URL is checked
        against the store's own product feed, one request. When they disagree by more than 1% the feed wins: the DOM read was a different product on the
        page (a home-page tile, a rewards landing page served for the handle). Stores without a feed cost one request per hour at most.
        """
        try:
            if not data or not data.price or getattr(data, "price_source", None) != PAGE_DOM or getattr(data, "price_corroboration", None) == "agree":
                return data, layer
            if not shopify_handle(url) or time.monotonic() - _NO_SHOPIFY_FEED.get(domain, -1e9) < 3600:
                return data, layer
            feed = self._gate(await PlatformApis.try_resolve(url), url, domain, OFFICIAL_API)
            if not feed or not feed.price:
                _NO_SHOPIFY_FEED[domain] = time.monotonic()
                return data, layer
            if abs(feed.price - data.price) / feed.price > 0.01:
                logger.warning(f"[Cascade feed cross-check] {domain}: page markup said {data.price}, the store's own feed says {feed.price}; using the feed")
                return feed, feed.resolution_layer
        except Exception as exc:
            logger.debug(f"[Cascade] feed cross-check skipped: {exc}")
        return data, layer

    async def _execute_cascade_inner(self, url: str, domain: str) -> Tuple[Optional[ScrapedData], str]:
        # 0. Specialized Store Solver Fast-Paths (Newegg Realtime API Solver)
        if "newegg.com" in domain:
            try:
                newegg_data = self._gate(await newegg_solver.solve_via_realtime_api(url), url, domain, OFFICIAL_API)
                if newegg_data and ((newegg_data.price and newegg_data.price > 0) or not newegg_data.in_stock):
                    _DOMAIN_FAST_PATH_LAYER[domain] = "L1_NEWEGG_SOLVER"
                    logger.info(f"[Cascade NeweggSolver SUCCESS] {domain} -> {newegg_data.title[:40]} (${newegg_data.price})")
                    return newegg_data, "L1_NEWEGG_SOLVER"
            except Exception as e:
                _log_layer_error("NeweggSolver", f"layer for {domain}", e)

        active_parser = self.parser or get_parser_for_url(url)
        proxy = None
        observed_failure = None
        last_wall_vendor = wall_vendor.UNKNOWN
        browser_saw_real_page = False   # a browser tier rendered a page that is not a challenge: whatever the plain HTTP tiers met, the wall did not stop the browser

        def remember_block(html: Optional[str], status: int):
            nonlocal observed_failure, last_wall_vendor
            result = ResponseClassifier.classify(status, html or "", url=url)
            if result.category == ResponseCategory.CAPTCHA_CHALLENGE:
                observed_failure = (FailureReason.CAPTCHA_TRIGGERED, status, result.challenge_type)
            elif result.category == ResponseCategory.SOFT_BLOCK:
                observed_failure = (FailureReason.WAF_CHALLENGE_BLOCKED, status, result.challenge_type or "SOFT_BLOCK")
            elif result.category == ResponseCategory.RATE_LIMITED:
                observed_failure = (FailureReason.HTTP_NON_200, status, "RATE_LIMITED")
            if observed_failure and observed_failure[2] != "RATE_LIMITED":
                session_manager.mark_walled(domain)
            if observed_failure and html:
                vendor = wall_vendor.detect(html)
                if vendor != wall_vendor.UNKNOWN:
                    last_wall_vendor = vendor

        # Only use custom/system proxies if explicitly configured or geo-required
        is_walled = bool(settings.WALL_MEMORY_HOURS and session_manager.recently_walled(domain, settings.WALL_MEMORY_HOURS))
        if (
            proxy_manager.requires_us_proxy(domain)
            or proxy_manager.should_route_through_proxy(domain, is_walled=is_walled)
        ):
            proxy = await proxy_manager.get_working_proxy(for_domain=domain)
            if proxy:
                _PROXY_USED.set(proxy)

                # ── LAYER 0-MOBILE: Enterprise Mobile Microservices (TargetApp/23.4.1 iOS, Walmart Orchestra, Best Buy, Newegg) ──
        try:
            from app.scraper.enterprise_mobile_resolvers import EnterpriseMobileResolvers
            mob_data, mob_layer = await EnterpriseMobileResolvers.try_resolve(url)
            mob_data = self._gate(mob_data, url, domain, OFFICIAL_API)
            if mob_data and ((mob_data.price and mob_data.price > 0) or mob_data.title):
                logger.info(f"[Cascade {mob_layer} SUCCESS] {domain} -> {mob_data.title[:40]} ({mob_data.currency} {mob_data.price})")
                return mob_data, mob_layer
        except Exception as e:
            _log_layer_error("L0_MOBILE", f"layer for {domain}", e)

        # ── LAYER 0A: a store's own product API (Target RedSky, Best Buy priceBlocks): structured, identity-checked, no evasion ──
        try:
            api_data = await OfficialApiResolvers.try_resolve(url)
            api_data = self._gate(api_data, url, domain, OFFICIAL_API)
            if api_data:
                logger.info(f"[Cascade {api_data.resolution_layer} SUCCESS] {domain} -> {api_data.title[:40]} ({api_data.currency} {api_data.price})")
                return api_data, api_data.resolution_layer
        except Exception as e:
            _log_layer_error("L0A", f"layer for {domain}", e)

        # ── LAYER 2F (runs early because it is the cheapest): the price endpoint a browser tier learned for THIS product page earlier (scraper/api_miner.py) ──
        try:
            recipe_data = await api_miner.replay(url, session_manager.get_cookies(domain))
            recipe_data = self._gate(recipe_data, url, domain, OFFICIAL_API)
            if recipe_data:
                logger.info(f"[Cascade L2F SUCCESS] {domain} -> {recipe_data.title[:40]} ({recipe_data.currency} {recipe_data.price}) from the store's own price call")
                return recipe_data, recipe_data.resolution_layer
        except Exception as e:
            _log_layer_error("L2F", f"layer for {domain}", e)

        # ── LAYER 0: Enterprise Public Direct APIs (Target, IKEA, REI, Home Depot, eBay, Croma) ──
        try:
            from app.scraper.enterprise_api_resolvers import enterprise_api_resolvers
            if is_genuine_product_pdp_url(url):
                ent_data, ent_layer = await enterprise_api_resolvers.try_resolve(url, domain)
            else:
                # Most L0 resolvers SEARCH the store for a title built from the URL's slug: a travel/category/help URL must never be answered with "some product".
                ent_data, ent_layer = None, None
            if ent_data and ((ent_data.price and ent_data.price > 0) or ent_data.title):
                if not ent_data.original_price and ent_data.price:
                    ent_data.original_price = ent_data.price
                ent_data.resolution_layer = ent_layer
                ent_data = self._gate(ent_data, url, domain, OFFICIAL_API)
                if ent_data:
                    logger.info(f"[Cascade {ent_layer} SUCCESS] {domain} -> {ent_data.title[:40]} ({ent_data.currency} {ent_data.price})")
                    return ent_data, ent_layer
        except Exception as e:
            _log_layer_error("L0", f"layer for {domain}", e)

        # ── LAYER 0B: Real-time Storefront Platform APIs (Shopify, WooCommerce, Magento) ──
        # Directly queries the store's official JSON/GraphQL product endpoints for live fluctuating prices, variants, and stock
        try:
            if is_genuine_product_pdp_url(url):
                platform_data = await PlatformApis.try_resolve(url)
                platform_data = self._gate(platform_data, url, domain, OFFICIAL_API)
                if platform_data and ((platform_data.price and platform_data.price > 0) or platform_data.title or (platform_data.in_stock is False)):
                    logger.info(f"[Cascade {platform_data.resolution_layer} SUCCESS] {domain} -> {platform_data.title[:40]} ({platform_data.currency} {platform_data.price})")
                    return platform_data, platform_data.resolution_layer
        except Exception as e:
            _log_layer_error("L0B", f"layer for {domain}", e)

        # Check if domain has a known successful fast-path layer
        fast_path = _DOMAIN_FAST_PATH_LAYER.get(domain) or session_manager.get_preferred_layer(domain)

        # Skip Layer 1 for hard anti-bot targets (e.g. Amazon, Walmart, Nike, Flipkart)
        start_layer = 2 if (domain in HARD_ANTI_BOT_DOMAINS or fast_path in ["L2_CURL_CFFI", "L4_CAMOUFOX", "L4_PLAYWRIGHT", "L4_ZENDRIVER"]) else 1

        # A store that walled a plain HTTP client a few hours ago: its plain HTTP tiers (L1, L2, L2C, L2D, L2E) are skipped, each of them would only collect another refusal.
        skip_http = bool(settings.WALL_MEMORY_HOURS and settings.ENABLE_BROWSER_FALLBACK and settings.ENABLE_BROWSER_TOOLS
                         and session_manager.recently_walled(domain, settings.WALL_MEMORY_HOURS) and _browser_tier_usable())
        if skip_http:
            start_layer = 2
            logger.info(f"[Cascade] {domain} walled a plain HTTP client recently: going straight to the browser tier")

        # ── LAYER 1: Async httpx (HTTP/2 Fast Path) ──────────────────────────
        if start_layer <= 1:
            try:
                _report("fetching", "Fetching the page")
                logger.info(f"[Cascade L1: httpx] Scraping {domain}...")
                html, status = await self._layer_1_httpx(url, proxy)
                remember_block(html, status)
                if observed_failure and observed_failure[2] == "RATE_LIMITED":
                    return self._rate_limited_result(domain, observed_failure)
                if html and not is_challenge_page(html, status):
                    data, layer_tag = self._extract_product_from_html(html, url, domain, active_parser, "L1_HTTPX")
                    if data:
                        _DOMAIN_FAST_PATH_LAYER[domain] = "L1_HTTPX"
                        session_manager.clear_walled(domain)
                        logger.info(f"[Cascade L1 SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                        return data, "L1_HTTPX"
            except Exception as e:
                _log_layer_error("L1", f"layer for {domain}", e)

        # ── LAYER 2: curl_cffi (TLS Impersonation & JA3 Spoofing) ─────────────
        try:
            _report("fetching_browser_like", "Fetching the page with a browser-like request")
            logger.info(f"[Cascade L2: curl_cffi TLS] Scraping {domain}...")
            html, status = (None, 0) if skip_http else await self._layer_2_curl_cffi(url, proxy)
            remember_block(html, status)
            if observed_failure and observed_failure[2] == "RATE_LIMITED":
                return self._rate_limited_result(domain, observed_failure)
            if html and status < 400 and not is_challenge_page(html, status):  # an error page (404/410/5xx) is never a product page
                data, layer_tag = self._extract_product_from_html(html, url, domain, active_parser, "L2_CURL_CFFI")
                if data:
                    _DOMAIN_FAST_PATH_LAYER[domain] = "L2_CURL_CFFI"
                    session_manager.clear_walled(domain)
                    logger.info(f"[Cascade L2 SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                    return data, "L2_CURL_CFFI"
        except Exception as e:
            _log_layer_error("L2", f"layer for {domain}", e)

        # ── LAYER 2C: second TLS stack (rnet) when the curl_cffi handshake was refused or returned nothing usable ──
        try:
            if browser_setup.rnet_available():
                logger.info(f"[Cascade L2C: rnet TLS] Retrying {domain} on a second TLS stack...")
                html, status = (None, 0) if skip_http else await self._layer_2_rnet(url, proxy)
                remember_block(html, status)
                if html and 0 < status < 400 and not is_challenge_page(html, status):
                    data, layer_tag = self._extract_product_from_html(html, url, domain, active_parser, "L2C_RNET")
                    if data:
                        logger.info(f"[Cascade L2C SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                        return data, "L2C_RNET"
        except Exception as e:
            _log_layer_error("L2C", f"layer for {domain}", e)

        # ── LAYERS 2D / 2E: two more independent Rust TLS stacks (primp, impit). Only when an earlier layer actually saw a wall, so a plain
        #    404 or an empty page never costs three more requests to the same store. A genuine 429 stops escalation. ──
        if observed_failure and observed_failure[2] != "RATE_LIMITED":
            for tag, kind in (("L2D_PRIMP", "primp"), ("L2E_IMPIT", "impit")):
                try:
                    if not browser_setup.rust_client_available(kind):
                        continue
                    logger.info(f"[Cascade {tag}] Retrying {domain} on the {kind} TLS stack...")
                    html, status = (None, 0) if skip_http else await self._layer_2_rust_client(kind, url, proxy)
                    remember_block(html, status)
                    if observed_failure and observed_failure[2] == "RATE_LIMITED":
                        return self._rate_limited_result(domain, observed_failure)
                    if html and 0 < status < 400 and not is_challenge_page(html, status):
                        data, layer_tag = self._extract_product_from_html(html, url, domain, active_parser, tag)
                        if data:
                            logger.info(f"[Cascade {tag} SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                            return data, tag
                except Exception as e:
                    _log_layer_error(tag[:3], f"layer for {domain}", e)

        # ── LAYER 2B: the platform's own product JSON (Shopify /products/<handle>.js), only after the HTML layers failed ──
        try:
            if "/products/" in url or "/product/" in url:
                _report("platform_feed", "Reading the store's own product feed")
            platform_data = await PlatformApis.try_resolve(url)
            platform_data = self._gate(platform_data, url, domain, OFFICIAL_API)
            if platform_data:
                logger.info(f"[Cascade L2B SUCCESS] {domain} -> {platform_data.title[:40]} ({platform_data.currency} {platform_data.price})")
                return platform_data, platform_data.resolution_layer
        except Exception as e:
            _log_layer_error("L2B", f"layer for {domain}", e)

        # ── LAYER 2B (more): VTEX's public catalog and a Shopify store's own myshopify host, named by the store's OWN page (scraper/platform_apis_extra.py) ──
        try:
            extra_data = self._gate(await PlatformApisExtra.try_resolve(url, LAST_SEEN_PAGE.get()), url, domain, OFFICIAL_API)
            if extra_data:
                logger.info(f"[Cascade L2B SUCCESS] {domain} -> {extra_data.title[:40]} ({extra_data.currency} {extra_data.price}) via {extra_data.resolution_layer}")
                return extra_data, extra_data.resolution_layer
        except Exception as e:
            _log_layer_error("L2B-extra", f"layer for {domain}", e)

        # ── LAYER 3: Amazon Live Search Card Resolver ────────────────────────
        if "amazon" in domain and is_genuine_product_pdp_url(url):
            try:
                _report("search_lookup", "Looking the product up on Amazon's search page")
                logger.info(f"[Cascade L3: TLS Search Resolver] Resolving {domain} item via search card...")
                data = self._gate(await self._resolve_amazon_via_search(url, domain), url, domain, SEARCH_CARD)
                if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                    logger.info(f"[Cascade L3 SUCCESS] {domain} -> {data.title[:40]} ({data.currency} {data.price})")
                    return data, "L3_SEARCH_RESOLVER"
            except Exception as e:
                _log_layer_error("L3", f"layer for {domain}", e)

        # ── LAYER 3B: Universal Store Search Resolver ────────────────────────
        # For non-Amazon enterprise stores: query the store's own search page
        if domain in STORE_SEARCH_ENDPOINTS and is_genuine_product_pdp_url(url):  # a help/legal/landing URL must never be answered with "some product"
            try:
                _report("search_lookup", "Looking the product up on the store's search page")
                logger.info(f"[Cascade L3B: Store Search Resolver] Querying {domain} search page...")
                data = self._gate(await self._resolve_via_store_search(url, domain, active_parser), url, domain, SEARCH_CARD)
                if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                    logger.info(f"[Cascade L3B SUCCESS] {domain} -> {data.title[:40]} ({data.currency} {data.price})")
                    return data, "L3B_STORE_SEARCH"
            except Exception as e:
                _log_layer_error("L3B", f"layer for {domain}", e)

        # ── LAYER 3C: Edge Anti-Bot Reader (Direct PDP Markdown Extraction) ──
        try:
            logger.info(f"[Cascade L3C: Edge Reader] Routing {domain} through Edge reader engine...")
            data = (
                await self._layer_5_edge_reader(url, domain, active_parser)
                if settings.ALLOW_THIRD_PARTY_READERS  # forwards the product URL to r.jina.ai
                else None
            )
            data = self._gate(data, url, domain, THIRD_PARTY_READER)
            if data and data.title and len(data.title) >= 3 and ((data.price and data.price > 0) or data.is_member_only or not data.in_stock):
                logger.info(f"[Cascade L3C SUCCESS: Edge Reader] {domain} -> {data.title[:40]} (${data.price})")
                return data, "L5_EDGE_READER"
        except Exception as e:
            _log_layer_error("L3C", f"layer for {domain}", e)

        # ── LAYER 3D: Local Anti-Detect Sidecar Solver (CloakBrowser / waguriagentic) ─
        if captcha_sidecar.is_enabled:
            try:
                logger.info(f"[Cascade L3D: Sidecar Solver] Delegating {domain} challenge to local anti-detect sidecar...")
                sidecar_html, _ = await captcha_sidecar.solve_challenge(url, proxy=proxy)
                if sidecar_html and not is_challenge_page(sidecar_html):
                    data = self._gate(
                        active_parser.parse(sidecar_html, url) or adaptive_locator.extract_product_data(sidecar_html, url, domain),
                        url, domain, PAGE_DOM,
                    )
                    if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                        logger.info(f"[Cascade L3D SUCCESS: Sidecar] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L3D_SIDECAR"
            except Exception as e:
                _log_layer_error("L3D", f"layer for {domain}", e)

        # ── LAYER 4: Heavy Browser Escalation (Camoufox C++ Stealth -> Playwright) ───
        if settings.ENABLE_BROWSER_FALLBACK:
            if not proxy and proxy_manager.has_proxies and (observed_failure or session_manager.recently_walled(domain, settings.WALL_MEMORY_HOURS)):
                proxy = await proxy_manager.get_working_proxy(for_domain=domain)
                if proxy:
                    _PROXY_USED.set(proxy)
            zendriver_done = False

            async def _try_zendriver() -> Optional[Tuple[ScrapedData, str]]:
                nonlocal zendriver_done
                zendriver_done = True
                try:
                    if not browser_setup.zendriver_ready():
                        return None
                    logger.info(f"[Cascade L4C: zendriver] Launching Chrome for {domain}...")
                    html = await retry_optional(lambda: self._layer_4_zendriver(url, proxy), retries=1, label="L4C")
                    note_seen_page(html or "", rendered=True)
                    if html and not is_challenge_page(html):
                        data, _tag = self._extract_product_from_html(html, url, domain, active_parser, "L4_ZENDRIVER")
                        if data:
                            logger.info(f"[Cascade L4C SUCCESS: zendriver] {domain} -> {data.title[:40]} (${data.price})")
                            return data, "L4_ZENDRIVER"
                except Exception as e:
                    _log_layer_error("L4C", f"zendriver for {domain}", e)
                return None

            tools_run: set = set()
            tool_spend = {"no_price": 0}
            error_label = {"camoufox": "L4A", "playwright": "L4B", "zendriver": "L4C"}

            def _tool_order() -> list:
                preferred = session_manager.get_preferred_layer(domain)
                pref = preferred[3:].lower() if preferred and preferred.startswith("L4_") else None
                return browser_tools.ordered(domain, pref, last_wall_vendor)

            def _runner(name):
                """A coroutine function returning a browser_tools.ToolResult for one participant of the race, or None when it cannot run here."""
                builtin = {
                    "camoufox": (browser_setup.camoufox_ready, self._layer_4_camoufox, "L4A"),
                    "playwright": (browser_setup.playwright_ready, self._layer_4_playwright, "L4B"),
                    "zendriver": (browser_setup.zendriver_ready, self._layer_4_zendriver, "L4C"),
                }.get(name)
                if builtin:
                    ready, layer, label = builtin
                    if not ready():
                        if name != "zendriver":
                            browser_setup.warn_once(name)
                        return None

                    async def run_builtin():
                        html = await retry_optional(lambda: layer(url, proxy), retries=1, label=label)
                        return browser_tools.ToolResult(html or "", url, {}, [])
                    return run_builtin
                if not settings.ENABLE_BROWSER_TOOLS or not browser_tools.is_available(name):
                    return None

                async def run_tool():
                    return await browser_tools.fetch(name, url, proxy, is_challenge_page, timeout=settings.BROWSER_TOOL_TIMEOUT)
                return run_tool

            def _read(name: str, res) -> Optional[Tuple[ScrapedData, str]]:
                """What the cascade does with one participant's page: gates, extraction, memory of what worked."""
                nonlocal browser_saw_real_page
                html = res.html or ""
                status = getattr(res, "status", 200)
                if status >= 400 and not rendered_product_despite_status(html, status):
                    return None   # an HTTP-only tool handed back an error page: not a rendered page, and not evidence that the browser got through
                note_seen_page(html, rendered=True)
                if res.final_url and redirect_is_suspicious(url, res.final_url):
                    logger.info(f"[L4T {name}] {url[:120]} ended on {res.final_url[:120]}: the store redirected away from the product page")
                    return None
                remember_block(html, 200 if html else 0)
                if not html or is_challenge_page(html):
                    return None
                browser_saw_real_page = True
                if res.network:   # the page's own JSON calls with their addresses: corroboration material, and the API Miner's input
                    html += api_miner.embed(res.network)
                elif res.network_json:
                    html += "".join(f'<script type="application/x-pricehound-network">{b.replace("</script", chr(60) + chr(92) + "/script")}</script>' for b in res.network_json)
                tag = f"L4_{name.upper()}"
                data, _tag = self._extract_product_from_html(html, url, domain, active_parser, tag)
                if data:
                    self._mine_price_call(html, url, data)
                    if res.cookies:
                        session_manager.store_cookies(domain, res.cookies)   # the clearance the wall issued: the cheap HTTP layers reuse it next time
                    session_manager.record_strategy_success(domain, tag)
                    logger.info(f"[Cascade L4T SUCCESS: {name}] {domain} -> {data.title[:40]} (${data.price})")
                    return data, tag
                tool_spend["no_price"] += 1
                return None

            async def _race(names) -> Optional[Tuple[ScrapedData, str]]:
                """Browser tiers raced up to BROWSER_TOOL_PARALLEL at a time, in benchmark order, each started BROWSER_TOOL_STAGGER_SECONDS after the previous one
                if nothing has answered yet (a store is never shown three browsers in the same second): the first whose page passes the gates and extracts wins,
                the rest are cancelled (their browsers are closed). Bounded: BROWSER_TOOL_BUDGET_SECONDS of wall clock, and no new participant starts once
                BROWSER_TOOL_MAX_NO_PRICE of them read a real page that states no price (another engine will not conjure one). When at least two participants
                ran and every one of them got a challenge page, the store is left alone for BROWSER_WALL_COOLDOWN_SECONDS."""
                nonlocal observed_failure
                if time.monotonic() < _WALL_COOLDOWN.get(domain, 0.0):
                    logger.info(f"[Cascade L4T] {domain}: every browser tier was challenged a moment ago; not trying again for now")
                    if observed_failure is None:   # report it as the wall it is, so the scheduler waits (12 h) instead of retrying in an hour
                        observed_failure = (FailureReason.WAF_CHALLENGE_BLOCKED, 403, "COOLDOWN")
                    return None
                queue = [n for n in names if n not in tools_run]
                deadline = time.monotonic() + settings.BROWSER_TOOL_BUDGET_SECONDS
                running: Dict[asyncio.Future, str] = {}
                started = challenged = 0
                try:
                    while queue or running:
                        more = bool(queue) and time.monotonic() < deadline and tool_spend["no_price"] < settings.BROWSER_TOOL_MAX_NO_PRICE
                        if more and len(running) < max(1, settings.BROWSER_TOOL_PARALLEL):
                            name = queue.pop(0)
                            runner = _runner(name)
                            if runner is None:
                                continue
                            tools_run.add(name)
                            started += 1
                            logger.info(f"[Cascade L4T: {name}] Trying {domain}...")
                            running[asyncio.ensure_future(_slot(runner))] = name
                        if not running:
                            if not more:
                                break
                            continue
                        can_add = more and bool(queue) and len(running) < max(1, settings.BROWSER_TOOL_PARALLEL)
                        wait_for_s = settings.BROWSER_TOOL_STAGGER_SECONDS if can_add else max(1.0, deadline - time.monotonic())
                        done, _ = await asyncio.wait(list(running), timeout=wait_for_s, return_when=asyncio.FIRST_COMPLETED)
                        if not done:
                            if can_add:
                                continue   # nobody answered yet: start the next participant
                            logger.info(f"[Cascade L4T] {domain}: out of time ({settings.BROWSER_TOOL_BUDGET_SECONDS}s) with {len(running)} still running")
                            break
                        for task in done:
                            name = running.pop(task)
                            try:
                                res = task.result()
                            except asyncio.CancelledError:
                                continue
                            except Exception as e:
                                _log_layer_error(error_label.get(name, f"L4T:{name}"), f"{name} for {domain}", e)
                                continue
                            if res is None:        # a tool that gave up hands back nothing: that is "no page", not an error to crash on
                                continue
                            before = tool_spend["no_price"]
                            found = _read(name, res)
                            if found:
                                return found
                            if tool_spend["no_price"] == before and (res.html or "") and is_challenge_page(res.html):
                                challenged += 1
                        if tool_spend["no_price"] >= settings.BROWSER_TOOL_MAX_NO_PRICE and not running:
                            logger.info(f"[Cascade L4T] {domain}: {tool_spend['no_price']} real pages without a price; stopping")
                            break
                    if started >= 2 and challenged >= started:
                        _WALL_COOLDOWN[domain] = time.monotonic() + settings.BROWSER_WALL_COOLDOWN_SECONDS
                finally:
                    for task in running:
                        task.cancel()
                    if running:
                        await asyncio.gather(*running, return_exceptions=True)
                return None

            # ── headed first (only when a display is available and BROWSER_HEADED is on): a windowed Chrome is the one that passes more walls ──
            if observed_failure and observed_failure[2] != "RATE_LIMITED" and browser_setup.headed_ready(settings.BROWSER_HEADED):
                tools_run.add("zendriver")
                headed_first = await _try_zendriver()
                if headed_first:
                    return headed_first

            # ── the race: every headless participant in measured order (selenium-driverless, Camoufox, VoidCrawl, Scout, ... Playwright), three at a time ──
            found = await _race(_tool_order())
            if found:
                return found

        # (The former layer 5, search-engine snippet prices, was removed: scraper/trust.py never accepts a snippet as a price.)

        # ── LAYER 6: Managed API Fallback (Optional for Enterprise Hard Targets) ──────
        if settings.MANAGED_SCRAPER_API_KEY:
            try:
                logger.info(f"[Cascade L6: Managed API Fallback] Routing {domain} through managed proxy gateway...")
                data = self._gate(await self._layer_6_managed_api(url, domain, active_parser), url, domain, PAGE_DOM)
                if data and data.price and data.price > 0:
                    logger.info(f"[Cascade L6 SUCCESS: Managed API] {domain} -> {data.title[:40]} (${data.price})")
                    return data, "L6_MANAGED_API"
            except Exception as e:
                _log_layer_error("L6", f"layer for {domain}", e)


        if observed_failure and browser_saw_real_page and observed_failure[2] != "RATE_LIMITED":
            # The HTTP tiers met a wall, but a browser tier then loaded a real page that simply had no readable price (wrong page, JavaScript-only, out of range of
            # the extractors). Calling that "blocked" hid the real cause and made the harness give up on the store; it is reported as a plain gap.
            logger.warning(f"[Cascade FAILED ALL LAYERS] {url}: a browser rendered a real page, but no price could be read from it. Returning honest gap.")
            return None, "FAILED"

        if observed_failure:
            reason, status, detector = observed_failure
            logger.warning(
                "[Cascade BLOCKED] %s returned %s (%s). Returning honest gap.",
                url,
                reason.value,
                detector,
            )
            return None, f"FAILED:{reason.value}:{status or ''}:{detector or ''}"

        logger.warning(f"[Cascade FAILED ALL LAYERS] {url} could not be scraped. Returning honest gap.")
        return None, "FAILED"

    async def _layer_5_edge_reader(self, url: str, domain: str, active_parser: BaseStoreParser) -> Optional[ScrapedData]:
        """
        Layer 5: Edge Anti-Bot Reader (Jina AI Edge Engine).
        Direct unblocked markdown/HTML extraction with authentic title, price, images, and stock status.
        """
        from rapidfuzz import fuzz
        from app.services.image_resolver import upgrade_cdn_image_url, is_valid_product_image_url
        from app.services.currency import infer_currency_from_domain_or_text

        clean_url = re.sub(r'(\?|\&)(?:utm_[^=&]+|ref=[^=&]+|tag=[^=&]+|ascsubtag=[^=&]+|ref_=[^=&]+)=[^&#]*', '', url).rstrip('?&')
        jina_url = f"https://r.jina.ai/{clean_url}"
        headers = {
            "Accept": "text/html,application/xhtml+xml,text/plain",
            "User-Agent": CHROME_WIN_UA,
        }
        try:
            async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
                resp = await client.get(jina_url, headers=headers)

                if resp.status_code == 200 and resp.text and len(resp.text) > 100:
                    text = resp.text.replace("\r\n", "\n")

                    # 1. Extract Title
                    title = ""
                    title_m = re.search(r"^Title:\s*(.+)$", text, re.MULTILINE)
                    if title_m:
                        title = title_m.group(1).strip()
                        title = re.sub(r"\s*-\s*Newegg\.com|\s*\|\s*Newegg|\s*-\s*Walmart\.com|\s*-\s*Best Buy|\s*-\s*Target", "", title).strip()

                    if not title or len(title) < 4:
                        h1_m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
                        if h1_m:
                            title = h1_m.group(1).strip()

                    # 2. Extract Stock status
                    in_stock = True
                    if any(k in text.lower() for k in ["out of stock", "currently out of stock", "sold out", "temporarily unavailable"]):
                        in_stock = False

                    # 3. Clean markdown formatting for price extraction
                    clean_text = re.sub(r'\*+', '', text)

                    # 4. Extract Price & Original Price (Supports $, €, £, ₹, ¥, CAD, AUD, USD, GBP, EUR, INR)
                    price_val = None
                    orig_price = None

                    # Pattern A: Buybox with discount/was-price e.g. "$419.99 $474.31[What's this?] Save: $54.32" or "£199.99 £249.99"
                    m_buybox = re.search(r'(?:[$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD)\s*)\s*([0-9]{1,4}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s+(?:(?:[$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD)\s*)\s*([0-9]{1,4}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?))?\s*(?:\[What\'s this\?\]|Save:)', clean_text, re.IGNORECASE)
                    if m_buybox:
                        price_val = parse_numeric_price(m_buybox.group(1))
                        if m_buybox.group(2):
                            orig_price = parse_numeric_price(m_buybox.group(2))
                    else:
                        # Pattern B: Price followed by Save:
                        m_save = re.search(r'(?:[$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD)\s*)\s*([0-9]{1,4}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*(?:\n|\s)+Save:\s*(?:[$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD)\s*)\s*([0-9]{1,4}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)', clean_text, re.IGNORECASE)
                        if m_save:
                            price_val = parse_numeric_price(m_save.group(1))
                            save_val = parse_numeric_price(m_save.group(2))
                            if price_val and save_val:
                                orig_price = round(price_val + save_val, 2)
                        else:
                            # Pattern C: Contextual multi-currency scan
                            all_prices = []
                            for m in re.finditer(r'(?:[$€£₹¥]|(?:USD|EUR|GBP|INR|CAD|AUD)\s*)\s*([0-9]{1,4}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)', clean_text, re.IGNORECASE):
                                p_str = m.group(1)
                                val = parse_numeric_price(p_str)
                                if not val or val <= 0:
                                    continue
                                pos = m.start()
                                ctx = clean_text[max(0, pos-80):min(len(clean_text), pos+80)].lower()
                                if any(k in ctx for k in ["sponsored", "combo discount", "shipping", "value:$", "apr", "/mo", "free gift", "monthly"]):
                                    continue
                                all_prices.append((val, pos))
                            if all_prices:
                                price_val = all_prices[0][0]
                                if len(all_prices) > 1 and all_prices[1][0] > price_val:
                                    orig_price = all_prices[1][0]

                    # 5. Semantic Image Alignment with Strict Entity Disambiguation
                    img_tuples = re.findall(r'!\[(.*?)\]\((https?://[^\s)]+\.(?:jpg|png|webp|jpeg|svg)[^\s)]*)\)', text, re.IGNORECASE)
                    title_lower = title.lower()

                    # Domain mismatch negative cues (Prevents picking a GPU image for a RAM product)
                    conflicting_hardware_terms = []
                    if any(k in title_lower for k in ["memory", "ram", "ddr4", "ddr5"]):
                        conflicting_hardware_terms = ["graphics card", "radeon", "geforce", "rtx", "rx 90", "rx 70", "power supply", "psu", "motherboard", "case"]
                    elif any(k in title_lower for k in ["ssd", "nvme", "m.2", "hard drive", "storage"]):
                        conflicting_hardware_terms = ["graphics card", "geforce", "radeon", "motherboard", "power supply"]

                    ranked_images = []
                    for alt, img_url in img_tuples:
                        img_lower = img_url.lower()
                        alt_lower = alt.lower()

                        # Reject non-product badges/icons
                        if any(k in img_lower for k in ["logo", "icon", "banner", "spark", "promotions", "badge", "btn", "qr", "app", "anniversary", "autor", "d2c"]):
                            continue
                        if any(k in alt_lower for k in ["newegg", "logo", "icon", "banner", "subscribe", "app", "anniversary", "chest", "avatar", "empty"]):
                            continue

                        score = 0
                        if alt:
                            sim = fuzz.token_set_ratio(alt_lower, title_lower)
                            score += sim
                            if "main image" in alt_lower or "primary" in alt_lower:
                                score += 50

                        # Hard negative penalty if alt mentions conflicting hardware
                        if any(t in alt_lower for t in conflicting_hardware_terms):
                            score -= 200

                        if "productimage" in img_lower or "product" in img_lower:
                            score += 20
                        if "nb640" in img_lower or "nb1280" in img_lower:
                            score += 20

                        upgraded = upgrade_cdn_image_url(img_url)
                        if is_valid_product_image_url(upgraded):
                            ranked_images.append((score, alt, upgraded))

                    ranked_images.sort(key=lambda x: x[0], reverse=True)

                    img_candidates = []
                    for _, _, u in ranked_images:
                        if u not in img_candidates:
                            img_candidates.append(u)

                    best_img = img_candidates[0] if img_candidates else None
                    curr = infer_currency_from_domain_or_text(domain, title or "")

                    if title and (price_val or not in_stock):
                        return ScrapedData(
                            title=title,
                            price=price_val,
                            original_price=orig_price,
                            currency=curr,
                            in_stock=in_stock,
                            image_url=best_img,
                            image_candidates=img_candidates[:5],
                        )
        except Exception as e:
            logger.debug(f"[Edge Reader Error] {url}: {e}")
        return None


    async def _layer_6_managed_api(self, url: str, domain: str, active_parser: BaseStoreParser) -> Optional[ScrapedData]:
        """
        Optional automated fallback for enterprise stores when a managed
        scraping API key (ZenRows, Scrapfly, Bright Data, Oxylabs, ScraperAPI) is configured.
        """
        html = await managed_scraper.fetch_page(url, render_js=True)
        if html and not is_challenge_page(html):
            data = active_parser.parse(html, url)
            if not data or ((not data.price or data.price <= 0) and not data.is_member_only and data.in_stock):
                soup = BeautifulSoup(html, "lxml")
                data = (
                    self._extract_first_product_json_ld(soup, html, domain)
                    or self._extract_next_data_product(html, domain)
                    or self._parse_rendered_dom_for_price(soup, domain)
                    or adaptive_locator.extract_product_data(html, url, domain)
                )
            return data
        return None


    async def _layer_1_httpx(self, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        """L1 with jittered-backoff retries on timeouts / connection errors / transient 5xx (never on 4xx or 429)."""
        return await retry_fetch(lambda: self._layer_1_httpx_once(url, proxy), retries=2, label="L1")

    async def _layer_1_httpx_once(self, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().removeprefix("www.").strip()
        headers = SmartHeaderGenerator.get_browser_headers(domain=domain)
        headers["Accept-Encoding"] = decodable_accept_encoding()   # httpx returns Brotli/zstd it cannot decode as raw bytes; L2 (libcurl) decodes by itself, so only L1 narrows this
        # The request hook re-validates the host on every redirect hop (SSRF guard).
        async with httpx.AsyncClient(
            http2=True, proxy=proxy, timeout=12.0, follow_redirects=True, event_hooks=_SSRF_GUARD_HOOKS
        ) as client:
            _t0 = time.monotonic()
            resp = await client.get(url, headers=headers)
            rate_limiter.record_latency(domain, time.monotonic() - _t0)
            if resp.status_code == 429 and (resp.headers.get("x-vercel-mitigated", "").lower() == "challenge"):
                # Vercel's "Security Checkpoint" answers 429 to a client whose TLS handshake does not match its claimed browser. That is a bot challenge, not
                # throttling: report it as a block so the browser-grade TLS layers (curl_cffi / rnet) run instead of the cascade backing off the whole store.
                return None, 403
            if resp.status_code in (429, 503):
                retry_after_registry.record(domain, parse_retry_after(resp.headers.get("retry-after")))
            if resp.status_code >= 400:
                return None, resp.status_code
            if redirect_is_suspicious(url, str(resp.url)):
                logger.info(f"[Layer 1] {url[:120]} redirected to {str(resp.url)[:120]}: not the product page")
                return None, 404
            text = _response_text(resp)
            if not text or len(text.strip()) == 0 or text.count('\x00') > 5 or sum(1 for c in text[:200] if ord(c) > 127 and not c.isalnum()) > 40 or looks_like_undecoded_body(text):
                return None, resp.status_code
            self._last_html = text
            return text, resp.status_code

    async def _layer_2_rnet(self, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        """
        L2C: the same job as L2 on a second, independent TLS/HTTP2 stack (rnet, BoringSSL) with its own Chrome profile. A store that fingerprints
        curl_cffi's handshake often accepts this one. rnet sends the User-Agent and client hints that belong to its profile by itself, so the identity
        is consistent by construction. Redirects are followed by hand so every hop passes the SSRF guard.
        """
        import rnet
        from urllib.parse import urljoin
        profile = browser_setup.rnet_chrome_profile()
        if not profile:
            return None, 0
        options = dict(impersonate=getattr(rnet.Impersonate, profile), allow_redirects=False, timeout=25, verify=True)
        if proxy:
            options["proxies"] = [rnet.Proxy.all(proxy)]
        client = rnet.Client(**options)
        target = url
        try:
            for _ in range(5):
                if not await is_safe_url_host_async(target):
                    return None, 0
                response = await client.get(target)
                status = int(response.status)
                if status in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        return None, status
                    target = urljoin(target, location.decode("utf-8", "replace") if isinstance(location, bytes) else str(location))
                    continue
                return await response.text(), status
            return None, 310
        except Exception as e:
            _log_layer_error("L2C", f"rnet for {url}", e)
            return None, 0

    async def _layer_2_rust_client(self, kind: str, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        """
        L2D (primp) / L2E (impit): the L2C job on two more Rust HTTP stacks, each sending the Chrome identity that belongs to its own profile.
        Redirects are followed by hand so every hop passes the SSRF guard, and a hop that ends on a non-product page is dropped like in L2.
        """
        from urllib.parse import urljoin
        if kind == "primp":
            import primp
            client = primp.AsyncClient(impersonate="chrome", follow_redirects=False, timeout=25, proxy=proxy or None)
        else:
            import impit
            client = impit.AsyncClient(browser="chrome", follow_redirects=False, timeout=25, proxy=proxy or None)
        target = url
        try:
            for _ in range(5):
                if not await is_safe_url_host_async(target):
                    return None, 0
                response = await client.get(target)
                status = int(response.status_code)
                if status in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        return None, status
                    target = urljoin(target, location)
                    if redirect_is_suspicious(url, target):
                        return None, 404
                    continue
                return response.text, status
            return None, 310
        except Exception as e:
            _log_layer_error("L2D" if kind == "primp" else "L2E", f"{kind} for {url}", e)
            return None, 0

    async def _layer_2_curl_cffi(self, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        """L2 with jittered-backoff retries on transient failures (never on 4xx or 429)."""
        return await retry_fetch(lambda: self._layer_2_curl_cffi_once(url, proxy), retries=1, label="L2")

    async def _layer_2_curl_cffi_once(self, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        from curl_cffi.requests import AsyncSession
        from app.scraper.token_bridge import token_bridge
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().removeprefix("www.").strip()

        # Check TokenBridge for cached telemetry (x-kpsdk-ct, x-kpsdk-st, _abck)
        telemetry = token_bridge.get_cached_telemetry(domain)

        # Check Cloudflare & Akamai Harvester caches
        from app.scraper.modules.cf_clearance_harvester import cf_clearance_harvester
        from app.scraper.modules.akamai_harvester import akamai_harvester
        cookies = {}
        cf_tok = cf_clearance_harvester.get_token(domain)
        if cf_tok and cf_tok.get("cookies"):
            cookies.update(cf_tok["cookies"])
        ak_tok = akamai_harvester.get_token(domain)
        if ak_tok and ak_tok.get("cookies"):
            cookies.update(ak_tok["cookies"])

        target_url = url
        if "walmart.com" in url or "walmart.com" in domain:
            profile = "safari17_2_ios"
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Sec-Fetch-Site": "none",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
            }
        elif "ebay." in domain or "ebay.com" in url:
            profile = "safari17_2_ios"
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
            if "www.ebay.com" in target_url:
                target_url = target_url.replace("www.ebay.com", "m.ebay.com")
            elif "ebay.com" in target_url and "m.ebay.com" not in target_url:
                target_url = target_url.replace("ebay.com", "m.ebay.com")
        elif "tatacliq.com" in domain or "tatacliq.com" in url:
            profile = "safari17_2_ios"
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-IN,en;q=0.9",
            }
        elif "dell.com" in domain or "dell.com" in url:
            profile = "safari17_0"
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        elif "lululemon.com" in domain or "lululemon.com" in url:
            profile = "safari17_2_ios"
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        else:
            profile = CHROME_TARGET
            headers = SmartHeaderGenerator.get_browser_headers(domain=domain, platform="windows")

        if "amazon" in domain:
            cookies["i18n-prefs"] = "USD"
            cookies["lc-main"] = "en_US"
            cookies["sp-cdn"] = '"L5Z9:IN"'

        if telemetry:
            headers.update(telemetry.headers)
            cookies.update(telemetry.cookies)


        # Merge persistent Session Vault cookies for login-gated stores (Costco, Sam's Club, etc.)
        from app.services.session_vault import session_vault
        vault_cookies = session_vault.get_cookies(domain)
        vault_headers = session_vault.get_headers(domain)
        if vault_cookies:
            cookies.update(vault_cookies)
        if vault_headers:
            headers.update(vault_headers)

        # Merge harvested session manager clearance cookies (DrissionPage-style hybrid sync)
        harvested_cookies = session_manager.get_cookies(domain)
        if harvested_cookies:
            cookies.update(harvested_cookies)

        # Inject standard operational cookies for specific retail domains
        if "steampowered.com" in domain:
            cookies.update({
                "birthtime": "568022401",
                "mature_content": "1",
                "wants_mature_content": "1",
                "lastagecheckage": "1-0-1988"
            })
        elif "microcenter.com" in domain:
            cookies.update({"storeSelected": "029", "storeZip": "43228"})
        elif "costco.com" in domain:
            cookies.update({"deliveryPostalCode": "98101", "warehouse": "1"})


        proxies = {"http": proxy, "https": proxy} if proxy else None
        resp = None
        try:
            async with AsyncSession(impersonate=profile) as s:
                _t0 = time.monotonic()
                resp = await s.get(target_url, headers=headers, cookies=cookies, timeout=15, proxies=proxies, allow_redirects=True)
                rate_limiter.record_latency(domain, time.monotonic() - _t0)
        except Exception as e:
            logger.debug(f"[Layer 2 initial session error] {domain}: {e}")

        if (resp is None or resp.status_code in [403, 429]) and profile != "safari17_0":
            try:
                fallback_headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                }
                async with AsyncSession(impersonate="safari17_0") as s_fallback:
                    resp_fallback = await s_fallback.get(target_url, headers=fallback_headers, timeout=12, proxies=proxies, allow_redirects=True)
                    fb_final = str(getattr(resp_fallback, "url", "") or "")
                    fb_safe = (not fb_final) or fb_final == target_url or await is_safe_url_host_async(fb_final)
                    fb_text = _response_text(resp_fallback) if fb_safe and resp_fallback.status_code < 400 else ""
                    if fb_text and len(fb_text) > 5000:
                        self._last_html = fb_text
                        return fb_text, resp_fallback.status_code
            except Exception:
                logger.debug("cascade._layer_2_curl_cffi_once: ignored error", exc_info=True)
        if resp is not None:
            # curl_cffi follows redirects itself, so verify where we ended up: never hand back a body
            # that came from a non-public host reached through a redirect chain.
            final_url = str(getattr(resp, "url", "") or "")
            if final_url and final_url != target_url and not await is_safe_url_host_async(final_url):
                logger.warning(f"[Layer 2 SSRF Guard] Discarding response redirected to non-public host: {final_url[:200]}")
                return "", 403
            if resp.status_code in (429, 503):
                retry_after_registry.record(domain, parse_retry_after((getattr(resp, "headers", None) or {}).get("retry-after")))
            if final_url and redirect_is_suspicious(url, final_url):
                logger.info(f"[Layer 2] {url[:120]} redirected to {final_url[:120]}: not the product page")
                return "", 404
            body = _response_text(resp)
            if looks_like_undecoded_body(body):
                logger.info(f"[Layer 2] {url[:120]} answered with a body that is not text (undecoded {(getattr(resp, 'headers', None) or {}).get('content-encoding', 'unknown')} content)")
                return "", resp.status_code
            if resp.status_code < 400 and body:
                self._last_html = body
            return body, resp.status_code
        return "", 500

    async def _resolve_amazon_via_search(self, url: str, domain: str) -> Optional[ScrapedData]:
        from curl_cffi.requests import AsyncSession
        from app.scraper.dedup import calculate_token_similarity

        asin, slug = _extract_amazon_asin_or_keywords(url)
        if not asin and not slug:
            return None

        # Set locale-specific Accept-Language for regional Amazon domains
        accept_lang = "en-US,en;q=0.9"
        if "amazon.co.uk" in domain:
            accept_lang = "en-GB,en;q=0.9"
        elif "amazon.de" in domain:
            accept_lang = "de-DE,de;q=0.9,en;q=0.5"
        elif "amazon.fr" in domain:
            accept_lang = "fr-FR,fr;q=0.9,en;q=0.5"
        elif "amazon.co.jp" in domain:
            accept_lang = "ja-JP,ja;q=0.9,en;q=0.5"
        elif "amazon.in" in domain:
            accept_lang = "en-IN,en;q=0.9"

        headers = {
            "User-Agent": random.choice(DESKTOP_USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": accept_lang,
        }

        # Amazon-specific cookies to force correct locale and prevent geo-redirect
        AMAZON_LOCALE_COOKIES = {
            "amazon.com":    {"i18n-prefs": "USD", "lc-main": "en_US"},
            "amazon.co.uk":  {"i18n-prefs": "GBP", "lc-main": "en_GB"},
            "amazon.ca":     {"i18n-prefs": "CAD", "lc-main": "en_CA"},
            "amazon.de":     {"i18n-prefs": "EUR", "lc-main": "de_DE"},
            "amazon.fr":     {"i18n-prefs": "EUR", "lc-main": "fr_FR"},
            "amazon.in":     {"i18n-prefs": "INR", "lc-main": "en_IN"},
            "amazon.co.jp":  {"i18n-prefs": "JPY", "lc-main": "ja_JP"},
            "amazon.com.au": {"i18n-prefs": "AUD", "lc-main": "en_AU"},
        }
        cookies = AMAZON_LOCALE_COOKIES.get(domain, {})

        # Search Strategy: Pass 1 with ASIN, Pass 2 with Slug if ASIN yields 0 matches
        search_terms = []
        if asin:
            search_terms.append(("asin", asin))
        if slug:
            search_terms.append(("slug", slug))

        target_card = None

        async with AsyncSession(impersonate=CHROME_TARGET) as s:
            for term_type, term in search_terms:
                search_url = f"https://www.{domain}/s?k={urllib.parse.quote_plus(term)}"
                resp = await get_with_retry(s, search_url, headers=headers, cookies=cookies, timeout=15, allow_redirects=True)
                if resp.status_code != 200 or not resp.text:
                    continue

                soup = BeautifulSoup(resp.text, "lxml")
                cards = soup.select("div[data-component-type='s-search-result'], div.s-result-item[data-asin]")

                if term_type == "asin":
                    for card in cards:
                        card_asin = card.get("data-asin", "").strip().upper()
                        if card_asin == asin:
                            target_card = card
                            break
                    # No exact-ASIN card -> no result. (Picking "the first card" returned a different product.)
                    if target_card:
                        break
                elif term_type == "slug":
                    best_score = 0.0
                    for card in cards:
                        title_el = card.select_one("h2 a span, h2 span, a.a-link-normal span.a-text-normal")
                        if not title_el:
                            continue
                        t_text = title_el.get_text(strip=True)
                        score = calculate_token_similarity(slug, t_text)
                        if score > best_score and score >= 0.30:
                            best_score = score
                            target_card = card
                    if target_card:
                        break

            if not target_card:
                return None


            title_el = target_card.select_one("h2 a span, h2 span, a.a-link-normal span.a-text-normal")
            price_el = target_card.select_one("span.a-price:not(.a-text-price) span.a-offscreen, span.a-price:not(.a-text-price)")
            orig_price_el = target_card.select_one("span.a-price.a-text-price span.a-offscreen")
            img_el = target_card.select_one("img.s-image")
            rating_el = target_card.select_one("span.a-icon-alt")

            if not title_el:
                return None

            title = title_el.get_text(strip=True)
            price_raw_text = ""
            if price_el:
                offscreen = price_el.select_one("span.a-offscreen")
                price_raw_text = offscreen.get_text(strip=True) if offscreen else price_el.get_text(strip=True)
            price = parse_numeric_price(price_raw_text) if price_raw_text else None

            # A card without its own price block ("See options", "More buying choices from EUR 59.98", an unavailable item) has NO price for this
            # product: the free-text amounts on such a card are other sellers' / used offers. Never read a price out of card text; the product
            # page below is asked instead and an unavailable item stays unpriced.
            if not price or price <= 0:
                # If search card does not display price (e.g. "See Details" or Dynamic Offer),
                # fetch the target DP page directly via Layer 2 curl_cffi!
                target_asin = target_card.get("data-asin", "").strip().upper() or asin
                if target_asin:
                    dp_url = f"https://www.{domain}/dp/{target_asin}"
                    try:
                        dp_html, dp_status = await self._layer_2_curl_cffi(dp_url, None)
                        if dp_html and not is_challenge_page(dp_html, dp_status):
                            from app.scraper.stores import get_parser_for_url
                            dp_parser = get_parser_for_url(dp_url)
                            if dp_parser:
                                dp_data = dp_parser.parse(dp_html, dp_url)
                                if dp_data and dp_data.price and dp_data.price > 0:
                                    dp_data.price_source = PAGE_DOM
                                    dp_data.identity_verified = bool(asin and target_asin == asin)
                                    return dp_data
                    except Exception as e:
                        logger.debug(f"Amazon DP fallback error: {e}")
                return None


            # Smart currency detection: check price text symbols FIRST (handles geo-redirects),
            # then fallback to domain inference. This correctly handles the case where
            # amazon.com returns ₹ prices because the user is in India.
            detected_curr = None

            # Step 1: Detect from price text symbols (most reliable)
            if "₹" in price_raw_text:
                detected_curr = "INR"
            elif "£" in price_raw_text:
                detected_curr = "GBP"
            elif "€" in price_raw_text:
                detected_curr = "EUR"
            elif "¥" in price_raw_text or "￥" in price_raw_text:
                detected_curr = "JPY"
            elif "$" in price_raw_text:
                # $ could be USD, CAD, AUD — use domain to disambiguate
                if "amazon.ca" in domain:
                    detected_curr = "CAD"
                elif "amazon.com.au" in domain:
                    detected_curr = "AUD"
                else:
                    detected_curr = "USD"

            # Step 2: Fallback to domain if no symbol found
            if not detected_curr:
                if "amazon.in" in domain:
                    detected_curr = "INR"
                elif "amazon.co.uk" in domain:
                    detected_curr = "GBP"
                elif any(d in domain for d in ["amazon.de", "amazon.fr", "amazon.es", "amazon.it"]):
                    detected_curr = "EUR"
                elif "amazon.co.jp" in domain:
                    detected_curr = "JPY"
                elif "amazon.ca" in domain:
                    detected_curr = "CAD"
                elif "amazon.com.au" in domain:
                    detected_curr = "AUD"
                else:
                    detected_curr = "USD"

            orig_price = parse_numeric_price(orig_price_el.get_text(strip=True)) if orig_price_el else None
            img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

            rating = None
            if rating_el:
                m_r = re.search(r"([\d.]+)\s+out of", rating_el.get_text(strip=True))
                if m_r:
                    try:
                        rating = float(m_r.group(1))
                    except ValueError:
                        pass

            review_count = None
            target_asin = target_card.get("data-asin", "").strip()
            card_is_requested_product = bool(asin and target_asin.upper() == asin)
            # Only rewrite the listing URL when the card IS the requested ASIN; a merely "similar" card must not
            # replace the tracked URL (the scheduler would keep re-scraping the wrong product forever).
            resolved_url = f"https://www.{domain}/dp/{target_asin}" if card_is_requested_product else None

            return ScrapedData(
                title=title,
                price=price,
                original_price=orig_price,
                currency=detected_curr,
                image_url=img_url,
                in_stock=True,
                rating=rating,
                review_count=review_count,
                image_candidates=[img_url] if img_url else [],
                resolved_url=resolved_url,
                price_source=SEARCH_CARD,
                identity_verified=card_is_requested_product,
            )

    # ── LAYER 3B: Universal Store Search Resolver ────────────────────────────
    async def _resolve_via_store_search(self, url: str, domain: str, parser: BaseStoreParser) -> Optional[ScrapedData]:
        """
        Queries the target store's own search page (which is far less WAF-protected
        than individual product detail pages) and parses the first matching product card.
        """
        from curl_cffi.requests import AsyncSession
        from app.services.currency import infer_currency_from_domain_or_text

        keywords = _extract_keywords_from_url(url)
        if not keywords or len(keywords) < 3:
            return None

        if "walmart.com" in domain:
            from app.scraper.search_scrapers import search_walmart_live
            from app.scraper.entity_matcher import is_exact_entity_match
            from rapidfuzz import fuzz
            try:
                wm_items = await search_walmart_live(keywords)
                for cand in wm_items:
                    cand_title = cand.get("title", "")
                    _, is_valid = is_exact_entity_match(keywords, cand_title)
                    score = fuzz.token_set_ratio(keywords.lower(), cand_title.lower())
                    if is_valid or score >= 55:
                        p = cand.get("price")
                        if p and p > 0:
                            return ScrapedData(
                                title=cand.get("title"),
                                price=p,
                                original_price=cand.get("original_price") or p,
                                currency=cand.get("currency", "USD"),
                                image_url=cand.get("image_url"),
                                in_stock=cand.get("in_stock", True),
                                image_candidates=[cand.get("image_url")] if cand.get("image_url") else [],
                                resolved_url=cand.get("url"),
                                store_domain="walmart.com",
                                resolution_layer="L3B_STORE_SEARCH"
                            )
            except Exception as e:
                logger.debug(f"Walmart search resolver error: {e}")

        search_template = STORE_SEARCH_ENDPOINTS.get(domain, "")
        if not search_template:
            return None

        # Clean query keywords: deduplicate tokens and isolate brand + core model tokens
        tokens = keywords.split()
        seen = set()
        clean_tokens = []
        for t in tokens:
            t_low = t.lower()
            if len(t_low) == 1 and t_low in {"b", "w", "c", "k", "s", "g", "r"}:
                continue
            if t_low not in seen:
                seen.add(t_low)
                clean_tokens.append(t)
        
        if clean_tokens:
            search_query = " ".join(clean_tokens[:4])
        else:
            search_query = keywords

        search_url = search_template.replace("{q}", urllib.parse.quote_plus(search_query))
        headers = {
            "User-Agent": random.choice(DESKTOP_USER_AGENTS),

            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }


        # Store-specific header/cookie overrides to prevent geo-redirects
        cookies = {}
        profile = CHROME_TARGET
        if "bestbuy.com" in domain:
            cookies["intl_splash"] = "false"
        elif "bhphotovideo.com" in domain:
            profile = "safari17_2_ios"
            headers["User-Agent"] = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
        elif any(uk in domain for uk in [".co.uk", "argos", "currys", "jdsports"]):
            headers["Accept-Language"] = "en-GB,en;q=0.9"

        async with AsyncSession(impersonate=profile) as s:
            resp = await get_with_retry(s, search_url, headers=headers, cookies=cookies, timeout=15, allow_redirects=True)
            if not resp.text or resp.status_code not in [200, 301, 302]:
                return None

            html = resp.text

            # If the search page returned clean HTML (no challenge), try:
            if not is_challenge_page(html, resp.status_code):
                soup = BeautifulSoup(html, "lxml")

                # Strategy A: Product Card-Scoped Match (Card-by-card Title + Price Extraction)
                card_selectors = [
                    "div.item-cell",          # Newegg search item
                    "div.item-container",     # Newegg item container
                    "div.goods-container",    # Newegg goods container
                    "li.slContainer",         # Best Buy main list
                    "li.product-list-item",   # Best Buy grid list
                    "div.shop-sku-list > div",# Best Buy shop list
                    "div[data-id]",           # Flipkart
                    "div[data-item-id]",      # Walmart
                    "li.s-item",              # eBay search item
                    "div.s-item__wrapper",    # eBay item wrapper
                    "div[data-selenium='miniProductPage']", # B&H Photo
                    "div[data-selenium='itemContainer']",   # B&H Photo
                    "div[class*='listItem_']",              # B&H Photo
                    "div[class*='productRow_']",            # B&H Photo
                    "div[class*='product_']",               # B&H Photo
                    ".grid-item",             # Adorama
                    ".item-details",          # Adorama
                    "div[data-sku]",          # Adorama
                    ".clsProductBox",         # Vijay Sales
                    "div[data-product-id]",   # Shopify
                    "div.product-card",       # Generic
                    "div.product-item",       # Generic
                    "li.product",             # WooCommerce
                ]

                from app.scraper.entity_matcher import is_exact_entity_match
                for c_sel in card_selectors:
                    cards = soup.select(c_sel)
                    if not cards:
                        continue
                    for card in cards[:10]:
                        title_el = card.select_one("span[data-selenium='miniProductPageName'], a[data-selenium='miniProductPageTitleLink'], span[data-automation-id='product-title'], a span.w_iUH7, a[data-test='product-title'], a.item-title, .item-info a.item-title, h3.product-title, a.product-list-item-link, a.sku-title, h4.sku-title a, h2 a, h2 span, .product-card__title, .item-title, a._1fQZEK, div._4rR01T, div.KzDlHZ, a.pIpigb, a.wByoh7, a.s1Q9rs, a[class*='nameLink'], a[data-selenium='miniProductPageProductNameLink']")
                        if not title_el:
                            continue
                        t_text = title_el.get_text(strip=True)
                        t_text = re.sub(r"^In\s+\d+\+?\s+people's\s+carts\s+", "", t_text, flags=re.I).strip()
                        if len(t_text) < 5:
                            continue

                        _, is_valid = is_exact_entity_match(keywords, t_text)
                        if not is_valid:
                            continue

                        price_num = None
                        price_raw = ""
                        orig_price_val = None

                        # Check B&H and multipart dollar + cent elements first
                        upped = card.select_one("[data-selenium='uppedDecimalPrice']")
                        if upped:
                            d_el = upped.select_one("[data-selenium='uppedDecimalPriceFirst']")
                            c_el = upped.select_one("[data-selenium='uppedDecimalPriceSecond']")
                            if d_el and c_el:
                                try:
                                    price_num = float(d_el.get_text(strip=True).replace("$", "").replace(",", "") + "." + c_el.get_text(strip=True))
                                    price_raw = str(price_num)
                                except Exception:
                                    logger.debug("cascade._resolve_via_store_search: ignored error", exc_info=True)

                        if not price_num:
                            p_el = card.select_one("span[data-selenium='uppedDecimalPriceString'], span[data-selenium='price'], span.price_1Cpn_, div[data-testid='unified-global-product-price'], [data-testid='ugpp-main-price'], div[data-automation-id='product-price'] span, span[data-test='current-price'], span[data-test='product-price'], li.price-current, div.price-current, .priceView-customer-price span[aria-hidden='true'], div.priceView-hero-price span[aria-hidden='true'], [data-testid='customer-price'] span, span.a-price:not(.a-text-price) span.a-offscreen, div.Nx9bqj, div._30jeq3, span[itemprop='price'], [class*='pricesContainer'], [class*='sizePrice1'], span[data-selenium='pricingPrice'], .product-price")
                            if p_el:
                                price_raw = p_el.get_text(strip=True)
                                price_num = parse_numeric_price(price_raw)


                        # Check for strike-through original price
                        del_el = card.select_one("[data-selenium='strikethroughPrice'], .price-was, del, .pricing-price__regular")
                        if del_el:
                            orig_price_val = parse_numeric_price(del_el.get_text(strip=True))

                        if not price_num or price_num < 1:
                            card_text = card.get_text(separator=" ", strip=True)
                            p_candidates = []
                            for p_str in re.findall(r'[₹$£€]\s*[\d,]+(?:\.\d{1,2})?', card_text):
                                if re.search(re.escape(p_str) + r'\s*(?:/\s*mo|a\s+month|per\s+month)', card_text, re.IGNORECASE):
                                    continue
                                val = parse_numeric_price(p_str)
                                if val and val > 0 and val not in p_candidates:
                                    p_candidates.append(val)
                            if p_candidates:
                                price_num = p_candidates[0]
                                if price_num < 15 and len(p_candidates) > 1 and max(p_candidates) > 20:
                                    price_num = max(p_candidates)


                        if price_num and price_num > 0:
                            img_el = card.select_one("img.product-image, img.primary-image, img[data-track='Product-Image'], img.s-image, img")
                            img_url = upgrade_cdn_image_url(img_el.get("src") or img_el.get("data-src", "")) if img_el else None
                            curr = infer_currency_from_domain_or_text(domain, price_raw or card.get_text())
                            
                            a_link = card.select_one("a[href]")
                            res_url = None
                            if a_link and a_link.get("href"):
                                href = a_link["href"]
                                res_url = f"https://www.{domain}{href}" if href.startswith("/") else href

                            return ScrapedData(
                                title=t_text,
                                price=price_num,
                                original_price=orig_price_val,
                                currency=curr,
                                image_url=img_url,
                                in_stock=True,
                                image_candidates=[img_url] if img_url else [],
                                resolved_url=res_url
                            )


                # Strategy B: Parse JSON-LD from search results page
                json_ld_data = self._extract_first_product_json_ld(soup)
                if json_ld_data:
                    return json_ld_data

                # Strategy C: Try __NEXT_DATA__ for Next.js stores
                next_data = self._extract_next_data_product(html, domain)
                if next_data:
                    return next_data

                # Strategy D: Product Card Text Parsing (for Flipkart and stores with
                # frequently-changing CSS class names but stable card structures)
                product_card_data = self._parse_product_cards_by_text(soup, domain, keywords)
                if product_card_data:
                    return product_card_data

                # Strategy E: Fall back to the generic BaseStoreParser on the full search page HTML
                data = parser.parse(html, search_url)
                if data and data.price and data.price > 0:
                    # If title is generic (contains "search results"), try to improve it
                    if data.title and ("search result" in data.title.lower() or len(data.title) < 15):
                        better_title = self._extract_best_title_from_search(soup, keywords)
                        if better_title:
                            data.title = better_title
                    
                    # Validate parser title against target keywords
                    from app.scraper.entity_matcher import is_exact_entity_match
                    _, is_valid = is_exact_entity_match(keywords, data.title or "")
                    if is_valid:
                        return data

        return None

    def _parse_product_cards_by_text(self, soup: BeautifulSoup, domain: str, keywords: str = "") -> Optional[ScrapedData]:
        """
        Parses product cards by analyzing their text content and enforcing
        card-by-card exact entity match against target keywords.
        """
        from app.services.currency import infer_currency_from_domain_or_text
        from app.scraper.entity_matcher import is_exact_entity_match

        # Try multiple card container selectors
        card_selectors = [
            "li.slContainer",         # Best Buy main list
            "li.product-list-item",   # Best Buy grid list
            "div[data-id]",           # Flipkart, many modern SPAs
            "li[data-id]",            # eBay, some stores
            "div[data-product-id]",   # Shopify stores
            "div[data-item-id]",      # Walmart (when not challenged)
        ]

        for card_sel in card_selectors:
            cards = soup.select(card_sel)
            if not cards:
                continue

            for card in cards[:8]:  # Check first 8 cards
                text = card.get_text(separator=" ", strip=True)
                if len(text) < 20:
                    continue

                # Filter out /mo financing numbers and extract valid purchase prices
                valid_prices = []
                # First check structured price elements inside card
                el_p = card.select_one(".priceView-customer-price span, [data-testid='customer-price'] span, .product-price, span.a-price span.a-offscreen")
                if el_p:
                    p_num = parse_numeric_price(el_p.get_text(strip=True))
                    if p_num and p_num > 0:
                        valid_prices.append(p_num)

                for p_str in re.findall(r'[₹$£€]\s*[\d,]+(?:\.\d{1,2})?', text):
                    # Check if this price is followed by financing keywords in the text
                    if re.search(re.escape(p_str) + r'\s*(?:/\s*mo|a\s+month|per\s+month)', text, re.IGNORECASE):
                        continue
                    num_val = parse_numeric_price(p_str)
                    if num_val and num_val > 0 and num_val not in valid_prices:
                        valid_prices.append(num_val)

                if not valid_prices:
                    continue

                price_val = valid_prices[0]
                # If chosen price is sub-15 and there's a higher price in the card, pick the higher price
                if price_val < 15 and len(valid_prices) > 1 and max(valid_prices) > 20:
                    price_val = max(valid_prices)

                orig_price = valid_prices[1] if len(valid_prices) > 1 and valid_prices[1] > price_val else None

                # Extract title
                title_el = card.select_one("h3.product-title, a.product-list-item-link, a.sku-title, h4.sku-title a, h2 a, h2 span")
                if title_el:
                    title_text = title_el.get_text(strip=True)
                else:
                    price_symbol_pos = re.search(r'[₹$£€]', text)
                    title_text = text[:price_symbol_pos.start()].strip() if price_symbol_pos else ""

                if title_text:
                    title_text = re.sub(r'\s*\d\.\d\(\d+\)\s*$', '', title_text)
                    title_text = re.sub(r'\.{3,}$', '', title_text).strip()

                if not title_text or len(title_text) < 5:
                    links = card.select("a[href]")
                    for link in links:
                        link_text = link.get_text(strip=True)
                        if len(link_text) > 10:
                            title_text = link_text
                            break

                if not title_text or len(title_text) < 5:
                    continue

                # Enforce card-by-card strict entity validation (Rejects Series S when searching Series X!)
                if keywords:
                    _, is_valid = is_exact_entity_match(keywords, title_text)
                    if not is_valid:
                        continue

                # Extract image
                img_el = card.select_one("img[src*='http'], img[data-src*='http']")
                img_url = None
                if img_el:
                    img_url = img_el.get("src") or img_el.get("data-src")
                    if img_url:
                        img_url = upgrade_cdn_image_url(img_url)

                curr = infer_currency_from_domain_or_text(domain, text)
                return ScrapedData(
                    title=title_text,
                    price=price_val,
                    original_price=orig_price,
                    currency=curr,
                    image_url=img_url,
                    in_stock=True,
                    image_candidates=[img_url] if img_url else [],
                )

        return None

    def _extract_best_title_from_search(self, soup: BeautifulSoup, keywords: str) -> Optional[str]:
        """Extract a meaningful product title from a search results page."""
        # Look for heading or product title elements
        for sel in ["h4 a", "h3 a", ".sku-title a", ".product-title a", "[data-testid='product-title']"]:
            el = soup.select_one(sel)
            if el:
                text = el.get_text(strip=True)
                if len(text) > 10:
                    return text
        return None

    # ── LAYER 3C: Meta-Search Price Extractor (DDG + Bing fallback) ────────────
    def _extract_first_product_json_ld(self, soup: BeautifulSoup, html: str = "", domain: str = "") -> Optional[ScrapedData]:
        """Extracts the first valid Product schema from JSON-LD on any page."""
        scripts = soup.find_all("script", type="application/ld+json")
        for script in scripts:
            if not script.string:
                continue
            try:
                content = json.loads(script.string.strip())
                items = content if isinstance(content, list) else [content]
                for item in items:
                    if isinstance(item, dict):
                        nodes = [item]
                        if "@graph" in item and isinstance(item["@graph"], list):
                            nodes = item["@graph"]
                        for node in nodes:
                            if not isinstance(node, dict):
                                continue
                            ntype = node.get("@type", "")
                            if "Product" not in str(ntype):
                                continue
                            title = node.get("name")
                            offers = node.get("offers")
                            price_val = None
                            curr = "USD"
                            in_stock = True
                            orig_price = None
                            if offers:
                                off_list = offers if isinstance(offers, list) else [offers]
                                for off in off_list:
                                    if isinstance(off, dict):
                                        p = parse_numeric_price(off.get("price") or off.get("lowPrice"))
                                        if p:
                                            price_val = p
                                        if off.get("priceCurrency"):
                                            curr = str(off["priceCurrency"]).upper()
                                        avail = str(off.get("availability", "")).lower()
                                        if avail and ("instock" in avail or "in_stock" in avail):
                                            in_stock = True
                                        elif avail and ("outofstock" in avail or "soldout" in avail):
                                            in_stock = False

                                        pspec = off.get("priceSpecification")
                                        if not price_val and isinstance(pspec, dict):
                                            p_sub = parse_numeric_price(pspec.get("price"))
                                            if p_sub:
                                                price_val = p_sub
                                        vat_inc = off.get("valueAddedTaxIncluded")
                                        if vat_inc is None and isinstance(pspec, dict):
                                            vat_inc = pspec.get("valueAddedTaxIncluded")
                                        elif vat_inc is None and isinstance(pspec, list):
                                            for ps in pspec:
                                                if isinstance(ps, dict) and "valueAddedTaxIncluded" in ps:
                                                    vat_inc = ps.get("valueAddedTaxIncluded")
                                                    break
                                        if (vat_inc is False or str(vat_inc).lower() == "false") and price_val:
                                            from app.scraper.vat_resolver import resolve_gross_price
                                            gross_p = resolve_gross_price(price_val, html or str(soup), domain, curr)
                                            if gross_p and gross_p > price_val:
                                                price_val = gross_p
                                        if isinstance(pspec, dict):
                                            orig = parse_numeric_price(pspec.get("maxPrice") or pspec.get("originalPrice") or pspec.get("price"))
                                            if orig and price_val and orig > price_val:
                                                orig_price = orig
                                        elif isinstance(pspec, list):
                                            for ps in pspec:
                                                if isinstance(ps, dict):
                                                    orig = parse_numeric_price(ps.get("price") or ps.get("maxPrice"))
                                                    if orig and price_val and orig > price_val:
                                                        orig_price = orig
                                                        break
                                        break

                            if not orig_price and "description" in node and price_val:
                                m_desc = re.search(r'(?:Rs\.?|MSRP:?\s*[\$₹€£]?|List Price:?\s*[\$₹€£]?)\s*([\d.,]+)', str(node["description"]), re.I)
                                if m_desc:
                                    orig = parse_numeric_price(m_desc.group(1))
                                    if orig and orig > price_val:
                                        orig_price = orig

                            img = node.get("image")
                            img_url = None
                            if isinstance(img, list) and img:
                                img_url = str(img[0])
                            elif isinstance(img, dict) and "url" in img:
                                img_url = str(img["url"])
                            elif isinstance(img, str):
                                img_url = img

                            if title and price_val and price_val > 0:
                                return ScrapedData(
                                    title=str(title),
                                    price=price_val,
                                    original_price=orig_price,
                                    currency=curr,
                                    image_url=img_url,
                                    in_stock=in_stock,
                                    image_candidates=[img_url] if img_url else [],
                                )
            except Exception:
                continue
        return None

    # ── Helper: Extract product from Next.js, Nuxt, Remix, and RSC Embedded State ──
    def _extract_next_data_product(self, html: str, domain: str) -> Optional[ScrapedData]:
        """Extracts product data from __NEXT_DATA__, RSC self.__next_f, Nuxt, and Remix state."""
        from app.services.currency import infer_currency_from_domain_or_text

        json_blobs = []
        
        # 1. Next.js __NEXT_DATA__
        m = re.search(r'<script\s+id="__NEXT_DATA__"\s+type="application/json">(.*?)</script>', html, re.DOTALL)
        if m:
            try:
                json_blobs.append(json.loads(m.group(1)))
            except Exception:
                pass

        # 2. Next.js App Router RSC streaming chunks (self.__next_f.push)
        for rsc_match in re.finditer(r'self\.__next_f\.push\(\[1,\s*"([^"]+)"\]\)', html):
            raw_chunk = rsc_match.group(1)
            # Unescape stringified JSON inside chunk
            try:
                unescaped = raw_chunk.encode("utf-8").decode("unicode_escape")
                # Look for JSON product structures
                for sub_json in re.finditer(r'\{[^{}]*"(?:price|currentPrice|salePrice|product)"[^{}]*\}', unescaped):
                    try:
                        json_blobs.append(json.loads(sub_json.group(0)))
                    except Exception:
                        pass
            except Exception:
                pass

        # 3. Nuxt state or Remix context
        nuxt_m = re.search(r'window\.__NUXT__\s*=\s*(\{.*?\});', html, re.DOTALL)
        if nuxt_m:
            try:
                json_blobs.append(json.loads(nuxt_m.group(1)))
            except Exception:
                pass

        if not json_blobs:
            return None

        def find_product(obj, depth=0):
            if depth > 10 or not isinstance(obj, (dict, list)):
                return None
            if isinstance(obj, list):
                for item in obj[:25]:
                    result = find_product(item, depth + 1)
                    if result:
                        return result
                return None

            # Keys that suggest a product title/name
            title = (
                obj.get("title") or obj.get("name") or obj.get("productTitle")
                or obj.get("productName") or obj.get("headline") or obj.get("displayName")
            )
            
            # Keys that suggest price
            price_cand = (
                obj.get("currentPrice") or obj.get("salePrice") or obj.get("price")
                or obj.get("offerPrice") or obj.get("unitPrice") or obj.get("priceValue")
                or obj.get("finalPrice") or obj.get("fullPrice") or obj.get("regularPrice")
                or obj.get("listPrice")
            )
            if isinstance(price_cand, dict):
                price_cand = price_cand.get("value") or price_cand.get("amount") or price_cand.get("raw")

            if title and price_cand is not None:
                price = parse_numeric_price(price_cand)
                if price and price > 0:
                    orig_cand = (
                        obj.get("fullPrice") or obj.get("regularPrice") or obj.get("listPrice")
                        or obj.get("originalPrice") or obj.get("msrp") or obj.get("wasPrice")
                        or obj.get("compareAtPrice")
                    )
                    if isinstance(orig_cand, dict):
                        orig_cand = orig_cand.get("value") or orig_cand.get("amount")
                    orig = parse_numeric_price(orig_cand) if orig_cand else price

                    img_cand = (
                        obj.get("imageUrl") or obj.get("image") or obj.get("portraitURL")
                        or obj.get("squarishURL") or obj.get("primaryImage") or obj.get("mainImage")
                    )
                    if isinstance(img_cand, list) and img_cand:
                        img_cand = img_cand[0]
                    if isinstance(img_cand, dict):
                        img_cand = img_cand.get("url") or img_cand.get("src")
                    img_str = str(img_cand) if img_cand else None

                    in_stock = True
                    stock_cand = obj.get("inStock") or obj.get("available") or obj.get("isAvailable")
                    if stock_cand is not None and not stock_cand:
                        in_stock = False

                    curr = (
                        obj.get("currency") or obj.get("currencyCode") or obj.get("priceCurrency")
                        or infer_currency_from_domain_or_text(domain, str(title))
                    )

                    return ScrapedData(
                        title=str(title).strip(),
                        price=price,
                        original_price=orig,
                        currency=str(curr).upper(),
                        image_url=img_str,
                        in_stock=in_stock,
                        image_candidates=[img_str] if img_str else [],
                        price_source="PAGE_STRUCTURED",
                    )

            for v in obj.values():
                if isinstance(v, (dict, list)):
                    result = find_product(v, depth + 1)
                    if result:
                        return result
            return None

        def _spelled_on_page(amount: float) -> bool:
            """The price must be written in the page itself (a plain or grouped amount). Embedded app state holds other markets' prices and minor units (cents): the first
            product-looking object in it is never trusted on its own."""
            forms = {f"{amount:,.2f}", f"{amount:,.0f}", f"{amount:.2f}", f"{amount:.0f}", f"{amount:,.2f}".replace(",", " "), f"{amount:,.0f}".replace(",", " ")}
            if amount != int(amount):
                forms.discard(f"{amount:,.0f}")
                forms.discard(f"{amount:.0f}")
                forms.discard(f"{amount:,.0f}".replace(",", " "))
            shown = re.sub(r"<script.*?</script>|<style.*?</style>|<noscript.*?</noscript>", " ", html, flags=re.S | re.I)      # the embedded state itself is not "the page showing it"
            return any(re.search(r"(?<![\d.,])" + re.escape(f) + r"(?![\d])", shown) for f in forms)

        for blob in json_blobs:
            res = find_product(blob)
            if res:
                if not _spelled_on_page(res.price):
                    return None
                res.winning_selector = "embedded-state"      # never taken as proof of stock (`stock_inference.assume_in_stock`)
                return res
        return None

    def _parse_rendered_dom_for_price(self, soup: BeautifulSoup, domain: str) -> Optional[ScrapedData]:
        """Extracts title and price from rendered browser DOM elements."""
        from app.services.currency import infer_currency_from_domain_or_text

        # 1. Extract title
        # In priority order: one comma-joined select_one() returns whichever matches FIRST IN THE DOCUMENT, and the <title> tag sits before every <h1>.
        title_el = next((el for el in (soup.select_one(sel) for sel in (
            "h1", "[data-test='product-title']", "[data-at='product_name']", "h1.product-title", "h1[data-selenium='productTitle']",
            ".x-item-title__mainTitle span", ".sku-title", "meta[property='og:title']", "title")) if el is not None), None)
        title_text = ""
        if title_el:
            # the words of a heading may sit in separate elements ("<span>Masonite </span><span>6 ft. Patio Door</span>"): join them with a space
            title_text = title_el.get("content") if title_el.name == "meta" else " ".join(title_el.get_text(" ", strip=True).split())
        
        # Clean generic title artifacts
        title_text = re.sub(r'(\s*-\s*|\s*\|\s*)(?:Target|Sephora|IKEA|Sam\'s Club|Costco|Home Depot|REI|Micro Center|Newegg|GameStop|Best Buy|Walmart).*$', '', title_text, flags=re.I).strip()
        if not title_text or len(title_text) < 4:
            og_t = soup.select_one("meta[property='og:title'], meta[name='twitter:title']")
            if og_t and og_t.get("content"):
                title_text = og_t["content"].strip()
                title_text = re.sub(r'(\s*-\s*|\s*\|\s*)(?:Target|Sephora|IKEA|Sam\'s Club|Costco|Home Depot|REI|Micro Center|Newegg|GameStop|Best Buy|Walmart).*$', '', title_text, flags=re.I).strip()

        if not title_text or len(title_text) < 4:
            return None

        # 2. Extract price
        # Check high-confidence metadata tags first
        meta_price_tag = soup.select_one(
            "meta[property='product:price:amount'], meta[property='og:price:amount'], "
            "meta[itemprop='price'], meta[name='price'], meta[property='product:price']"
        )
        if meta_price_tag and meta_price_tag.get("content"):
            m_val = parse_numeric_price(meta_price_tag["content"])
            if m_val and m_val > 0:
                price_val = m_val
                price_text = str(m_val)

        price_sels = [
            ".price-component__price",
            ".buy-box__price",
            ".price-component",
            ".price-map-wrapper",
            "[data-testid*='price' i]",
            "[data-testid*='Price' i]",
            "[data-test*='price' i]",
            "[data-qa*='price' i]",
            "[data-cy*='price' i]",
            "[data-automation*='price' i]",
            "[class*='price__current' i]",
            "[class*='sale-price' i]",
            "[class*='pdp-price' i]",
            "[data-test-id='PricingFull-leadPrice']",       # Wayfair: the buy box's own price (ad tiles above it carry PriceDisplay too)
            "[data-test='product-price']",
            "div[data-test='@web/Price/PriceFull'] span",
            "[data-test='current-price']",
            "div.css-1d0jf8e",
            "span.css-111z9ua",
            "span.css-1yjfidh",
            "div.ProductDescription__discount",
            "h3.ProductDescription__boldText",
            "span[class*='_16fu6t1']",
            "[data-hb-id='Price']",
            "span.Price-characteristic",
            "[data-test='product-price']",
            "[data-test='current-price']",
            "span[data-at='price']",
            "div[data-comp*='Price']",
            ".pip-price__sr-text",
            ".pip-temp-price__sr-text",
            ".pip-price__integer",
            "[data-selenium='pricingPrice']",
            "[data-selenium='uppedDecimalPriceString']",
            ".price-format__large",
            "[data-component='UnitPrice']",
            ".price-current",
            ".actual-price",
            ".price-total",
            ".price-value",
            "#product-price",
            ".your-price", ".pricing strong", ".item-price",
            ".x-price-primary span.ux-textspans", ".s-item__price",
            ".clsPriceSection span.amount", ".vjs-price", ".pr-price",
            "span[itemprop='price']", "div[data-testid='product-price'] span",
            "[data-cy='product-detail-price']", "[data-test='price-and-cta']",   # Oura (Next.js), Google Store
            ".product-price", "span.price", ".current-price"
        ]

        price_val = None
        price_text = ""
        from app.scraper.price_sanitizer import UniversalPriceSanitizer as _Sanitizer
        for sel in price_sels:
            # select() not select_one(): the first match may be another product's price (carousel, recommendation, upsell)
            for el in soup.select(sel):
                if _Sanitizer.is_disqualified_node(el):
                    continue
                spaced = _Sanitizer.extract_element_price_text(el)
                num = parse_numeric_price(spaced)
                if num and num > 0:
                    price_val = num
                    price_text = spaced
                    break
            if price_val:
                break

        # Check stock status: out-of-stock wording counts only where a shopper can see it and nothing on the page can be added to a cart
        # (hidden "notify me" templates and other variants' swatches carry those phrases on in-stock pages; see stock_signals).
        in_stock = True
        if page_says_unavailable(soup, [
            "currently unavailable",
            "out of stock",
            "sold out",
            "temporarily out of stock",
            "item is out of stock",
            "we don't know when or if this item will be back in stock",
        ]):
            in_stock = False

        # "Cannot be shipped to your selected delivery location" / "no featured offers available" describe the place the request came from, not stock:
        # recorded as ships_to_location (scraper/ship_signals.py) and stock stays unknown unless the same block also says the item is unavailable.
        from app.scraper.ship_signals import location_notice_state, location_used_from_soup
        _ships_to, _no_offer = location_notice_state(soup)
        _oos_el = soup.select_one("[data-testid='out-of-stock'], .out-of-stock, #outOfStock, #outOfStock_feature_div, [id*='outOfStock']")
        if _oos_el is not None and (_ships_to is False or _no_offer) and not re.search(
                r"currently unavailable|out of stock|back in stock|sold out", _oos_el.get_text(" ", strip=True), re.I):
            _oos_el = None
        if _oos_el is not None:
            in_stock = False

        # Disallow returning pure guessing: if no anchored price selector matched and the item is in_stock, return None
        if not price_val and in_stock:
            if _ships_to is False and (title_text or "").strip():
                # Nothing is priced here, but the page said where it was rendered for and that it cannot deliver there: that is the only fact kept (stock unknown).
                return ScrapedData(title=title_text, price=None, currency=infer_currency_from_domain_or_text(domain, title_text or ""), ships_to_location=False,
                                   location_used=location_used_from_soup(soup))
            return None

        # 3. Extract Image
        from app.services.image_resolver import upgrade_cdn_image_url, is_valid_product_image_url
        img_candidates = []

        # Check meta tags
        for og_sel in ["meta[property='og:image']", "meta[name='twitter:image']", "link[rel='image_src']"]:
            meta_tag = soup.select_one(og_sel)
            if meta_tag and meta_tag.get("content"):
                cand = upgrade_cdn_image_url(meta_tag["content"])
                if is_valid_product_image_url(cand) and cand not in img_candidates:
                    img_candidates.append(cand)

        # Check DOM img tags
        for img_sel in ["img.mainSlide_img", "img.product-view-img-original", "div.swiper-slide-active img", "img[class*='product-view']", "img.product-image", "img[data-selenium*='Image']", "img.main-image", "img[itemprop='image']", ".x-item-image img", "#main-image"]:
            for img_tag in soup.select(img_sel)[:5]:
                raw_src = img_tag.get("src") or img_tag.get("data-src") or img_tag.get("data-zoom-image") or ""
                if raw_src and raw_src.startswith("http"):
                    cand = upgrade_cdn_image_url(raw_src)
                    if is_valid_product_image_url(cand) and cand not in img_candidates:
                        img_candidates.append(cand)

        img_url = img_candidates[0] if img_candidates else None

        # The symbol printed next to the price is the page's own statement of the currency ("£12.00" on a .com store); the title is only a weak hint.
        curr = infer_currency_from_domain_or_text(domain, f"{price_text} {title_text}")
        return ScrapedData(
            title=title_text,
            price=price_val,
            currency=curr,
            in_stock=in_stock,
            image_url=img_url,
            image_candidates=img_candidates,
            ships_to_location=False if _ships_to is False else None,
            location_used=location_used_from_soup(soup) if (_ships_to is False or _no_offer) else None,
        )


    async def _layer_4_camoufox(self, url: str, proxy: Optional[str]) -> Optional[str]:
        """
        Executes headless Firefox via Camoufox (C++ engine-level stealth).
        Bypasses JavaScript Object.defineProperty tampering detectors, Turnstile challenges,
        Kasada x-kpsdk PoW tokens, and PerimeterX behavioral probes.
        """
        try:
            from camoufox.async_api import AsyncCamoufox
            proxy_dict = {"server": proxy} if proxy else None
            
            async with AsyncCamoufox(
                headless=True,
                humanize=True,
                os="windows",
                proxy=proxy_dict
            ) as browser:
                page = await browser.new_page()
                from urllib.parse import urlparse
                domain_netloc = urlparse(url).netloc.lower().removeprefix("www.")
                site = ".".join(domain_netloc.split(".")[-2:])
                pending: list = []

                def _on_response(response):
                    # The page's own JSON calls (same site) carry the product data a JavaScript storefront renders from. They are kept
                    # only as corroboration material (scraper/corroboration.py), never as a price source of their own.
                    try:
                        host = urlparse(response.url).netloc.lower()
                        ctype = (response.headers or {}).get("content-type", "")
                        if len(pending) < 15 and "json" in ctype and (host == site or host.endswith("." + site)):
                            pending.append((response.url, asyncio.ensure_future(response.text())))
                    except Exception:
                        logger.debug("cascade._on_response: ignored error", exc_info=True)

                page.on("response", _on_response)
                await page.goto(url, timeout=35000)

                # Solve challenges / CAPTCHAs if detected on the page
                if settings.ENABLE_CAPTCHA_SOLVING:
                    try:
                        from app.scraper.solvers.captcha_manager import captcha_manager
                        await captcha_manager.solve_page(page, timeout_seconds=15.0)
                    except Exception as solver_err:
                        logger.debug(f"[L4A: Camoufox] CAPTCHA solving attempt error: {solver_err}")
                try:
                    # JavaScript storefronts fetch the price after load: wait for the network to settle (bounded), then a short render pause
                    await page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    logger.debug("cascade._layer_4_camoufox: ignored error", exc_info=True)
                await asyncio.sleep(2.0)
                content = await page.content()
                if redirect_is_suspicious(url, str(page.url or "")):
                    logger.info(f"[L4A] {url[:120]} ended on {str(page.url)[:120]}: the store redirected away from the product page")
                    return None
                pairs = []
                for call_url, fut in pending:
                    try:
                        body = await asyncio.wait_for(fut, 3)
                        if body and len(body) < 400_000:
                            pairs.append((call_url, body))
                    except Exception:
                        logger.debug("cascade._layer_4_camoufox: ignored error", exc_info=True)
                if pairs and content:
                    content += api_miner.embed(pairs)
                # NOTE: when the product page shows no price this layer used to navigate to the store's SEARCH page and return that HTML
                # as the product page, so extraction read the first search hit. It now returns the product page only.

                try:
                    cookies_list = await browser.cookies()
                    if cookies_list:
                        c_dict = {c["name"]: c["value"] for c in cookies_list if "name" in c and "value" in c}
                        session_manager.store_cookies(domain_netloc, c_dict)
                except Exception:
                    logger.debug("cascade._layer_4_camoufox: ignored error", exc_info=True)
                return content
        except Exception as e:
            err_str = str(e).lower()
            if proxy and any(p_err in err_str for p_err in ["proxy", "net_reset", "connection_refused", "10061"]):
                logger.warning(f"[L4A] Proxy {proxy} failed ({e}); immediately retrying Camoufox directly...")
                proxy_manager.report_failure(proxy)
                return await self._layer_4_camoufox(url, None)
            _log_layer_error("L4A", f"Camoufox launch/run for {url}", e)
            return None


    async def _layer_4_playwright(self, url: str, proxy: Optional[str]) -> Optional[str]:
        """
        Secondary browser tier: Playwright Stealth Chromium with PerimeterX
        deep hardware fingerprint cloaking, Botasaurus persistent profile dirs,
        and human mouse simulation.
        """
        # patchright (stealth-patched drop-in, same API) when installed, stock Playwright otherwise. patchright needs an explicit Chromium path.
        if browser_setup.patchright_available():
            from patchright.async_api import async_playwright
            chromium_path = browser_setup.chromium_executable()
        else:
            from playwright.async_api import async_playwright
            chromium_path = browser_setup.playwright_executable_path()
        from app.scraper.pacer import PERIMETERX_STEALTH_INIT_SCRIPT, simulate_human_mouse_movement, simulate_human_scroll, wait_for_interstitial_and_transition
        from app.scraper.nopecha_solver import nopecha_solver
        from urllib.parse import urlparse

        try:
            async with _BROWSER_PROCESS_LOCK:
                async with autoscaled_pool:
                    domain_netloc = urlparse(url).netloc.lower().removeprefix("www.")
                    profile_dir = browser_profile_storage.get_profile_dir(domain_netloc)
                    async with async_playwright() as p:
                        launch_args = [
                            "--disable-blink-features=AutomationControlled",
                            "--no-sandbox",
                            "--disable-dev-shm-usage",
                            "--disable-infobars",
                        ] + nopecha_solver.get_playwright_extension_args()

                        proxy_dict = {"server": proxy} if proxy else None
                        remote_browser = None
                        context = None
                        try:
                            if settings.REMOTE_BROWSER_WS_URL:
                                remote_browser = await p.chromium.connect_over_cdp(settings.REMOTE_BROWSER_WS_URL)
                                context = await remote_browser.new_context(
                                    user_agent=random.choice(DESKTOP_USER_AGENTS),
                                    viewport={"width": 1920, "height": 1080},
                                    locale="en-US",
                                    timezone_id="America/New_York",
                                )
                            else:
                                context = await p.chromium.launch_persistent_context(
                                    user_data_dir=profile_dir,
                                    executable_path=chromium_path,   # None = the engine's own build; else a compatible installed Chromium
                                    headless=True,
                                    args=launch_args,
                                    proxy=proxy_dict,
                                    user_agent=random.choice(DESKTOP_USER_AGENTS),
                                    viewport={"width": 1920, "height": 1080},
                                    locale="en-US",
                                    timezone_id="America/New_York",
                                )
                            page = context.pages[0] if context.pages else await context.new_page()

                            await ad_blocker.attach_to_playwright_page(page)
                            from app.scraper.browser_pool import BrowserPoolManager
                            await BrowserPoolManager.configure_page_optimizations(page, block_media=True)
                            await page.add_init_script(PERIMETERX_STEALTH_INIT_SCRIPT)

                            kasada_unlocked = asyncio.Event()

                            def on_resp(resp):
                                if any(ep in resp.url for ep in ["/tl", "/cd", "/kpsdk"]) and resp.status == 200:
                                    kasada_unlocked.set()

                            page.on("response", on_resp)

                            if akamai_sensor.is_akamai_protected(domain_netloc):
                                await akamai_sensor.attach_akamai_listener(page, domain_netloc)

                            await page.goto(url, wait_until="domcontentloaded", timeout=25000)

                            # CAPTCHA / challenge solving is ON (owner decision: automated CAPTCHA solving and bot evasion are explicitly allowed and enabled)
                            if settings.ENABLE_CAPTCHA_SOLVING:
                                from app.scraper.solvers.captcha_manager import captcha_manager
                                try:
                                    await captcha_manager.solve_page(page, timeout_seconds=15.0)
                                except Exception as solver_err:
                                    logger.debug(f"[L4B: Playwright] CAPTCHA solving attempt error: {solver_err}")

                                if "newegg.com" in domain_netloc:
                                    await newegg_solver.solve_perimeterx_challenge(page)

                            await wait_for_interstitial_and_transition(
                                page,
                                domain_netloc,
                                max_wait_seconds=20.0,
                            )
                            await simulate_human_mouse_movement(page, steps=18)
                            await simulate_human_scroll(page)
                            await asyncio.sleep(random.uniform(1.2, 2.0))

                            content = await page.content()
                            if redirect_is_suspicious(url, str(page.url or "")):
                                logger.info(f"[L4B] {url[:120]} ended on {str(page.url)[:120]}: the store redirected away from the product page")
                                return None

                            try:
                                cookies_list = await context.cookies()
                                if cookies_list:
                                    c_dict = {
                                        c["name"]: c["value"]
                                        for c in cookies_list
                                        if "name" in c and "value" in c
                                    }
                                    session_manager.store_cookies(domain_netloc, c_dict)
                            except Exception as cookie_error:
                                logger.warning(
                                    "[Playwright Cookie Sync Error] %s: %s",
                                    url,
                                    cookie_error,
                                )

                            return content
                        finally:
                            if context is not None:
                                try:
                                    await context.close()
                                except Exception as context_error:
                                    logger.warning(
                                        "[Playwright Context Cleanup Error] %s: %s",
                                        url,
                                        context_error,
                                    )
                            if remote_browser is not None:
                                try:
                                    await remote_browser.close()
                                except Exception as browser_error:
                                    logger.warning(
                                        "[Playwright Browser Cleanup Error] %s: %s",
                                        url,
                                        browser_error,
                                    )

        except Exception as e:
            err_str = str(e).lower()
            if proxy and any(p_err in err_str for p_err in ["proxy", "net_reset", "connection_refused", "10061"]):
                logger.warning(f"[L4B] Proxy {proxy} failed ({e}); immediately retrying Playwright directly...")
                proxy_manager.report_failure(proxy)
                return await self._layer_4_playwright(url, None)
            _log_layer_error("L4B", f"Chromium launch/run for {url}", e)
            return None

    async def _layer_4_zendriver(self, url: str, proxy: Optional[str]) -> Optional[str]:
        """
        Third browser tier: zendriver, an undetected Chromium driven straight over CDP (no webdriver, no Playwright injection).
        It reuses an installed Chromium and keeps a per-domain profile, then waits (bounded) for an automatic JavaScript challenge to resolve.
        """
        import zendriver as zd
        from urllib.parse import urlparse

        domain_netloc = urlparse(url).netloc.lower().removeprefix("www.")
        profile_dir = os.path.join(browser_profile_storage.get_profile_dir(domain_netloc), "zendriver")
        try:
            async with _BROWSER_PROCESS_LOCK:
                async with autoscaled_pool:
                    args = [f"--proxy-server={proxy}"] if proxy else []
                    headed = browser_setup.headed_ready(settings.BROWSER_HEADED)
                    if headed:
                        args += ["--window-size=1280,900", "--window-position=-2400,-2400"]   # a real window, parked off-screen

                    async def _start(sandbox: bool):
                        return await zd.start(
                            browser_executable_path=browser_setup.real_chrome_executable() if headed else browser_setup.chromium_executable(),
                            user_data_dir=profile_dir,
                            headless=not headed,
                            sandbox=sandbox,
                            browser_args=args,
                        )

                    # Chromium's sandbox needs kernel features that containers, CI runners and root sessions often lack (the launch then fails).
                    # Try it first; if it does not start, run once without it, as the Chromium tier (L4B) already does.
                    sandboxed = not (hasattr(os, "geteuid") and os.geteuid() == 0)
                    try:
                        browser = await _start(sandboxed)
                    except Exception as first_error:
                        if not sandboxed:
                            raise
                        _log_layer_error("L4C", "sandboxed Chromium launch (retrying without the sandbox)", first_error)
                        try:
                            browser = await _start(False)
                        except Exception as second_error:   # a runner that just stopped another Chromium can refuse the next launch once
                            _log_layer_error("L4C", "unsandboxed Chromium launch (retrying once)", second_error)
                            await asyncio.sleep(2.0)
                            browser = await _start(False)
                    try:
                        page = await asyncio.wait_for(browser.get(url), 40)
                        await asyncio.sleep(2.5)
                        content = await page.get_content()
                        for _ in range(8):   # an automatic "checking your browser" interstitial usually clears within ~10 s
                            if not is_challenge_page(content):
                                break
                            await asyncio.sleep(2.0)
                            content = await page.get_content()
                        if redirect_is_suspicious(url, str(page.url or "")):
                            logger.info(f"[L4C] {url[:120]} ended on {str(page.url)[:120]}: the store redirected away from the product page")
                            return None
                        try:
                            cookies = await browser.cookies.get_all()
                            if cookies:
                                session_manager.store_cookies(domain_netloc, {c.name: c.value for c in cookies})
                        except Exception:
                            logger.debug("zendriver cookie sync failed", exc_info=True)
                        return content
                    finally:
                        await browser.stop()
        except Exception as e:
            _log_layer_error("L4C", f"zendriver for {url}", e)
            return None


scraper_cascade = ScraperCascade()


async def scrape_url_only(url: str):
    """One product page read with the plain URL engine only (no browser tiers, no third-party reader). Returns (ScrapedData | None, layer)."""
    token = URL_ONLY.set(True)
    try:
        return await ScraperCascade().scrape(url)
    finally:
        URL_ONLY.reset(token)
