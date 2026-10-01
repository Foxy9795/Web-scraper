import asyncio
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
from app.scraper.proxy_rotator import proxy_manager
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.polite_scraper import circuit_breaker, scrape_lock_manager, rate_limiter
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
from app.scraper.domain_circuit_breaker import domain_circuit_breaker
from app.scraper.resilient_schema_extractor import ResilientSchemaExtractor
from app.scraper.diagnostic_logger import diagnostic_collector, ScrapeDiagnostic, FailureReason
from app.scraper.newegg_solver import newegg_solver, extract_newegg_item_id









logger = logging.getLogger("pricehound.cascade")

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
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0",
]

# TLS impersonation profile rotation pool for curl_cffi
TLS_IMPERSONATE_PROFILES = [
    "chrome124",
    "chrome120",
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
        parsed_url = urlparse(url)
        domain = (parsed_url.netloc or "").lower().removeprefix("www.").strip()


        # 1. Concurrency Scrape Lock per URL
        lock = await scrape_lock_manager.get_lock(url)

        async with lock:
            # 2. Check Circuit Breaker State
            if not circuit_breaker.can_request(domain):
                logger.info(f"[Cascade CircuitBreaker] Domain '{domain}' is OPEN (cooling down from repeated anti-bot blocks). Skipping scrape.")
                return None, "CIRCUIT_BREAKER_OPEN"

            # 3. Execute Multi-Layer Cascade
            start_t = time.time()
            data, layer = await self._execute_cascade(url, domain)
            duration_ms = (time.time() - start_t) * 1000.0

            if data:
                data = await self._finalize_scraped_data(data, url, domain)

            if data and data.title and len(data.title) >= 3 and ((data.price and data.price > 0) or data.is_member_only or not data.in_stock):
                circuit_breaker.record_success(domain)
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

                circuit_breaker.record_failure(domain, reason="all cascade layers exhausted")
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

    async def _enrich_image_if_missing(self, data: ScrapedData, url: str):
        """Ensures authentic product imagery is attached even if an earlier layer (e.g. meta search) lacked images."""
        if not data:
            return
        if data.image_url and data.image_candidates and len(data.image_candidates) > 0:
            return

        try:
            from app.services.image_resolver import upgrade_cdn_image_url, is_valid_product_image_url
            from bs4 import BeautifulSoup

            # 1. Fast OpenGraph GET
            async with httpx.AsyncClient(timeout=4.0, follow_redirects=True) as client:
                resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
                if resp.status_code == 200 and resp.text:
                    soup = BeautifulSoup(resp.text, "lxml")
                    og = soup.select_one("meta[property='og:image'], meta[name='twitter:image'], link[rel='image_src']")
                    if og and og.get("content"):
                        upgraded = upgrade_cdn_image_url(og["content"])
                        if is_valid_product_image_url(upgraded):
                            data.image_url = upgraded
                            if upgraded not in data.image_candidates:
                                data.image_candidates.append(upgraded)
                            return
        except Exception:
            pass

        # 2. Edge reader fallback for authentic product imagery
        if not data.image_url:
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
                pass


    async def _finalize_scraped_data(self, data: Optional[ScrapedData], url: str, domain: str) -> Optional[ScrapedData]:
        if not data:
            return None
        from app.services.image_resolver import is_valid_product_image_url, upgrade_cdn_image_url

        # Discard invalid / logo image URLs extracted by preliminary parsers
        if data.image_url and not is_valid_product_image_url(data.image_url):
            data.image_url = None
        if data.image_candidates:
            data.image_candidates = [c for c in data.image_candidates if is_valid_product_image_url(c)]
            if not data.image_url and data.image_candidates:
                data.image_url = data.image_candidates[0]

        # Enrich image if missing or discarded
        if not data.image_url or not data.image_candidates:
            await self._enrich_image_if_missing(data, url)

        # Ensure upgraded studio CDN image
        if data.image_url:
            data.image_url = upgrade_cdn_image_url(data.image_url)
        return data

    async def _execute_cascade(self, url: str, domain: str) -> Tuple[Optional[ScrapedData], str]:
        # 0. Specialized Store Solver Fast-Paths (Newegg Realtime API Solver)
        if "newegg.com" in domain:
            try:
                newegg_data = await newegg_solver.solve_via_realtime_api(url)
                if newegg_data and ((newegg_data.price and newegg_data.price > 0) or not newegg_data.in_stock):
                    _DOMAIN_FAST_PATH_LAYER[domain] = "L1_NEWEGG_SOLVER"
                    logger.info(f"[Cascade NeweggSolver SUCCESS] {domain} -> {newegg_data.title[:40]} (${newegg_data.price})")
                    return newegg_data, "L1_NEWEGG_SOLVER"
            except Exception as e:
                logger.debug(f"[Cascade NeweggSolver FastPath Error]: {e}")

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

        # ── LAYER 0: Enterprise Public Direct APIs (Target, IKEA, REI, Home Depot, eBay) ──
        try:
            from app.scraper.enterprise_api_resolvers import enterprise_api_resolvers
            ent_data, ent_layer = await enterprise_api_resolvers.try_resolve(url, domain)
            if ent_data and ((ent_data.price and ent_data.price > 0) or ent_data.title):
                if not ent_data.original_price and ent_data.price:
                    ent_data.original_price = ent_data.price
                ent_data.resolution_layer = ent_layer
                logger.info(f"[Cascade {ent_layer} SUCCESS] {domain} -> {ent_data.title[:40]} ({ent_data.currency} {ent_data.price})")
                return ent_data, ent_layer
        except Exception as e:
            logger.debug(f"[Cascade L0 Enterprise API Error] {domain}: {e}")

        # Check if domain has a known successful fast-path layer
        fast_path = _DOMAIN_FAST_PATH_LAYER.get(domain)

        # Skip Layer 1 for hard anti-bot targets (e.g. Amazon, Walmart, Nike, Flipkart)
        start_layer = 2 if (domain in HARD_ANTI_BOT_DOMAINS or fast_path in ["L2_CURL_CFFI", "L4_CAMOUFOX", "L4_PLAYWRIGHT"]) else 1

        # ── LAYER 1: Async httpx (HTTP/2 Fast Path) ──────────────────────────
        if start_layer <= 1:
            try:
                logger.info(f"[Cascade L1: httpx] Scraping {domain}...")
                html, status = await self._layer_1_httpx(url, None)
                if html and not is_challenge_page(html, status):
                    # Cheap JSON-LD First Pass
                    from app.scraper.jsonld_extractor import extract_schema_jsonld
                    jsonld_quick = extract_schema_jsonld(html, url)
                    if jsonld_quick and jsonld_quick.price and jsonld_quick.price > 0:
                        soup_pre = BeautifulSoup(html, "html.parser")
                        dom_text = soup_pre.get_text(separator=" ").lower()
                        if any(k in dom_text for k in ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"]):
                            jsonld_quick.in_stock = False
                        if soup_pre.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
                            jsonld_quick.in_stock = False
                        if not jsonld_quick.original_price:
                            jsonld_quick.original_price = jsonld_quick.price
                        jsonld_quick.resolution_layer = "L1_HTTPX_JSONLD"
                        jsonld_quick.winning_selector = "jsonld:schema.org/Product"
                        _DOMAIN_FAST_PATH_LAYER[domain] = "L1_HTTPX"
                        logger.info(f"[Cascade L1 Cheap JSON-LD SUCCESS] {domain} -> {jsonld_quick.title[:40]} (${jsonld_quick.price})")
                        return jsonld_quick, "L1_HTTPX"

                    data = active_parser.parse(html, url)
                    if not data or (not data.price and not data.is_member_only and data.in_stock):
                        soup = BeautifulSoup(html, "lxml")
                        data = (
                            self._extract_first_product_json_ld(soup)
                            or self._extract_next_data_product(html, domain)
                            or self._parse_rendered_dom_for_price(soup, domain)
                            or adaptive_locator.extract_product_data(html, url, domain)
                            or schemer_extractor.extract(html, url, domain)
                        )
                    if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                        if not data.original_price and data.price:
                            data.original_price = data.price
                        data.resolution_layer = "L1_HTTPX"
                        _DOMAIN_FAST_PATH_LAYER[domain] = "L1_HTTPX"
                        logger.info(f"[Cascade L1 SUCCESS] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L1_HTTPX"
            except Exception as e:
                logger.debug(f"[Cascade L1 Error] {domain}: {e}")

        # ── LAYER 2: curl_cffi (TLS Impersonation & JA3 Spoofing) ─────────────
        try:
            logger.info(f"[Cascade L2: curl_cffi TLS] Scraping {domain}...")
            html, status = await self._layer_2_curl_cffi(url, None)
            if html and not is_challenge_page(html, status):
                # Cheap JSON-LD First Pass on TLS response
                from app.scraper.jsonld_extractor import extract_schema_jsonld
                jsonld_quick = extract_schema_jsonld(html, url)
                if jsonld_quick and jsonld_quick.price and jsonld_quick.price > 0:
                    soup_pre = BeautifulSoup(html, "html.parser")
                    dom_text = soup_pre.get_text(separator=" ").lower()
                    if any(k in dom_text for k in ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"]):
                        jsonld_quick.in_stock = False
                    if soup_pre.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
                        jsonld_quick.in_stock = False
                    if not jsonld_quick.original_price:
                        jsonld_quick.original_price = jsonld_quick.price
                    jsonld_quick.resolution_layer = "L2_CURL_CFFI_JSONLD"
                    jsonld_quick.winning_selector = "jsonld:schema.org/Product"
                    _DOMAIN_FAST_PATH_LAYER[domain] = "L2_CURL_CFFI"
                    logger.info(f"[Cascade L2 Cheap JSON-LD SUCCESS] {domain} -> {jsonld_quick.title[:40]} (${jsonld_quick.price})")
                    return jsonld_quick, "L2_CURL_CFFI"

                data = active_parser.parse(html, url)
                if not data or (not data.price and not data.is_member_only and data.in_stock):
                    soup = BeautifulSoup(html, "lxml")
                    data = (
                        self._extract_first_product_json_ld(soup)
                        or self._extract_next_data_product(html, domain)
                        or self._parse_rendered_dom_for_price(soup, domain)
                        or adaptive_locator.extract_product_data(html, url, domain)
                        or schemer_extractor.extract(html, url, domain)
                    )
                if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                    data.resolution_layer = "L2_CURL_CFFI"
                    _DOMAIN_FAST_PATH_LAYER[domain] = "L2_CURL_CFFI"
                    logger.info(f"[Cascade L2 SUCCESS] {domain} -> {data.title[:40]} (${data.price})")
                    return data, "L2_CURL_CFFI"
        except Exception as e:
            logger.debug(f"[Cascade L2 Error] {domain}: {e}")


        # ── LAYER 3: Amazon Live Search Card Resolver ────────────────────────
        if "amazon" in domain:
            try:
                logger.info(f"[Cascade L3: TLS Search Resolver] Resolving {domain} item via search card...")
                data = await self._resolve_amazon_via_search(url, domain)
                if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                    logger.info(f"[Cascade L3 SUCCESS] {domain} -> {data.title[:40]} ({data.currency} {data.price})")
                    return data, "L3_SEARCH_RESOLVER"
            except Exception as e:
                logger.debug(f"[Cascade L3 Error] {domain}: {e}")

        # ── LAYER 3B: Universal Store Search Resolver ────────────────────────
        # For non-Amazon enterprise stores: query the store's own search page
        if domain in STORE_SEARCH_ENDPOINTS:
            try:
                logger.info(f"[Cascade L3B: Store Search Resolver] Querying {domain} search page...")
                data = await self._resolve_via_store_search(url, domain, active_parser)
                if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                    logger.info(f"[Cascade L3B SUCCESS] {domain} -> {data.title[:40]} ({data.currency} {data.price})")
                    return data, "L3B_STORE_SEARCH"
            except Exception as e:
                logger.debug(f"[Cascade L3B Error] {domain}: {e}")

        # ── LAYER 3C: Edge Anti-Bot Reader (Direct PDP Markdown Extraction) ──
        try:
            logger.info(f"[Cascade L3C: Edge Reader] Routing {domain} through Edge reader engine...")
            data = await self._layer_5_edge_reader(url, domain, active_parser)
            if data and data.title and len(data.title) >= 3 and ((data.price and data.price > 0) or data.is_member_only or not data.in_stock):
                logger.info(f"[Cascade L3C SUCCESS: Edge Reader] {domain} -> {data.title[:40]} (${data.price})")
                return data, "L5_EDGE_READER"
        except Exception as e:
            logger.debug(f"[Cascade L3C Edge Reader Error] {domain}: {e}")

        # ── LAYER 3D: Local Anti-Detect Sidecar Solver (CloakBrowser / waguriagentic) ─
        if captcha_sidecar.is_enabled:
            try:
                logger.info(f"[Cascade L3D: Sidecar Solver] Delegating {domain} challenge to local anti-detect sidecar...")
                sidecar_html, _ = await captcha_sidecar.solve_challenge(url, proxy=proxy)
                if sidecar_html and not is_challenge_page(sidecar_html):
                    data = active_parser.parse(sidecar_html, url) or adaptive_locator.extract_product_data(sidecar_html, url, domain)
                    if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                        logger.info(f"[Cascade L3D SUCCESS: Sidecar] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L3D_SIDECAR"
            except Exception as e:
                logger.debug(f"[Cascade L3D Error] {domain}: {e}")

        # ── LAYER 4: Heavy Browser Escalation (Camoufox C++ Stealth -> Playwright) ───
        if settings.ENABLE_BROWSER_FALLBACK:
            # 1. Primary Browser Tier: Camoufox (C++ Engine-Level Firefox Anti-Detect)
            try:
                logger.info(f"[Cascade L4A: Camoufox C++ Stealth] Launching Firefox engine for {domain}...")
                html = await self._layer_4_camoufox(url, proxy)
                if html and not is_challenge_page(html):
                    data = active_parser.parse(html, url)
                    if not data or (not data.price and not data.is_member_only and data.in_stock):
                        soup = BeautifulSoup(html, "lxml")
                        data = (
                            self._extract_first_product_json_ld(soup)
                            or self._extract_next_data_product(html, domain)
                            or self._parse_rendered_dom_for_price(soup, domain)
                            or adaptive_locator.extract_product_data(html, url, domain)
                        )
                    if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                        logger.info(f"[Cascade L4A SUCCESS: Camoufox] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L4_CAMOUFOX"
            except Exception as e:
                logger.debug(f"[Cascade L4A Camoufox Error] {domain}: {e}")

            # 2. Secondary Browser Tier: Playwright Stealth Chromium
            try:
                logger.info(f"[Cascade L4B: Playwright Stealth] Launching Chromium engine for {domain}...")
                html = await self._layer_4_playwright(url, proxy)
                if html and not is_challenge_page(html):
                    data = active_parser.parse(html, url)
                    if not data or (not data.price and not data.is_member_only and data.in_stock):
                        data = adaptive_locator.extract_product_data(html, url, domain)
                    if data and ((data.price and data.price > 0) or data.is_member_only or (data.title and len(data.title) >= 3 and not data.in_stock)):
                        logger.info(f"[Cascade L4B SUCCESS: Playwright] {domain} -> {data.title[:40]} (${data.price})")
                        return data, "L4_PLAYWRIGHT"
            except Exception as e:
                logger.debug(f"[Cascade L4B Playwright Error] {domain}: {e}")


        # ── LAYER 5: Meta-Search Price Extractor (DDG + Bing Rich Snippets Fallback) ──
        try:
            logger.info(f"[Cascade L5: Meta-Search] Resolving {domain} snippet via search engine cache...")
            data = await self._resolve_via_meta_search(url, domain)
            if data and ((data.price and data.price > 0) or data.is_member_only):
                logger.info(f"[Cascade L5 SUCCESS: Meta-Search] {domain} -> {data.title[:40]} (${data.price})")
                return data, "L3C_META_SEARCH"
        except Exception as e:
            logger.debug(f"[Cascade L5 Error] {domain}: {e}")

        # ── LAYER 6: Managed API Fallback (Optional for Enterprise Hard Targets) ──────
        if settings.MANAGED_SCRAPER_API_KEY:
            try:
                logger.info(f"[Cascade L6: Managed API Fallback] Routing {domain} through managed proxy gateway...")
                data = await self._layer_6_managed_api(url, domain, active_parser)
                if data and data.price and data.price > 0:
                    logger.info(f"[Cascade L6 SUCCESS: Managed API] {domain} -> {data.title[:40]} (${data.price})")
                    return data, "L6_MANAGED_API"
            except Exception as e:
                logger.debug(f"[Cascade L6 Managed API Error] {domain}: {e}")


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
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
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
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().replace("www.", "").strip()
        headers = SmartHeaderGenerator.get_browser_headers(domain=domain)
        async with httpx.AsyncClient(http2=True, proxy=proxy, timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code >= 400:
                return None, resp.status_code
            text = resp.text
            if not text or len(text.strip()) == 0 or text.count('\x00') > 5 or sum(1 for c in text[:200] if ord(c) > 127 and not c.isalnum()) > 40:
                return None, resp.status_code
            return text, resp.status_code

    async def _layer_2_curl_cffi(self, url: str, proxy: Optional[str]) -> Tuple[Optional[str], int]:
        from curl_cffi.requests import AsyncSession
        from app.scraper.token_bridge import token_bridge
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().replace("www.", "").strip()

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
            profile = "safari17_0"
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
            profile = "safari17_0"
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
            profile = "safari17_0"
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        else:
            profile = "chrome124"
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
        from app.scraper.session_manager import session_manager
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
                resp = await s.get(target_url, headers=headers, cookies=cookies, timeout=15, proxies=proxies, allow_redirects=True)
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
                    if resp_fallback.status_code < 400 and len(resp_fallback.text) > 5000:
                        return resp_fallback.text, resp_fallback.status_code
            except Exception:
                pass
        if resp is not None:
            return resp.text, resp.status_code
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

        async with AsyncSession(impersonate="chrome124") as s:
            for term_type, term in search_terms:
                search_url = f"https://www.{domain}/s?k={urllib.parse.quote_plus(term)}"
                resp = await s.get(search_url, headers=headers, cookies=cookies, timeout=15, allow_redirects=True)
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
                    # If exact ASIN match wasn't found, pick the first valid search card with a title
                    if not target_card and cards:
                        for card in cards:
                            if card.select_one("h2 a span, h2 span, a.a-link-normal span.a-text-normal"):
                                target_card = card
                                break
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
                from app.scraper.search_scrapers import search_amazon_live
                amz_items = await search_amazon_live(slug or asin or "headphones", domain)
                if amz_items:
                    item = amz_items[0]
                    return ScrapedData(
                        title=item["title"],
                        price=item["price"],
                        original_price=item.get("original_price"),
                        currency=item.get("currency", "USD"),
                        image_url=item.get("image_url"),
                        in_stock=item.get("in_stock", True),
                        url=item.get("url", url),
                        store_domain=domain
                    )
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
            resolved_url = None
            if target_asin:
                resolved_url = f"https://www.{domain}/dp/{target_asin}"
            else:
                a_link = target_card.select_one("h2 a[href], a.a-link-normal[href]")
                if a_link and a_link.get("href"):
                    href = a_link["href"]
                    resolved_url = f"https://www.{domain}{href}" if href.startswith("/") else href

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
        profile = "chrome124"
        if "bestbuy.com" in domain:
            cookies["intl_splash"] = "false"
        elif "bhphotovideo.com" in domain:
            profile = "safari17_2_ios"
            headers["User-Agent"] = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
        elif any(uk in domain for uk in [".co.uk", "argos", "currys", "jdsports"]):
            headers["Accept-Language"] = "en-GB,en;q=0.9"

        async with AsyncSession(impersonate=profile) as s:
            resp = await s.get(search_url, headers=headers, cookies=cookies, timeout=15, allow_redirects=True)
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
                                    pass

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
    async def _resolve_via_meta_search(self, url: str, domain: str) -> Optional[ScrapedData]:
        """
        Uses DuckDuckGo's free HTML search to find product price data from
        search result snippets. Falls back to Bing if DDG rate-limits (202).
        """
        from curl_cffi.requests import AsyncSession
        from app.services.currency import infer_currency_from_domain_or_text

        keywords = _extract_keywords_from_url(url)
        if not keywords or len(keywords) < 3:
            return None

        query = f"site:{domain} {keywords}"
        headers = {
            "User-Agent": random.choice(DESKTOP_USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

        # Try Yahoo first (high uptime, rich product snippet pricing)
        yahoo_result = await self._try_yahoo_search(f"{keywords} {domain} price", keywords, domain, headers, url=url)
        if not yahoo_result:
            yahoo_result = await self._try_yahoo_search(query, keywords, domain, headers, url=url)
        if yahoo_result:
            return yahoo_result

        # Try DDG next
        ddg_result = await self._try_ddg_search(query, keywords, domain, headers, url=url)
        if ddg_result:
            return ddg_result

        # Fallback to Bing if DDG failed
        bing_result = await self._try_bing_search(query, keywords, domain, headers, url=url)
        if bing_result:
            return bing_result

        return None

    async def _try_yahoo_search(self, query: str, keywords: str, domain: str, headers: dict, url: str = "") -> Optional[ScrapedData]:
        """Try Yahoo web search for price data."""
        from curl_cffi.requests import AsyncSession

        yahoo_url = f"https://search.yahoo.com/search?p={urllib.parse.quote_plus(query)}"
        try:
            async with AsyncSession(impersonate="chrome124") as s:
                resp = await s.get(yahoo_url, headers=headers, timeout=10, allow_redirects=True)
                if not resp.text or resp.status_code != 200:
                    return None

                return self._parse_search_results_for_price(
                    resp.text, keywords, domain,
                    result_sel=".algo",
                    title_sel="h3 a, h3",
                    snippet_sel=".compText, .compText p, p",
                    url=url,
                )
        except Exception:
            return None

    async def _try_ddg_search(self, query: str, keywords: str, domain: str, headers: dict, url: str = "") -> Optional[ScrapedData]:
        """Try DuckDuckGo HTML search for price data."""
        from curl_cffi.requests import AsyncSession
        from app.services.currency import infer_currency_from_domain_or_text

        async with AsyncSession(impersonate="chrome124") as s:
            resp = await s.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query},
                headers=headers,
                timeout=10,
            )
            if not resp.text or resp.status_code != 200:
                return None

            return self._parse_search_results_for_price(
                resp.text, keywords, domain,
                result_sel=".result",
                title_sel=".result__title",
                snippet_sel=".result__snippet",
                url=url,
            )

    async def _try_bing_search(self, query: str, keywords: str, domain: str, headers: dict, url: str = "") -> Optional[ScrapedData]:
        """Try Bing web search for price data."""
        from curl_cffi.requests import AsyncSession

        bing_url = f"https://www.bing.com/search?q={urllib.parse.quote_plus(query)}"
        async with AsyncSession(impersonate="chrome124") as s:
            resp = await s.get(bing_url, headers=headers, timeout=10, allow_redirects=True)
            if not resp.text or resp.status_code != 200:
                return None

            return self._parse_search_results_for_price(
                resp.text, keywords, domain,
                result_sel=".b_algo",
                title_sel="h2 a",
                snippet_sel=".b_caption p",
                url=url,
            )

    def _parse_search_results_for_price(
        self, html: str, keywords: str, domain: str,
        result_sel: str, title_sel: str, snippet_sel: str,
        url: str = "",
    ) -> Optional[ScrapedData]:
        """Generic parser for search engine result pages (DDG, Bing, etc.)."""
        from app.services.currency import infer_currency_from_domain_or_text

        soup = BeautifulSoup(html, "lxml")
        results = soup.select(result_sel)
        if not results:
            return None

        from app.scraper.entity_matcher import is_exact_entity_match
        for result in results[:8]:
            title_el = result.select_one(title_sel)
            snippet_el = result.select_one(snippet_sel)

            title_text = title_el.get_text(strip=True) if title_el else ""
            snippet_text = snippet_el.get_text(strip=True) if snippet_el else ""
            if not title_text or len(title_text) < 5:
                continue

            # 1. Strip sponsored ad pollution from snippet before processing
            cleaned_snippet = re.sub(
                r'[^\.]*?[\$₹£€¥][\d,]+(?:\.\d{2})?\s*[–\-]?\s*\.?\s*Sponsored\b.*?(?:learn more|click here)[\.:]?',
                '',
                snippet_text,
                flags=re.IGNORECASE
            )
            cleaned_snippet = re.sub(
                r'Sponsored\s*\.?\s*(?:You[’\']re|You are) seeing this ad.*?(?:learn more|click here)[\.:]?',
                '',
                cleaned_snippet,
                flags=re.IGNORECASE
            )

            combined = f"{title_text} {cleaned_snippet}"

            # Validate entity match
            _, is_valid = is_exact_entity_match(keywords, title_text)
            if not is_valid:
                _, is_valid_comb = is_exact_entity_match(keywords, combined[:250])
                if not is_valid_comb:
                    continue

            # Extract prices excluding /mo financing, shipping thresholds, and discount amounts
            p_candidates = []
            used_candidates = []
            for p_str in re.findall(r'[₹$£€¥￥]\s*[\d,]+(?:\.\d{1,2})?', combined):
                # Filter out financing (e.g. $5.00/mo)
                if re.search(re.escape(p_str) + r'\s*(?:/\s*mo|a\s+month|per\s+month)', combined, re.IGNORECASE):
                    continue
                # Filter out shipping thresholds (e.g. "free shipping on $35 orders")
                if re.search(r'(?:shipping|orders?|spend|purchase)\s*(?:with|on|over|above|of)?\s*' + re.escape(p_str), combined, re.IGNORECASE):
                    continue
                if re.search(re.escape(p_str) + r'\s*(?:orders|purchase|minimum)', combined, re.IGNORECASE):
                    continue
                # Filter discount deductions (e.g. "$40 Off", "save $60", "$60 off w/ promo code")
                if re.search(rf'(?:save|off|discount|coupon|promo|rebate)\s*(?:up to\s*)?{re.escape(p_str)}', combined, re.IGNORECASE):
                    continue
                if re.search(rf'{re.escape(p_str)}\s*(?:off\b|discount|coupon|promo|rebate)', combined, re.IGNORECASE):
                    continue

                num_val = parse_numeric_price(p_str)
                if not num_val or num_val <= 0:
                    continue

                # Check if marked as used / refurbished / marketplace
                is_used = bool(
                    re.search(rf'(?:used|refurbished|pre-owned|open[\s-]box)\s*(?:from|at|for|:)?\s*{re.escape(p_str)}', combined, re.IGNORECASE) or
                    re.search(rf'{re.escape(p_str)}\s*(?:used|refurbished|pre-owned|open[\s-]box)', combined, re.IGNORECASE)
                )

                if is_used:
                    if num_val not in used_candidates:
                        used_candidates.append(num_val)
                else:
                    if num_val not in p_candidates:
                        p_candidates.append(num_val)

            target_candidates = p_candidates if p_candidates else used_candidates
            if target_candidates:
                price_val = target_candidates[0]
                orig_price_val = None

                if len(target_candidates) > 1:
                    # If multiple prices found (e.g. promo sale price and original price)
                    min_p = min(target_candidates)
                    max_p = max(target_candidates)
                    if max_p > min_p:
                        orig_price_val = max_p
                        price_val = min_p

                if price_val < 15 and len(target_candidates) > 1 and max(target_candidates) > 20:
                    price_val = max(target_candidates)

                curr = infer_currency_from_domain_or_text(domain, title_text)
                return ScrapedData(
                    title=title_text,
                    price=price_val,
                    original_price=orig_price_val or price_val,
                    currency=curr,
                    in_stock=True,
                    url=url,
                    store_domain=domain,
                    resolution_layer="L3C_META_SEARCH",
                )

        return None

    # ── Helper: Extract first Product from JSON-LD on any page ────────────────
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
        for sel in price_sels:
            el = soup.select_one(sel)
            if el:
                num = parse_numeric_price(el.get_text(strip=True))
                if num and num > 0:
                    price_val = num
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
                await page.goto(url, timeout=35000)
                await asyncio.sleep(3.5)
                content = await page.content()

                # Check if direct PDP has price; if not and domain has a search endpoint, try search fallback
                soup = BeautifulSoup(content, "lxml")
                from urllib.parse import urlparse
                domain_netloc = urlparse(url).netloc.lower().removeprefix("www.")
                
                has_price = bool(soup.select_one("[data-test='product-price'], [data-test='current-price'], span[data-at='price'], .price, .item-price, span.amount, .pip-price__integer, .price-current, [itemprop='price']"))
                if not has_price:
                    search_tmpl = None
                    for d_key, tmpl in STORE_SEARCH_ENDPOINTS.items():
                        if d_key in domain_netloc:
                            search_tmpl = tmpl
                            break
                    if search_tmpl:
                        keywords = _extract_keywords_from_url(url)
                        if keywords:
                            tokens = keywords.split()
                            search_query = " ".join(tokens[:4])
                            search_url = search_tmpl.replace("{q}", urllib.parse.quote_plus(search_query))
                            try:
                                await page.goto(search_url, timeout=30000)
                                await asyncio.sleep(3.5)
                                search_content = await page.content()
                                search_soup = BeautifulSoup(search_content, "lxml")
                                if bool(search_soup.select_one("[data-test='product-price'], [data-test='current-price'], span[data-test^='text-quill'], span[data-at='price'], .price, .item-price, span.amount, .pip-price__integer, .price-current, [itemprop='price'], [class*='_16fu6t1'], [class*='ProductDescription'], [class*='css-1d0jf8e']")):
                                    content = search_content
                            except Exception:
                                pass

                try:
                    cookies_list = await browser.cookies()
                    if cookies_list:
                        c_dict = {c["name"]: c["value"] for c in cookies_list if "name" in c and "value" in c}
                        session_manager.store_cookies(domain_netloc, c_dict)
                except Exception:
                    pass
                return content
        except Exception as e:
            logger.debug(f"[Camoufox Launch/Execution Error] {url}: {e}")
            return None


    async def _layer_4_playwright(self, url: str, proxy: Optional[str]) -> Optional[str]:
        """
        Secondary browser tier: Playwright Stealth Chromium with PerimeterX
        deep hardware fingerprint cloaking, Botasaurus persistent profile dirs,
        and human mouse simulation.
        """
        from playwright.async_api import async_playwright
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
            logger.debug(f"[Playwright Launch/Execution Error] {url}: {e}")
            return None




scraper_cascade = ScraperCascade()
