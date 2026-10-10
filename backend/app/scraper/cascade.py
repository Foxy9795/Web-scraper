import asyncio
import os
import contextvars
import logging
import random
import re
import json
import time
import urllib.parse
from typing import Optional, Tuple, Dict, Any, List
from urllib.parse import urlparse
import httpx
from bs4 import BeautifulSoup

from app.core.config import settings
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.stores import get_parser_for_url
from app.scraper.stock_signals import page_says_unavailable
from app.scraper import embedded_by_id, list_price, page_type, platform_currency
from app.services.currency import infer_currency_from_domain_or_text
from app.services.store_registry import ASSET_EXT_RE, is_genuine_product_pdp_url
from app.scraper.official_api_resolvers import OfficialApiResolvers
from app.scraper.platform_apis import PlatformApis
from app.scraper.proxy_rotator import proxy_manager
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.polite_scraper import circuit_breaker, scrape_lock_manager, rate_limiter, robots_policy, scrape_cache
from app.scraper.adaptive_locator import adaptive_locator
from app.scraper.schemer_extractor import schemer_extractor
from app.scraper.flaresolverr_bridge import flaresolverr_bridge
from app.scraper.captcha_sidecar_bridge import captcha_sidecar
from app.scraper.akamai_sensor import akamai_sensor
from app.scraper.antibot_detector import antibot_detector, AntiBotDiagnosis
from app.scraper.ad_blocker import ad_blocker
from app.scraper.browser_profile_storage import browser_profile_storage
from app.scraper.managed_scraper_bridge import managed_scraper
from app.scraper.smart_header_generator import SmartHeaderGenerator
from app.scraper.resilient_schema_extractor import ResilientSchemaExtractor
from app.scraper.diagnostic_logger import diagnostic_collector, ScrapeDiagnostic, FailureReason
from app.scraper.newegg_solver import newegg_solver, extract_newegg_item_id
from app.scraper.response_classifier import ResponseCategory, ResponseClassifier
from app.scraper.session_manager import session_manager
from app.scraper.autoscaled_pool import autoscaled_pool
from app.scraper.html_product_engine import extract_from_html
from app.scraper import offer_details, selector_memory
from app.scraper.corroboration import assess as assess_corroboration, CONFLICT as CORROBORATION_CONFLICT
from app.scraper import browser_setup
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
            from app.scraper.html_decoding import decode_html
            return decode_html(bytes(content), (getattr(resp, "headers", None) or {}).get("content-type"))
        except Exception:
            logger.debug("cascade._response_text: ignored error", exc_info=True)
    return resp.text


logger = logging.getLogger("pricehound.cascade")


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
_PROXY_USED: contextvars.ContextVar = contextvars.ContextVar("pricehound_proxy_used", default=None)
# Failure reasons that mean "the site is blocking / failing us" (they feed the circuit breaker). A page that simply is not a product
# (gate rejection, no price selector) must not trip the breaker for the whole domain.
BLOCKING_FAILURES = frozenset({"CAPTCHA_TRIGGERED", "WAF_CHALLENGE_BLOCKED", "HTTP_NON_200", "DNS_OR_NETWORK_ERROR", "TIMEOUT", "EMPTY_RESPONSE_BODY"})

# Signatures indicating an anti-bot challenge or block page.
# IMPORTANT: These are matched against VISIBLE TEXT ONLY (stripped of <script>/<style>) for large pages
# to prevent false positives from minified JS variables like `this.blocked=!1`.
CHALLENGE_SIGNATURES = [
    r"<title>[^<]*(?:just a moment\.\.\.|attention required|robot check|security measure|access denied|\bblocked\b)[^<]*</title>",
    r"cf-browser-verification",
    r"checking your browser before accessing",
    r"access to this page has been denied",
    r"enter the characters you see below",
    r"robot check",
    r"api-services-support@amazon\.com",
    r"please verify you are a human",
    r"shield\.target\.com",
    r"sec-cpt-if",
]

# Strict signatures that only trigger on small/challenge-only pages (<10K chars).
# These are too broad for large SPA pages where JS bundles contain "blocked" or "px-captcha" or "access denied" innocuously.
STRICT_CHALLENGE_SIGNATURES = [
    r"access denied",
    r"blocked",
    r"perimeterx",
    r"px-captcha",
]

# Global process semaphore for headless browser automation (allows controlled concurrency on Windows)
_BROWSER_PROCESS_LOCK = asyncio.Semaphore(3)


# Domains that consistently block plain HTTP and must skip Layer 1 directly to Layer 2 (TLS Impersonation) or Layer 4 (Headless Stealth)
# Enforces HTTP/2 and avoids burning IP reputation on Kasada, PerimeterX, Akamai, and DataDome targets
HARD_ANTI_BOT_DOMAINS = {

    "amazon.com",
    "amazon.in",
    "amazon.co.uk",
    "amazon.ca",
    "amazon.de",
    "amazon.fr",
    "amazon.es",
    "amazon.it",
    "amazon.co.jp",
    "amazon.com.au",
    "walmart.com",
    "target.com",
    "nike.com",
    "nike.in",
    "flipkart.com",
    "bestbuy.com",
    "costco.com",
    "newegg.com",
    "bhphotovideo.com",
    "croma.com",
    "reliancedigital.in",
    "ebay.com",
    "direct.playstation.com",

    "footlocker.com",
    "kidsfootlocker.com",
    "champssports.com",
    "homedepot.com",
    "lowes.com",
    "sephora.com",
    "ulta.com",
    "wayfair.com",
    "nordstrom.com",
    "nordstromrack.com",
    "saksfifthavenue.com",
    "saksoff5th.com",
    "neimanmarcus.com",
    "bloomingdales.com",
    "macys.com",
    "kohls.com",
    "gamestop.com",
    "dickssportinggoods.com",
    "microcenter.com",
    "adorama.com",
    "vijaysales.com",
    "dell.com",
}

# ── STORE SEARCH ENDPOINTS ──────────────────────────────────────────────────
# Maps enterprise domain → search URL template. {q} is replaced with encoded keywords.
# These search pages are deliberately less WAF-protected because search engines must crawl them.
STORE_SEARCH_ENDPOINTS = {
    "walmart.com":       "https://www.walmart.com/search?q={q}",
    "bestbuy.com":       "https://www.bestbuy.com/site/searchpage.jsp?st={q}",
    "flipkart.com":      "https://www.flipkart.com/search?q={q}",
    "nike.com":          "https://www.nike.com/w?q={q}",
    "nike.in":           "https://www.nike.com/in/w?q={q}",
    "newegg.com":        "https://www.newegg.com/p/pl?d={q}",
    "bhphotovideo.com":  "https://www.bhphotovideo.com/c/search?Ntt={q}&N=0&InitialSearch=yes",
    "target.com":        "https://www.target.com/s?searchTerm={q}",
    "costco.com":        "https://www.costco.com/CatalogSearch?keyword={q}",
    "croma.com":         "https://www.croma.com/searchB?q={q}",
    "reliancedigital.in":"https://www.reliancedigital.in/search?q={q}",
    "myntra.com":        "https://www.myntra.com/{q}",
    "ajio.com":          "https://www.ajio.com/search/?text={q}",
    "ebay.com":          "https://www.ebay.com/sch/i.html?_nkw={q}",
    "currys.co.uk":      "https://www.currys.co.uk/search/{q}",
    "argos.co.uk":       "https://www.argos.co.uk/search/{q}",
    "jdsports.com":      "https://www.jdsports.com/search/{q}",
    "footlocker.com":    "https://www.footlocker.com/search?query={q}",
    "nordstrom.com":     "https://www.nordstrom.com/sr?keyword={q}",
    "dickssportinggoods.com": "https://www.dickssportinggoods.com/search?searchTerm={q}",
    "adorama.com":       "https://www.adorama.com/l/?searchinfo={q}",
    "microcenter.com":   "https://www.microcenter.com/search/search_results.aspx?N=&cat=&Ntt={q}",
    "homedepot.com":     "https://www.homedepot.com/s/{q}?NCNI-5",
    "lowes.com":         "https://www.lowes.com/search?searchTerm={q}",
    "sephora.com":       "https://www.sephora.com/search?keyword={q}",
    "ulta.com":          "https://www.ulta.com/search?text={q}",
    "gamestop.com":      "https://www.gamestop.com/search/?q={q}",
    "tatacliq.com":      "https://www.tatacliq.com/search/?searchCategory=all&text={q}",
    "vijaysales.com":    "https://www.vijaysales.com/search/{q}",
    "mediamarkt.de":     "https://www.mediamarkt.de/de/search.html?query={q}",
    "otto.de":           "https://www.otto.de/suche/{q}/",
    "boulanger.com":     "https://www.boulanger.com/resultats?tr={q}",
    "fnac.com":          "https://www.fnac.com/SearchResult/ResultList.aspx?SCat=0&Search={q}",
    "yodobashi.com":     "https://www.yodobashi.com/?word={q}",
    "biccamera.com":     "https://www.biccamera.com/bc/main/?q={q}",
    "allbirds.com":      "https://www.allbirds.com/search?q={q}",
    "decathlon.com":     "https://www.decathlon.com/search?q={q}",
    "lululemon.com":     "https://shop.lululemon.com/c/search/_/N-1z140v3?Ntt={q}",
    "asus.com":          "https://www.asus.com/us/searchresult?searchType=products&searchKey={q}",
    "adidas.com":        "https://www.adidas.com/us/search?q={q}",
    "puma.com":          "https://us.puma.com/us/en/search?q={q}",
    "underarmour.com":   "https://www.underarmour.com/en-us/search/?q={q}",
    "dell.com":          "https://www.dell.com/en-us/search/{q}",
    "lenovo.com":        "https://www.lenovo.com/us/en/search?fq=&textSearch={q}",
    "hp.com":            "https://www.hp.com/us-en/shop/sitesearch?keyword={q}",
    "samsung.com":       "https://www.samsung.com/us/search/searchMain/?listType=g&searchTerm={q}",
    "bose.com":          "https://www.bose.com/search?q={q}",
    "sonos.com":         "https://www.sonos.com/en-us/shop/search?q={q}",
    "steampowered.com":  "https://store.steampowered.com/search/?term={q}",
    "macys.com":         "https://www.macys.com/shop/featured/{q}",
    "kohls.com":         "https://www.kohls.com/search.jsp?search={q}",
    "wayfair.com":       "https://www.wayfair.com/keyword.php?keyword={q}",
    "ikea.com":          "https://www.ikea.com/us/en/search/?q={q}",
    "zara.com":          "https://www.zara.com/us/en/search?searchTerm={q}",
    "hm.com":            "https://www.hm.com/en_us/search-results.html?q={q}",
    "asos.com":          "https://www.asos.com/us/search/?q={q}",
    "uniqlo.com":        "https://www.uniqlo.com/us/en/search/?q={q}",
    "gap.com":           "https://www.gap.com/browse/search.do?searchText={q}",
    "oldnavy.gap.com":   "https://oldnavy.gap.com/browse/search.do?searchText={q}",
    "rei.com":           "https://www.rei.com/search?q={q}",
    "samsclub.com":      "https://www.samsclub.com/s/{q}",
    "nykaa.com":         "https://www.nykaa.com/search/result/?q={q}",
    "decathlon.in":      "https://www.decathlon.in/search?q={q}",
    "chewy.com":         "https://www.chewy.com/s?query={q}",
    "petco.com":         "https://www.petco.com/shop/en/petcostore/search?query={q}",
    "autozone.com":      "https://www.autozone.com/searchresult?searchText={q}",
    "overstock.com":     "https://www.overstock.com/search?keywords={q}",
}



# CSS selectors for extracting price from each store's search results page
STORE_SEARCH_PRICE_SELECTORS = {
    "walmart.com":       ["span[itemprop='price']", "div[data-testid='unified-global-product-price']", "[data-testid='ugpp-main-price']", "[data-testid='price-wrap']", "div[data-automation-id='product-price'] span.w_iUH7", "div[data-automation-id='product-price']", "[itemprop='price']"],
    "bestbuy.com":       ["div.priceView-hero-price span", ".priceView-customer-price span", "[data-testid='customer-price'] span", "span[aria-hidden='true']", ".price-block span"],
    "flipkart.com":      ["div._30jeq3._1_WHN1", "div._30jeq3", "div._25b18c div._30jeq3"],
    "nike.com":          ["div[data-testid='product-price']", ".product-price", ".css-b9fpep"],
    "nike.in":           ["div[data-testid='product-price']", ".product-price"],
    "newegg.com":        ["li.price-current", ".price-current strong", ".item-action .price-current"],
    "bhphotovideo.com":  ["span[data-selenium='pricingPrice']", ".price_1DPoS", "[itemprop='price']"],
    "target.com":        ["[data-test='product-price']", "div[data-test='@web/Price/PriceFull'] span", "span[data-test='current-price']", "span[data-test='current-price'] span", ".styles__CurrentPriceFontSize"],
    "costco.com":        ["div.price", ".your-price span", "[automation-id='itemPriceOutput']"],
    "samsclub.com":      ["span.Price-characteristic", "[data-automation-id='product-price']", ".sc-channel-price", ".price"],
    "ebay.com":          ["span.s-item__price", ".s-item__price .BOLD"],
    "croma.com":         [".amount", ".new-price", ".product-price"],
    "reliancedigital.in":[".TextWeb__Text-sc-1cyx778-0", ".gDkWGO", ".price"],
    "myntra.com":        [".product-discountedPrice", ".product-price"],
    "ajio.com":          [".price", ".orginal-price"],
    "currys.co.uk":      ["span[data-product='price']", ".price", "[data-component='product-card-price']"],
    "argos.co.uk":       [".product-price", "[data-test='component-product-card-price']"],
    "jdsports.com":      [".price", ".itemPrice", "[data-e2e='product-listing-price']"],
    "footlocker.com":    [".ProductPrice", ".product-price"],
    "nordstrom.com":     ["span.bSEjt", ".Zl30u span", "[data-element-id='sale-price']"],
    "dickssportinggoods.com": [".price-column", ".product-price", "[data-testid='product-price']"],
    "adorama.com":       [".item-price", ".price"],
    "microcenter.com":   [".price span", ".result_price"],
    "homedepot.com":     ["div.price-format__large span", "div[data-testid='product-price'] span", ".price-format__main-price"],
    "lowes.com":         ["span[data-selector='price-regular']", ".price-item", ".item-price"],
    "sephora.com":       ["span[data-at='price']", "b.css-0", ".css-142f1f0"],
    "ulta.com":          ["span.Text-ds--title-6", ".ProductPricing span", "span.price"],
    "gamestop.com":      ["span.actual-price", "span.price", ".product-price"],
    "tatacliq.com":      ["div.ProductDescription__discount", "h3.ProductDescription__boldText", "div.ProductDetailsMainCard__price span", "span.ProductPrice__price", ".actual-price"],
    "vijaysales.com":    [".clsPriceSection span.amount", ".vjs-price", ".pr-price"],
    "nykaa.com":         ["div.css-1d0jf8e", "span.css-111z9ua", "span.css-1yjfidh", ".product-price", ".price"],
    "decathlon.in":      [".product-price", ".price", ".price-container"],
    "decathlon.com":     [".product-price", ".price", ".price-container"],
    "mediamarkt.de":     ["[data-test='mms-branded-price']", ".price", "span[itemprop='price']"],
    "otto.de":           [".find_tile__priceValue", ".price__regular"],
    "boulanger.com":     [".price__amount", ".fix-price"],
    "fnac.com":          [".userPrice", ".f-priceBox__price"],
    "yodobashi.com":     [".pNum", ".productPrice"],
    "biccamera.com":     [".bcs_price", ".val"],
    "adidas.com":        [".gl-price-item", ".gl-price", "[data-auto-id='gl-price-item']", ".price"],
    "puma.com":          ["[data-test-id='item-price']", ".whitespace-nowrap", ".price"],
    "underarmour.com":   [".bfx-price", ".b-price-value", "[itemprop='price']", ".price"],
    "dell.com":          [".ps-orig-price", ".ps-dell-price", "[data-testid='sharedPSPrice']", ".price"],
    "lenovo.com":        [".pricingSummary-price", ".final-price", ".saleprice", ".price"],
    "hp.com":            [".price-wrapper .price", ".hp-price", ".price"],
    "samsung.com":       [".product-card-v2__price", ".s-price", ".price"],
    "bose.com":          [".bose-price", ".product-price", ".price"],
    "sonos.com":         [".product-price", ".price"],
    "steampowered.com":  [".discount_final_price", ".game_purchase_price", ".search_price"],
    "macys.com":         [".lowest-sale-price", ".pricing-info .price", ".price"],
    "kohls.com":         [".prod_price_amount", ".money", ".pdp-product-price"],
    "wayfair.com":       ["span[class*='_16fu6t1']", ".Pl-Box--Numeric", "[data-hb-id='Price']", ".price"],
    "ikea.com":          [".pip-price__integer", ".pip-temp-price__sr-text", ".price"],
    "zara.com":          [".price-current__amount", ".money-amount__main", ".price"],
    "hm.com":            [".item-price", ".price", "span.heading-m"],
    "asos.com":          ["[data-testid='current-price']", "span._2qTJb", ".price"],
    "uniqlo.com":        [".fr-price-currency-standard", ".fr-price-integer", ".price"],
    "gap.com":           [".product-price", ".product-card-price"],
    "oldnavy.gap.com":   [".product-price", ".product-card-price"],
    "rei.com":           [".price-value", ".item-price", ".price"],
    "chewy.com":         [".ga-eCommerce-price", ".kib-product-price", ".price"],
    "petco.com":         [".price-value", ".product-price"],
    "autozone.com":      [".pricing-info", ".item-price"],
    "overstock.com":     [".money", ".price"],
}

# CSS selectors for extracting title from each store's search results page
STORE_SEARCH_TITLE_SELECTORS = {
    "walmart.com":       ["span[data-automation-id='product-title']", "a.product-title-link span"],
    "bestbuy.com":       ["h4.sku-title a", ".sku-title", "h4.sku-header a", "a.sku-link", "h3.product-title"],
    "flipkart.com":      ["div._4rR01T", "a.s1Q9rs", "a.IRpwTa", "div.KzDlHZ", "div.wjcEIp", "a._1fQZEK"],
    "nike.com":          ["div.product-card__title", ".product-card__subtitle", ".product-card__link-overlay"],
    "nike.in":           ["div.product-card__title", ".product-card__subtitle", "a.product-card__link-overlay"],
    "newegg.com":        ["a.item-title", ".item-info a"],
    "bhphotovideo.com":  ["span[data-selenium='miniProductPageName']", "h3[data-selenium='miniProductPageTitle']", "a[data-selenium='miniProductPageLink']"],
    "target.com":        ["a[data-test='product-title']", "div[data-test='product-title']", "a.styles__StyledTitleLink"],
    "costco.com":        ["span.description a", "a[automation-id='productDescriptionLink_0']"],
    "ebay.com":          ["div.s-item__title span", ".s-item__title"],
    "croma.com":         [".product-title", "h3.product-title a", ".product-title a"],
    "reliancedigital.in":[".pdp__title", "h2.sp__name", ".sp__name"],
    "myntra.com":        [".product-product", ".product-brand"],
    "ajio.com":          [".nameCls", ".brand"],
    "currys.co.uk":      ["span[data-product='name']", ".product-title"],
    "argos.co.uk":       ["a[data-test='component-product-card-title']", ".product-title"],
    "jdsports.com":      [".itemTitle", "[data-e2e='product-listing-name']"],
    "footlocker.com":    [".ProductName-primary", ".ProductName"],
    "nordstrom.com":     ["h3[data-element-id='product-title']", ".L1h_5"],
    "dickssportinggoods.com": ["a.product-title", "[data-testid='product-title']"],
    "adorama.com":       [".item-name", "h2 a", ".item-title a"],
    "microcenter.com":   [".pDescription a", "h2 a", ".result_title a"],
    "homedepot.com":     ["h1[data-testid='product-header-title']", "span.product-pod__title"],
    "lowes.com":         ["span[data-selector='item-desc']", "h1.product-title"],
    "sephora.com":       ["span[data-at='product_name']", "span.css-11440d1"],
    "ulta.com":          ["h1.Text-ds--title-5", "span.Text-ds--body-2"],
    "gamestop.com":      [".product-tile-title", "h3.product-name"],
    "tatacliq.com":      ["h1.ProductDetailsMainCard__productName", "div.ProductDescription__productName"],
    "vijaysales.com":    ["h1.product-title", ".clsProductTitle", "h2.product-name"],
    "mediamarkt.de":     ["[data-test='product-title']", "h2 a"],
    "otto.de":           [".find_tile__name", "a.find_tile__productLink"],
    "boulanger.com":     [".product-list__item-title a", ".keyfeatures__title"],
    "fnac.com":          [".Article-title a", ".f-product__title"],
    "yodobashi.com":     [".pName a", ".pName"],
    "biccamera.com":     [".bcs_title a", ".bcs_title"],
    "adidas.com":        [".glass-product-card__title", "p[data-auto-id='product-card-title']", ".product-card__title", "h3"],
    "puma.com":          ["[data-test-id='item-title']", "h3", ".product-tile-title"],
    "underarmour.com":   [".b-tile-name a", ".product-name", "h3 a"],
    "dell.com":          [".ps-title a", "h3.ps-title", "h3 a"],
    "lenovo.com":        [".product-title a", "h3.card-title", "a.card-title"],
    "hp.com":            [".product-item-link", "a.product-name"],
    "samsung.com":       [".product-card-v2__name", "h3.s-title"],
    "bose.com":          [".product-card__title", "h3 a"],
    "sonos.com":         [".product-title", "h3"],
    "steampowered.com":  [".title", "span.title"],
    "macys.com":         [".productDescLink", ".product-title"],
    "kohls.com":         [".prod_nameBlock a", ".pdp-product-title"],
    "wayfair.com":       ["[data-hb-id='ProductName']", "h2"],
    "ikea.com":          [".pip-header-section__title--small", ".pip-compact-price-package__title"],
    "zara.com":          [".product-grid-product-info__name", ".product-name"],
    "hm.com":            [".item-heading a", "h2 a"],
    "asos.com":          ["[data-testid='product-title']", "p._3J74x"],
    "uniqlo.com":        [".fr-product-card__title", "h2"],
    "gap.com":           [".product-card__name", "h2"],
    "oldnavy.gap.com":   [".product-card__name", "h2"],
    "rei.com":           [".container-product-card__title", "h2 a"],
    "chewy.com":         [".kib-product-title", "h2 a"],
    "petco.com":         [".product-name", "h2 a"],
    "autozone.com":      [".product-name", "h2 a"],
    "overstock.com":     [".product-title", "h2 a"],
}


# CSS selectors for extracting product image from search results
STORE_SEARCH_IMAGE_SELECTORS = {
    "walmart.com":       ["img[data-testid='productTileImage']", ".search-result-gridview-item img"],
    "bestbuy.com":       ["img.product-image", ".sku-image img"],
    "flipkart.com":      ["img._396cs4", "img._2r_T1I"],
    "nike.com":          ["img.product-card__hero-image", ".product-card__body img"],
    "nike.in":           ["img.product-card__hero-image", ".product-card__body img"],
    "newegg.com":        ["a.item-img img", ".item-img img"],
    "bhphotovideo.com":  ["img[data-selenium='miniProductPageImg']", ".image_3MFGZ img"],
    "target.com":        ["picture img", ".styles__StyledImage img"],
    "costco.com":        ["img.img-responsive", ".product-image img"],
    "ebay.com":          [".s-item__image img", ".s-item__image-wrapper img"],
    "croma.com":         [".product-img img", ".img-responsive img"],
    "reliancedigital.in":[".img-responsive", "img.product-image"],
    "myntra.com":        ["picture.img-responsive img", ".image-grid-image"],
    "ajio.com":          ["img.rilrtl-lazy-img", ".imgContainer img"],
    "currys.co.uk":      [".product-image img", "picture img"],
    "argos.co.uk":       ["picture img", "[data-test='component-product-card-image'] img"],
    "jdsports.com":      [".itemImage img", "picture img"],
    "footlocker.com":    [".ProductCard-image img", "img.ProductImage-image"],
    "nordstrom.com":     ["img.Image-image", "picture img"],
    "dickssportinggoods.com": [".rs-product-card__image img", "picture img"],
    "adorama.com":       [".item-img img", ".main-image img"],
    "microcenter.com":   [".result_image img", "img.productImage"],
    "mediamarkt.de":     ["img[data-test='product-image']", "picture img"],
    "otto.de":           [".find_tile__productImage", "img.find_tile__image"],
    "boulanger.com":     ["img.product-list__item-image", ".picture img"],
    "fnac.com":          ["img.Article-itemVisual", ".f-product__image img"],
    "yodobashi.com":     [".pImg img", ".img img"],
    "biccamera.com":     [".bcs_item img", ".bcs_image img"],
}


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


def _strip_scripts_and_styles(html: str) -> str:
    """Remove <script> and <style> blocks to get only visible text for challenge detection."""
    cleaned = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r'<style[^>]*>.*?</style>', '', cleaned, flags=re.DOTALL | re.IGNORECASE)
    return cleaned


def is_challenge_page(html: str, status_code: int = 200, headers: Optional[dict] = None) -> bool:
    """
    Detects whether the returned HTML is an anti-bot challenge / captcha / block page.
    Delegates to the enterprise antibot_detector engine with two-tier regex fallback.
    """
    diagnosis = antibot_detector.diagnose(html=html, status_code=status_code, headers=headers)
    if diagnosis.is_blocked:
        return True

    if status_code in [403, 429, 503]:
        return True
    if not html or len(html) < 400:
        return True

    html_lower = html.lower()
    is_large_page = len(html) > 10000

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


# Adaptive Fast-Path Layer Cache: remembers the winning layer per domain across requests
_DOMAIN_FAST_PATH_LAYER: Dict[str, str] = {}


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

    def extract_from_rendered_html(self, html: str, url: str) -> Tuple[Optional[ScrapedData], str]:
        """
        Extraction for a page the USER'S OWN browser already rendered (the extension): the same pipeline and trust gate as a server scrape, no network.
        A store that blocks our server is reachable this way because the user's browser has already passed whatever the store asks of a human.
        """
        parsed = urlparse(url or "")
        domain = (parsed.netloc or "").lower().removeprefix("www.").strip()
        if not html or not domain or ASSET_EXT_RE.search(parsed.path or ""):
            return None, "FAILED"
        self._last_html = html
        data, tag = self._extract_product_from_html(html, url, domain, get_parser_for_url(url), "BROWSER_EXTENSION")
        data = self._gate(data, url, domain)
        if data is not None:
            self._finalize_images_locally(data, html, url)
        return data, tag

    @staticmethod
    def _finalize_images_locally(data: ScrapedData, html: str, url: str) -> None:
        """Image hygiene without any network call (the extension already holds the rendered page): drop placeholders/chrome, fill a missing image from the page, rank by the product's own id."""
        from app.services.image_resolver import (
            extract_amazon_gallery, is_amazon_host, is_valid_product_image_url, merge_gallery, rank_image_candidates, upgrade_cdn_image_url,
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
        data.image_candidates = rank_image_candidates(data.image_candidates, url)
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
            if html and status < 400 and not is_challenge_page(html, status):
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

        # SSRF guard: only public http(s) hosts may be scraped (blocks localhost, RFC1918, cloud metadata, ...).
        if not await is_safe_url_host_async(url):
            logger.warning(f"[Cascade SSRF Guard] Refusing to scrape non-public or invalid URL: {url[:200]}")
            return None, "FAILED"

        parsed_url = urlparse(url)
        domain = (parsed_url.netloc or "").lower().removeprefix("www.").strip()
        self._last_html = ""  # never let a previous scrape's page leak into this one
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
        return clean

    @staticmethod
    def _usable_product(data: Optional[ScrapedData]) -> bool:
        if not data or not data.title or len(data.title) < 3:
            return False
        return bool((data.price and data.price > 0) or data.is_member_only or not data.in_stock)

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
        """Extraction pipeline + selector memory + offer details (shipping, seller, condition, coupons) stated on the page."""
        _report("reading", "Reading the price and title from the page")
        data, tag = self._extract_with_selector_memory(html, url, domain, parser, layer_label)
        if (data is None or not data.price) and html and not page_type.declares_non_product_page(html) and not page_type.looks_like_listing(html):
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
        if data is not None and data.price and page_type.declares_non_product_page(html):
            logger.info(f"[Cascade PageType] {domain}: the page's own markup declares a collection/listing/article, not a product ({url[:120]})")
            return None, tag
        if data is not None and data.price and data.price_source == PAGE_DOM and not page_type.has_product_evidence(html) and not page_type.url_declares_product(url):
            # A price read from visible markup is only believable on a product page: terms pages, articles and promo landing pages have prices too.
            logger.info(f"[Cascade PageType] {domain}: DOM price {data.price} on a page with no product evidence; not a product page ({url[:120]})")
            return None, tag
        if data is not None and data.price and data.price_source == PAGE_DOM and page_type.looks_like_listing(html):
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
                soup_pre = BeautifulSoup(html, "html.parser")
                if page_says_unavailable(soup_pre, ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"]):
                    jsonld_quick.in_stock = False
                if soup_pre.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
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
        if not data or (not data.price and not data.is_member_only and data.in_stock):
            soup = BeautifulSoup(html, "lxml")
            data = (
                self._extract_first_product_json_ld(soup)
                or self._extract_next_data_product(html, domain)
                or self._parse_rendered_dom_for_price(soup, domain)
                or self._extract_from_html(html, url, domain, parser)
            )
            tag = f"{layer_label}_FALLBACK"
        if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
            if not data.original_price and data.price:
                data.original_price = data.price
            data.resolution_layer = layer_label
            # Prefer the currency the page itself declares over the domain/default guess (labelled .com Indian stores USD).
            page_cur = detect_page_currency(html)
            if page_cur and page_cur != (data.currency or "").upper():
                data.currency = page_cur
                data.price_source = PAGE_STRUCTURED
            data = self._gate(data, url, domain, PAGE_DOM)
            if data:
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

        def remember_block(html: Optional[str], status: int):
            nonlocal observed_failure
            result = ResponseClassifier.classify(status, html or "", url=url)
            if result.category == ResponseCategory.CAPTCHA_CHALLENGE:
                observed_failure = (FailureReason.CAPTCHA_TRIGGERED, status, result.challenge_type)
            elif result.category == ResponseCategory.SOFT_BLOCK:
                observed_failure = (FailureReason.WAF_CHALLENGE_BLOCKED, status, result.challenge_type or "SOFT_BLOCK")
            elif result.category == ResponseCategory.RATE_LIMITED:
                observed_failure = (FailureReason.HTTP_NON_200, status, "RATE_LIMITED")

        # Only use custom/system proxies if explicitly configured or geo-required
        if proxy_manager.requires_us_proxy(domain):
            proxy = await proxy_manager.get_working_proxy(for_domain=domain)
            _PROXY_USED.set(proxy)

        # ── LAYER 0A: a store's own product API (Target RedSky, Best Buy priceBlocks): structured, identity-checked, no evasion ──
        try:
            api_data = await OfficialApiResolvers.try_resolve(url)
            api_data = self._gate(api_data, url, domain, OFFICIAL_API)
            if api_data:
                logger.info(f"[Cascade {api_data.resolution_layer} SUCCESS] {domain} -> {api_data.title[:40]} ({api_data.currency} {api_data.price})")
                return api_data, api_data.resolution_layer
        except Exception as e:
            _log_layer_error("L0A", f"layer for {domain}", e)

        # ── LAYER 0: Enterprise Public Direct APIs (Target, IKEA, REI, Home Depot, eBay) ──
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

        # Check if domain has a known successful fast-path layer
        fast_path = _DOMAIN_FAST_PATH_LAYER.get(domain) or session_manager.get_preferred_layer(domain)

        # Skip Layer 1 for hard anti-bot targets (e.g. Amazon, Walmart, Nike, Flipkart)
        start_layer = 2 if (domain in HARD_ANTI_BOT_DOMAINS or fast_path in ["L2_CURL_CFFI", "L4_CAMOUFOX", "L4_PLAYWRIGHT", "L4_ZENDRIVER"]) else 1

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
                        logger.info(f"[Cascade L1 SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                        return data, "L1_HTTPX"
            except Exception as e:
                _log_layer_error("L1", f"layer for {domain}", e)

        # ── LAYER 2: curl_cffi (TLS Impersonation & JA3 Spoofing) ─────────────
        try:
            _report("fetching_browser_like", "Fetching the page with a browser-like request")
            logger.info(f"[Cascade L2: curl_cffi TLS] Scraping {domain}...")
            html, status = await self._layer_2_curl_cffi(url, proxy)
            remember_block(html, status)
            if observed_failure and observed_failure[2] == "RATE_LIMITED":
                return self._rate_limited_result(domain, observed_failure)
            if html and status < 400 and not is_challenge_page(html, status):  # an error page (404/410/5xx) is never a product page
                data, layer_tag = self._extract_product_from_html(html, url, domain, active_parser, "L2_CURL_CFFI")
                if data:
                    _DOMAIN_FAST_PATH_LAYER[domain] = "L2_CURL_CFFI"
                    logger.info(f"[Cascade L2 SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                    return data, "L2_CURL_CFFI"
        except Exception as e:
            _log_layer_error("L2", f"layer for {domain}", e)

        # ── LAYER 2C: second TLS stack (rnet) when the curl_cffi handshake was refused or returned nothing usable ──
        try:
            if browser_setup.rnet_available():
                logger.info(f"[Cascade L2C: rnet TLS] Retrying {domain} on a second TLS stack...")
                html, status = await self._layer_2_rnet(url, proxy)
                remember_block(html, status)
                if html and 0 < status < 400 and not is_challenge_page(html, status):
                    data, layer_tag = self._extract_product_from_html(html, url, domain, active_parser, "L2C_RNET")
                    if data:
                        logger.info(f"[Cascade L2C SUCCESS] {domain} -> {data.title[:40]} (${data.price}) via {layer_tag}")
                        return data, "L2C_RNET"
        except Exception as e:
            _log_layer_error("L2C", f"layer for {domain}", e)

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
            rendered_by_camoufox = False
            # 1. Primary Browser Tier: Camoufox (C++ Engine-Level Firefox Anti-Detect)
            try:
                if not browser_setup.camoufox_ready():
                    browser_setup.warn_once("camoufox")
                    raise _SkipLayer()
                logger.info(f"[Cascade L4A: Camoufox C++ Stealth] Launching Firefox engine for {domain}...")
                html = await retry_optional(lambda: self._layer_4_camoufox(url, proxy), retries=1, label="L4A")
                remember_block(html, 200 if html else 0)
                if html and not is_challenge_page(html):
                    rendered_by_camoufox = True
                    data, _tag = self._extract_product_from_html(html, url, domain, active_parser, "L4_CAMOUFOX")
                    if data:
                        logger.info(f"[Cascade L4A SUCCESS: Camoufox] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L4_CAMOUFOX"
            except _SkipLayer:
                pass
            except Exception as e:
                _log_layer_error("L4A", f"Camoufox for {domain}", e)

            # 2. Secondary Browser Tier: Playwright Stealth Chromium. Only when Camoufox did not render the page: a second engine rendering the
            #    same page yields the same markup and only costs ~20 s.
            try:
                if rendered_by_camoufox:
                    raise _SkipLayer()
                if not browser_setup.playwright_ready():
                    browser_setup.warn_once("playwright")
                    raise _SkipLayer()
                logger.info(f"[Cascade L4B: Playwright Stealth] Launching Chromium engine for {domain}...")
                html = await retry_optional(lambda: self._layer_4_playwright(url, proxy), retries=1, label="L4B")
                if html and not is_challenge_page(html):
                    data, _tag = self._extract_product_from_html(html, url, domain, active_parser, "L4_PLAYWRIGHT")
                    if data:
                        logger.info(f"[Cascade L4B SUCCESS: Playwright] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L4_PLAYWRIGHT"
            except _SkipLayer:
                pass
            except Exception as e:
                _log_layer_error("L4B", f"Playwright for {domain}", e)

            # 3. Third browser tier: zendriver (undetected Chromium over CDP). Optional: skipped silently when not installed.
            try:
                if not browser_setup.zendriver_ready():
                    raise _SkipLayer()
                logger.info(f"[Cascade L4C: zendriver] Launching undetected Chromium for {domain}...")
                html = await retry_optional(lambda: self._layer_4_zendriver(url, proxy), retries=1, label="L4C")
                if html and not is_challenge_page(html):
                    data, _tag = self._extract_product_from_html(html, url, domain, active_parser, "L4_ZENDRIVER")
                    if data:
                        logger.info(f"[Cascade L4C SUCCESS: zendriver] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L4_ZENDRIVER"
            except _SkipLayer:
                pass
            except Exception as e:
                _log_layer_error("L4C", f"zendriver for {domain}", e)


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
                    self._extract_first_product_json_ld(soup)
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
        # The request hook re-validates the host on every redirect hop (SSRF guard).
        async with httpx.AsyncClient(
            http2=True, proxy=proxy, timeout=12.0, follow_redirects=True, event_hooks=_SSRF_GUARD_HOOKS
        ) as client:
            _t0 = time.monotonic()
            resp = await client.get(url, headers=headers)
            rate_limiter.record_latency(domain, time.monotonic() - _t0)
            if resp.status_code in (429, 503):
                retry_after_registry.record(domain, parse_retry_after(resp.headers.get("retry-after")))
            if resp.status_code >= 400:
                return None, resp.status_code
            if redirect_is_suspicious(url, str(resp.url)):
                logger.info(f"[Layer 1] {url[:120]} redirected to {str(resp.url)[:120]}: not the product page")
                return None, 404
            text = _response_text(resp)
            if not text or len(text.strip()) == 0 or text.count('\x00') > 5 or sum(1 for c in text[:200] if ord(c) > 127 and not c.isalnum()) > 40:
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

        cookies = {}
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
            reviews_el = target_card.select_one("span.a-size-base.s-underline-text")

            if not title_el:
                return None

            title = title_el.get_text(strip=True)
            price_raw_text = ""
            if price_el:
                offscreen = price_el.select_one("span.a-offscreen")
                price_raw_text = offscreen.get_text(strip=True) if offscreen else price_el.get_text(strip=True)
            price = parse_numeric_price(price_raw_text) if price_raw_text else None

            # Fallback: scan card text for currency-prefixed prices ($399.99, ₹29,990, etc.)
            if not price or price <= 0:
                card_text = target_card.get_text(separator=" ", strip=True)
                # Strictly match price formats with currency symbols (avoid matching rating numbers like 4.2)
                p_match = re.search(r'(?:[\$₹£€¥]|USD\s*|INR\s*|GBP\s*|EUR\s*)\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?|[0-9]{2,}(?:\.[0-9]{2})?)', card_text)
                if p_match:
                    price = parse_numeric_price(p_match.group(0))
                    price_raw_text = p_match.group(0)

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
    def _extract_first_product_json_ld(self, soup: BeautifulSoup) -> Optional[ScrapedData]:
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

    # ── Helper: Extract product from __NEXT_DATA__ (Next.js SPAs like Nike) ──
    def _extract_next_data_product(self, html: str, domain: str) -> Optional[ScrapedData]:
        """Extracts product data from __NEXT_DATA__ JSON embedded in Next.js pages (Nike, etc.)."""
        from app.services.currency import infer_currency_from_domain_or_text

        m = re.search(r'<script\s+id="__NEXT_DATA__"\s+type="application/json">(.*?)</script>', html, re.DOTALL)
        if not m:
            return None

        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError:
            return None

        # Walk the JSON tree looking for product-like structures
        def find_product(obj, depth=0):
            if depth > 8 or not isinstance(obj, (dict, list)):
                return None
            if isinstance(obj, list):
                for item in obj[:10]:
                    result = find_product(item, depth + 1)
                    if result:
                        return result
                return None
            # Look for keys that suggest a product
            if "fullPrice" in obj or "currentPrice" in obj:
                title = obj.get("title") or obj.get("name") or obj.get("productTitle", "")
                price = parse_numeric_price(obj.get("currentPrice") or obj.get("fullPrice"))
                orig = parse_numeric_price(obj.get("fullPrice")) if obj.get("currentPrice") else None
                img = obj.get("imageUrl") or obj.get("portraitURL") or obj.get("squarishURL", "")
                if title and price and price > 0:
                    curr = infer_currency_from_domain_or_text(domain, "")
                    return ScrapedData(
                        title=str(title),
                        price=price,
                        original_price=orig,
                        currency=curr,
                        image_url=img if img else None,
                        in_stock=True,
                        image_candidates=[img] if img else [],
                    )
            for v in obj.values():
                result = find_product(v, depth + 1)
                if result:
                    return result
            return None

        return find_product(data)

    def _parse_rendered_dom_for_price(self, soup: BeautifulSoup, domain: str) -> Optional[ScrapedData]:
        """Extracts title and price from rendered browser DOM elements."""
        from app.services.currency import infer_currency_from_domain_or_text

        # 1. Extract title
        title_el = soup.select_one("h1, [data-test='product-title'], [data-at='product_name'], h1.product-title, h1[data-selenium='productTitle'], .x-item-title__mainTitle span, .sku-title, meta[property='og:title'], title")
        title_text = ""
        if title_el:
            title_text = title_el.get("content") if title_el.name == "meta" else title_el.get_text(strip=True)
        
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
        price_sels = [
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
            ".product-price", "span.price", ".current-price"
        ]

        price_val = None
        from app.scraper.price_sanitizer import UniversalPriceSanitizer as _Sanitizer
        for sel in price_sels:
            # select() not select_one(): the first match may be another product's price (carousel, recommendation, upsell)
            for el in soup.select(sel):
                if _Sanitizer.is_disqualified_node(el):
                    continue
                num = parse_numeric_price(el.get_text(strip=True))
                if num and num > 0:
                    price_val = num
                    break
            if price_val:
                break

        # Check stock status
        in_stock = True
        body_text_lower = soup.get_text(separator=" ", strip=True).lower()
        if any(oos_term in body_text_lower for oos_term in [
            "currently unavailable",
            "out of stock",
            "sold out",
            "temporarily out of stock",
            "item is out of stock",
            "we don't know when or if this item will be back in stock",
            "cannot be shipped to your selected delivery location",
            "no featured offers available"
        ]):
            in_stock = False

        if soup.select_one("[data-testid='out-of-stock'], .out-of-stock, #outOfStock, #outOfStock_feature_div, [id*='outOfStock']"):
            in_stock = False

        # Disallow returning pure guessing: if no anchored price selector matched and the item is in_stock, return None
        if not price_val and in_stock:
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

        curr = infer_currency_from_domain_or_text(domain, title_text)
        return ScrapedData(
            title=title_text,
            price=price_val,
            currency=curr,
            in_stock=in_stock,
            image_url=img_url,
            image_candidates=img_candidates,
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
                            pending.append(asyncio.ensure_future(response.text()))
                    except Exception:
                        logger.debug("cascade._on_response: ignored error", exc_info=True)

                page.on("response", _on_response)
                await page.goto(url, timeout=35000)
                try:
                    # JavaScript storefronts fetch the price after load: wait for the network to settle (bounded), then a short render pause
                    await page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    logger.debug("cascade._layer_4_camoufox: ignored error", exc_info=True)
                await asyncio.sleep(2.0)
                content = await page.content()
                bodies = []
                for fut in pending:
                    try:
                        body = await asyncio.wait_for(fut, 3)
                        if body and len(body) < 400_000:
                            bodies.append(body.replace("</script", "<\\/script"))
                    except Exception:
                        logger.debug("cascade._layer_4_camoufox: ignored error", exc_info=True)
                if bodies and content:
                    content += "".join(f'<script type="application/x-pricehound-network">{b}</script>' for b in bodies)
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
                            await page.add_init_script(PERIMETERX_STEALTH_INIT_SCRIPT)

                            kasada_unlocked = asyncio.Event()

                            def on_resp(resp):
                                if any(ep in resp.url for ep in ["/tl", "/cd", "/kpsdk"]) and resp.status == 200:
                                    kasada_unlocked.set()

                            page.on("response", on_resp)

                            if akamai_sensor.is_akamai_protected(domain_netloc):
                                await akamai_sensor.attach_akamai_listener(page, domain_netloc)

                            await page.goto(url, wait_until="domcontentloaded", timeout=25000)

                            if nopecha_solver.is_configured:
                                await nopecha_solver.solve_playwright_page(page, timeout_seconds=10.0)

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

                    async def _start(sandbox: bool):
                        return await zd.start(
                            browser_executable_path=browser_setup.chromium_executable(),
                            user_data_dir=profile_dir,
                            headless=True,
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
