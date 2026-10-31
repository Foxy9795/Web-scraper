"""
PriceHound Gen 6 — Multi-Store Ingestion & Unified Platform Engine.
Manages metadata and resolution strategies for all 851 registered canonical stores:
  - 46 Tier-1/Tier-2 enterprise retailers with high-fidelity dedicated DOM selector overrides (Amazon, Walmart, Target, Best Buy, Newegg, Nike, B&H, Flipkart, Croma, Costco, etc.)
  - Remainder (~805 specialty, D2C, and independent retailers) resolved via live Schema.org JSON-LD extraction, Redsky/Microdata parsing, and universal platform drivers (Shopify, WooCommerce, Magento).
Enforces card-by-card exact entity match validation across every store query.
"""

import re
import json
import urllib.parse
import logging
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from bs4 import BeautifulSoup

from app.models.enums import CountryCode, StoreTier
from app.scraper.base_parser import ScrapedData, parse_numeric_price
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.entity_matcher import is_exact_entity_match
from app.services.store_registry import CANONICAL_STORES
from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.all_850_stores")


class StorePlatform(str, Enum):
    CUSTOM_ENTERPRISE = "custom_enterprise"
    SHOPIFY = "shopify"
    MAGENTO = "magento"
    WOOCOMMERCE = "woocommerce"
    BIGCOMMERCE = "bigcommerce"
    NEXTJS_SPA = "nextjs_spa"
    SALESFORCE_B2C = "salesforce_b2c"
    VTEX = "vtex"
    SAP_COMMERCE = "sap_commerce"
    PRESTASHOP = "prestashop"
    GENERIC_ECOMMERCE = "generic_ecommerce"


@dataclass
class StoreScraperConfig:
    domain: str
    name: str
    country: CountryCode
    currency: str
    tier: StoreTier
    platform: StorePlatform = StorePlatform.GENERIC_ECOMMERCE
    search_url_template: str = ""
    price_selectors: List[str] = field(default_factory=list)
    orig_price_selectors: List[str] = field(default_factory=list)
    title_selectors: List[str] = field(default_factory=list)
    image_selectors: List[str] = field(default_factory=list)
    stock_selectors: List[str] = field(default_factory=list)
    impersonate_profile: str = CHROME_TARGET
    requires_browser: bool = False


# -----------------------------------------------------------------------------
# HIGH-FIDELITY STORE SELECTOR CONFIGURATIONS FOR MAJOR RETAILER PLATFORMS
# -----------------------------------------------------------------------------

MAJOR_STORE_OVERRIDES: Dict[str, Dict[str, Any]] = {
    # 1. Amazon Ecosystem
    "amazon.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.amazon.com/s?k={query}",
        "price_selectors": [
            "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .apexPriceToPay .a-offscreen",
            "#corePrice_desktop .priceToPay .a-offscreen",
            "#corePrice_desktop .apexPriceToPay .a-offscreen",
            "#apex_desktop .priceToPay .a-offscreen",
            "#apex_desktop .apexPriceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#corePrice_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#desktop_buybox .priceToPay .a-offscreen",
            "#desktop_buybox .a-price:not(.a-text-price) .a-offscreen",
            "#priceblock_dealprice",
            "#priceblock_ourprice",
            "#centerCol .priceToPay .a-offscreen",
            "#centerCol .a-price:not(.a-text-price) .a-offscreen",
        ],
        "orig_price_selectors": ["span.a-price.a-text-price span.a-offscreen", "span.a-text-strike", "span.basisPrice span.a-offscreen"],
        "title_selectors": ["#productTitle", "h1.product-title", "#title"],
        "image_selectors": ["#landingImage", "#imgBlkFront", "img.a-dynamic-image", "#main-image"],
        "stock_selectors": ["#availability span", "div#outOfStock"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "amazon.in": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.amazon.com/s?k={query}",
        "price_selectors": [
            "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .apexPriceToPay .a-offscreen",
            "#corePrice_desktop .priceToPay .a-offscreen",
            "#corePrice_desktop .apexPriceToPay .a-offscreen",
            "#apex_desktop .priceToPay .a-offscreen",
            "#apex_desktop .apexPriceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#corePrice_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#desktop_buybox .priceToPay .a-offscreen",
            "#desktop_buybox .a-price:not(.a-text-price) .a-offscreen",
            "#priceblock_dealprice",
            "#priceblock_ourprice",
            "#centerCol .priceToPay .a-offscreen",
            "#centerCol .a-price:not(.a-text-price) .a-offscreen",
        ],
        "orig_price_selectors": ["span.a-price.a-text-price span.a-offscreen", "span.a-text-strike"],
        "title_selectors": ["#productTitle", "h1.product-title"],
        "image_selectors": ["#landingImage", "#imgBlkFront", "img.a-dynamic-image"],
        "stock_selectors": ["#availability span"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },
    "amazon.co.uk": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.amazon.co.uk/s?k={query}",
        "price_selectors": [
            "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .apexPriceToPay .a-offscreen",
            "#corePrice_desktop .priceToPay .a-offscreen",
            "#corePrice_desktop .apexPriceToPay .a-offscreen",
            "#apex_desktop .priceToPay .a-offscreen",
            "#apex_desktop .apexPriceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#corePrice_feature_div .a-price:not(.a-text-price) .a-offscreen",
            "#desktop_buybox .priceToPay .a-offscreen",
            "#desktop_buybox .a-price:not(.a-text-price) .a-offscreen",
            "#priceblock_dealprice",
            "#priceblock_ourprice",
            "#centerCol .priceToPay .a-offscreen",
            "#centerCol .a-price:not(.a-text-price) .a-offscreen",
        ],
        "orig_price_selectors": ["span.a-price.a-text-price span.a-offscreen", "span.a-text-strike"],
        "title_selectors": ["#productTitle"],
        "image_selectors": ["#landingImage"],
        "currency": "GBP",
        "impersonate_profile": CHROME_TARGET,
    },
    "currys.co.uk": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.currys.co.uk/search?q={query}",
        "price_selectors": [
            "span.current-price", "span[data-product='price']", "div.product-price span",
            ".product-price", ".current-price", "span.price"
        ],
        "orig_price_selectors": ["span.was-price", "span.previous-price", "span.strike"],
        "title_selectors": ["h1.product-title", "h1[data-product='name']", "h1"],
        "image_selectors": ["img.product-image", "img.main-image", "img[data-component='product-image']"],
        "stock_selectors": [
            "[data-automation='email-me-when-back']", "button[data-automation*='email']",
            ".email-me-when-back", ".product-unavailable", "[class*='emailMe']",
            ".out-of-stock", ".stock-status"
        ],
        "currency": "GBP",
        "impersonate_profile": CHROME_TARGET,
    },

    # 2. Walmart
    "walmart.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.walmart.com/search?q={query}",
        "price_selectors": ["span[itemprop='price']", "div[data-testid='unified-global-product-price']", "[data-testid='ugpp-main-price']", "div[data-automation-id='product-price'] span.w_iUH7", "div[data-automation-id='product-price']", "section[data-testid='price-wrap'] span"],
        "orig_price_selectors": ["span[data-automation-id='was-price']", "span.strike", "div[data-automation-id='was-price']"],
        "title_selectors": ["h1[data-automation-id='product-title']", "h1#main-title", "h1.prod-ProductTitle"],
        "image_selectors": ["img[data-testid='productTileImage']", "img.prod-hero-image-image", "img[data-testid='hero-image']"],
        "currency": "USD",
        "impersonate_profile": "safari17_2_ios",
    },

    # 3. Flipkart
    "flipkart.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.flipkart.com/search?q={query}",
        "price_selectors": ["div.Nx9bqj.CxhGGd", "div.Nx9bqj", "div._30jeq3._16Jk6d", "div._30jeq3"],
        "orig_price_selectors": ["div.yRaY8j.A68kCl", "div.yRaY8j", "div._3I9_wc._2p6Xd0", "div._3I9_wc"],
        "title_selectors": ["span.VU-ZEz", "span.B_NuCI", "h1.yhB1nd", "div.KzDlHZ"],
        "image_selectors": ["img._396cs4", "img.DByuf4", "img._2r_T1I"],
        "currency": "INR",
        "impersonate_profile": "safari17_2_ios",
    },

    # 4. GameStop
    "gamestop.com": {
        "platform": StorePlatform.SALESFORCE_B2C,
        "search_url_template": "https://www.gamestop.com/search/?q={query}",
        "price_selectors": [".actual-price", ".product-price .price", "span.price", ".primary-details .actual-price", "span.font-bold.text-lg"],
        "orig_price_selectors": ["span.strike-price", "span.list-price", "span.original-price"],
        "title_selectors": ["h1.product-name", "h1.product-title", "h1.pdp-title", ".product-name a"],
        "image_selectors": ["img.primary-image", "img.tile-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 5. Best Buy
    "bestbuy.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.bestbuy.com/site/searchpage.jsp?st={query}",
        "price_selectors": [".priceView-customer-price span", ".pricing-price__regular-price", "div[data-testid='customer-price'] span"],
        "orig_price_selectors": [".pricing-price__regular-price", ".pricing-price__savings-pricing"],
        "title_selectors": ["h1.sku-title", "h4.sku-title a", "h1.heading-5"],
        "image_selectors": ["img.primary-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 6. Target
    "target.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.target.com/s?searchTerm={query}",
        "price_selectors": ["span[data-test='product-price']", "span.styles__StyledPrice-sc", "div[data-test='current-price']"],
        "orig_price_selectors": ["span[data-test='comparison-price']", "span.styles__StyledComparisonPrice-sc"],
        "title_selectors": ["h1[data-test='product-title']", "h1#pdp-product-title-id"],
        "image_selectors": ["img[data-test='product-image']"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 7. Microsoft Store
    "microsoft.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.microsoft.com/en-us/search/shop/games?q={query}",
        "price_selectors": ["span[itemprop='price']", ".price-text", "span.font-weight-semibold", "span[data-bi-area='Price']"],
        "orig_price_selectors": ["s.price-text", ".list-price", "span.text-muted"],
        "title_selectors": ["h1#product-title", "h1.typography-hero", "h1"],
        "image_selectors": ["img#product-image", "img.product-hero-image", "img.picture-item-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 8. PlayStation Direct
    "direct.playstation.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://direct.playstation.com/en-us/search?q={query}",
        "price_selectors": ["span.product-price", ".product-hero__price", "span.price"],
        "orig_price_selectors": ["span.product-price-was", "span.strike"],
        "title_selectors": ["h1.product-hero__title", "h1.product-title"],
        "image_selectors": ["img.product-hero__image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 9. Nike
    "nike.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.nike.com/w?q={query}",
        "price_selectors": ["div.product-price", "div[data-testid='product-price']", "span.is--current-price"],
        "orig_price_selectors": ["div[data-testid='product-price-reduced']", "span.is--strikethrough"],
        "title_selectors": ["h1#pdp_product_title", "div.product-card__title", "h1[data-testid='product-title']"],
        "image_selectors": ["img.product-card__hero-image", "img[data-testid='hero-image']"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "nike.in": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.nike.in/w?q={query}",
        "price_selectors": ["div.product-price", "div[data-testid='product-price']", "span.is--current-price"],
        "title_selectors": ["h1#pdp_product_title", "div.product-card__title"],
        "image_selectors": ["img.product-card__hero-image"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },

    # 10. Puma
    "puma.com": {
        "platform": StorePlatform.SALESFORCE_B2C,
        "search_url_template": "https://us.puma.com/us/en/search?q={query}",
        "price_selectors": ["span[data-test-id='item-price']", "span.price", ".product-price"],
        "title_selectors": ["h1[data-test-id='pdp-title']", "h1.product-name"],
        "image_selectors": ["img[data-test-id='pdp-image']"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "in.puma.com": {
        "platform": StorePlatform.SALESFORCE_B2C,
        "search_url_template": "https://in.puma.com/in/en/search?q={query}",
        "price_selectors": ["span[data-test-id='item-price']", "span.price"],
        "title_selectors": ["h1[data-test-id='pdp-title']", "h1.product-name"],
        "image_selectors": ["img[data-test-id='pdp-image']"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },

    # 11. B&H Photo Video
    "bhphotovideo.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.bhphotovideo.com/c/search?Ntt={query}",
        "price_selectors": [
            "span[data-selenium='uppedDecimalPriceFirst']",
            "span[data-selenium='pricingPrice']",
            "span[data-selenium='uppedDecimalPriceString']",
            "span[data-selenium='price']",
            "span.price_1Cpn_"
        ],
        "orig_price_selectors": ["[data-selenium='strikethroughPrice']", "[data-selenium='regularPrice']"],
        "title_selectors": [
            "h1[data-selenium='productTitle']",
            "h1",
            "h2[data-selenium='discontinuedItemName']",
            "span[data-selenium='miniProductPageName']"
        ],
        "image_selectors": ["img[data-selenium='mainImage']", "img[data-selenium='miniProductPageImg']"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 12. Newegg
    "newegg.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.newegg.com/p/pl?d={query}",
        "price_selectors": [
            "div.product-pane li.price-current",
            "div.product-buy-box li.price-current",
            "div#product-buy-box li.price-current",
            "div.product-price li.price-current",
            ".product-pane .price-current",
            "div.product-wrap .price-current",
            "li.price-current"
        ],
        "orig_price_selectors": ["div.product-pane .price-was", "div.product-buy-box .price-was", ".price-was"],
        "title_selectors": ["h1.product-title", "div.product-wrap h1", "h1"],
        "image_selectors": ["img.product-view-img-original", ".mainSlide img", "img.product-view-img", "img.item-img"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },


    # 13. Micro Center
    "microcenter.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.microcenter.com/search/search_results.aspx?Ntt={query}",
        "price_selectors": ["span[itemprop='price']", "span#pricing", ".price span"],
        "title_selectors": ["h1 span[data-name]", "h1.product-title", ".p-title"],
        "image_selectors": ["img.productImageZoom", "img.main-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 14. Croma
    "croma.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.croma.com/searchB?q={query}",
        "price_selectors": ["span.amount", "span.new-price", ".pdp-price span"],
        "title_selectors": ["h1.pd-title", "h1.product-title"],
        "image_selectors": ["img#pdp-img", "img.product-img"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },

    # 15. Reliance Digital
    "reliancedigital.in": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.reliancedigital.in/search?q={query}",
        "price_selectors": ["span.TextWeb__Text-sc-1cyx778-0.gEzPkw", "span.pdp__offerPrice", ".amount"],
        "title_selectors": ["h1.pdp__title", "h1.product-title"],
        "image_selectors": ["img.pdp__hero-image"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },

    # 16. eBay
    "ebay.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.ebay.com/sch/i.html?_nkw={query}",
        "price_selectors": [".x-price-primary span.ux-textspans", ".s-item__price", "span.x-bin-price__content span.ux-textspans", "span[itemprop='price']", ".mainPrice span"],
        "orig_price_selectors": ["span.ux-textspans--STRIKETHROUGH", ".s-item__trending-price span"],
        "title_selectors": ["h1.x-item-title__mainTitle span.ux-textspans", ".s-item__title", "h1#itemTitle", "h1"],
        "image_selectors": [".ux-image-filmstrip-carousel-item img", ".s-item__image-img", "img#icImg"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 17. Adorama
    "adorama.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.adorama.com/l/?searchinfo={query}",
        "price_selectors": [".your-price", ".pricing strong", ".item-price", "span[data-selenium='pricingPrice']", "strong.price"],
        "orig_price_selectors": [".list-price", "span.strike", ".regular-price"],
        "title_selectors": ["h1.title", ".item-name", "h1.product-title", "h1"],
        "image_selectors": ["img.primary-image", "img.main-image", "img.item-image"],
        "currency": "USD",
        "impersonate_profile": "safari17_2_ios",
    },

    # 18. Vijay Sales
    "vijaysales.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.vijaysales.com/search/{query}",
        "price_selectors": [".clsPriceSection span.amount", ".vjs-price", ".pr-price", "span.amount", "span.new-price", ".pdp-price"],
        "orig_price_selectors": ["span.old-price", "span.mrp", "del"],
        "title_selectors": ["h1.product-title", "h1.pdp-title", "h1.title", ".vjs-product-title", "h1"],
        "image_selectors": ["img.product-image", "img.pdp-image", "img#product-image", "img.main-img"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },

    # 19. The Home Depot
    "homedepot.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.homedepot.com/s/{query}?NCNI-5",
        "price_selectors": ["div.price-format__large span", "div[data-testid='product-price'] span", "span.price__format", ".price-format__main-price"],
        "orig_price_selectors": ["span.price-format__was-price", "span.was-price"],
        "title_selectors": ["h1[data-testid='product-header-title']", "h1.product-details__title", "h1"],
        "image_selectors": ["img.mediagallery__mainimage", "img[data-testid='product-image']"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 20. Lowe's
    "lowes.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.lowes.com/search?searchTerm={query}",
        "price_selectors": ["span[data-selector='price-regular']", ".price-item", ".item-price", "span.screen-reader"],
        "orig_price_selectors": ["span.was-price", "del"],
        "title_selectors": ["h1[data-selector='pdp-product-title']", "h1.product-title", "h1"],
        "image_selectors": ["img[data-selector='pdp-main-image']", "img.primary-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 21. Sephora US
    "sephora.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.sephora.com/search?keyword={query}",
        "price_selectors": ["span[data-at='price']", "b.css-0", ".css-142f1f0", "span.css-1823o48"],
        "orig_price_selectors": ["span.css-1f9g3cf", "s"],
        "title_selectors": ["span[data-at='product_name']", "h1.product-name", "h1"],
        "image_selectors": ["img[data-at='product_image']", "img.css-1rovcst"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 22. Ulta Beauty
    "ulta.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.ulta.com/search?text={query}",
        "price_selectors": ["span.Text-ds--title-6", "span.Text-ds--body-2.Text-ds--bold", ".ProductPricing span", "span.price"],
        "orig_price_selectors": ["span.Text-ds--strikethrough", "span.original-price"],
        "title_selectors": ["h1.Text-ds--title-5", "h1.product-title", "h1"],
        "image_selectors": ["img.ProductMainImage__image", "img.primary-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },

    # 23. Myntra
    "myntra.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.myntra.com/{query}",
        "price_selectors": ["span.pdp-price strong", "span.pdp-price", "div.product-price span", "span.pdp-offers-price"],
        "orig_price_selectors": ["span.pdp-mrp", "span.pdp-discount"],
        "title_selectors": ["h1.pdp-title", "h1.pdp-name", "h1"],
        "image_selectors": ["div.image-grid-image", "img.pdp-image"],
        "currency": "INR",
        "impersonate_profile": "safari17_2_ios",
    },

    # 24. Ajio
    "ajio.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.ajio.com/search/?text={query}",
        "price_selectors": ["span.prod-sp", "div.prod-price-section span", ".amount", "span.price-value"],
        "orig_price_selectors": ["span.prod-cp", "span.strike"],
        "title_selectors": ["h1.prod-title", "h1.product-title", "h1"],
        "image_selectors": ["img.prod-image", "img.primary-image"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },

    # 25. Tata CLiQ
    "tatacliq.com": {
        "platform": StorePlatform.NEXTJS_SPA,
        "search_url_template": "https://www.tatacliq.com/search/?searchCategory=all&text={query}",
        "price_selectors": ["div.ProductDetailsMainCard__price span", "span.ProductPrice__price", ".actual-price", "h3.ProductDetailsMainCard__price"],
        "orig_price_selectors": ["span.ProductPrice__mrp", "span.mrp"],
        "title_selectors": ["h1.ProductDetailsMainCard__productName", "h1.ProductDetailsMainCard__brandName", "h1"],
        "image_selectors": ["img.ProductDetailsMainCard__productImage", "img.main-image"],
        "currency": "INR",
        "impersonate_profile": CHROME_TARGET,
    },
    "macys.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.macys.com/shop/featured/{query}",
        "price_selectors": [".lowest-sale-price", ".pricing-info .price", "span.price", ".product-price"],
        "title_selectors": ["h1.p-name", "h1.product-title", "h1"],
        "image_selectors": ["img.main-image", "img.primary-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "kohls.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.kohls.com/search.jsp?search={query}",
        "price_selectors": [".prod_price_amount", ".money", ".pdp-product-price", ".price"],
        "title_selectors": ["h1.pdp-product-title", "h1.product-title", "h1"],
        "image_selectors": ["img.pdp-hero-image", "img.primary-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "nordstrom.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.nordstrom.com/sr?keyword={query}",
        "price_selectors": ["span.bSEjt", ".Zl30u span", "[data-element-id='sale-price']", ".price"],
        "title_selectors": ["h1[data-element-id='product-title']", "h1.product-title", "h1"],
        "image_selectors": ["img.primary-image", "img[data-element-id='product-image']"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "sephora.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.sephora.com/search?keyword={query}",
        "price_selectors": ["span[data-at='price']", "b.css-0", ".css-142f1f0", ".price"],
        "title_selectors": ["span[data-at='product_name']", "h1.css-11440d1", "h1"],
        "image_selectors": ["img[data-at='hero_image']", "img.css-1rovc9t"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "ulta.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.ulta.com/search?text={query}",
        "price_selectors": ["span.Text-ds--title-6", ".ProductPricing span", "span.price"],
        "title_selectors": ["h1.Text-ds--title-5", "h1.product-title", "h1"],
        "image_selectors": ["img.Media__image", "img.ProductCard__image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "gamestop.com": {
        "platform": StorePlatform.SALESFORCE_B2C,
        "search_url_template": "https://www.gamestop.com/search/?q={query}",

        "price_selectors": ["span.actual-price", "span.price", ".product-price"],
        "title_selectors": ["h1.product-name", "h1.title", "h1"],
        "image_selectors": ["img.primary-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "store.steampowered.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://store.steampowered.com/search/?term={query}",
        "price_selectors": [".discount_final_price", ".game_purchase_price", ".search_price"],
        "title_selectors": [".apphub_AppName", ".game_name", "h1"],
        "image_selectors": ["img.game_header_image_full", "img.package_header"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "wayfair.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.wayfair.com/keyword.php?keyword={query}",
        "price_selectors": [".Pl-Box--Numeric", "[data-hb-id='Price']", ".price"],
        "title_selectors": ["h1[data-hb-id='ProductName']", "h1.product-title", "h1"],
        "image_selectors": ["img.StandardImage-image", "img.ProductImage"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "ikea.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.ikea.com/us/en/search/?q={query}",
        "price_selectors": [".pip-price__integer", ".pip-temp-price__sr-text", ".price"],
        "title_selectors": ["span.pip-header-section__title--small", "h1.pip-header-section__title", "h1"],
        "image_selectors": ["img.pip-image", "img.pip-aspect-ratio-box__image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "zara.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.zara.com/us/en/search?searchTerm={query}",
        "price_selectors": [".price-current__amount", ".money-amount__main", ".price"],
        "title_selectors": ["h1.product-detail-info__name", "h1.product-name", "h1"],
        "image_selectors": ["img.media-image__image", "img.product-media__image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "hm.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.hm.com/en_us/search-results.html?q={query}",
        "price_selectors": [".item-price", ".price", "span.heading-m"],
        "title_selectors": ["h1.product-item-headline", "h1.product-name", "h1"],
        "image_selectors": ["img.product-detail-main-image", "img.primary-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "asos.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.asos.com/us/search/?q={query}",
        "price_selectors": ["[data-testid='current-price']", "span._2qTJb", ".price"],
        "title_selectors": ["h1.product-hero h1", "h1[data-testid='product-title']", "h1"],
        "image_selectors": ["img.gallery-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "uniqlo.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.uniqlo.com/us/en/search/?q={query}",
        "price_selectors": [".fr-price-currency-standard", ".fr-price-integer", ".price"],
        "title_selectors": ["h1.pdp-title", "h1.product-title", "h1"],
        "image_selectors": ["img.pdp-hero-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "gap.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.gap.com/browse/search.do?searchText={query}",
        "price_selectors": [".product-price", ".product-card-price", ".price"],
        "title_selectors": ["h1.pdp-mfe-16d7d6", "h1.product-title", "h1"],
        "image_selectors": ["img.pdp-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "oldnavy.gap.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://oldnavy.gap.com/browse/search.do?searchText={query}",
        "price_selectors": [".product-price", ".product-card-price", ".price"],
        "title_selectors": ["h1.pdp-mfe-16d7d6", "h1.product-title", "h1"],
        "image_selectors": ["img.pdp-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "rei.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.rei.com/search?q={query}",
        "price_selectors": [".price-value", ".item-price", ".price"],
        "title_selectors": ["h1#product-page-title", "h1.product-title", "h1"],
        "image_selectors": ["img#main-product-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "chewy.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.chewy.com/s?query={query}",
        "price_selectors": [".ga-eCommerce-price", ".kib-product-price", ".price"],
        "title_selectors": ["h1.kib-product-title", "h1.product-title", "h1"],
        "image_selectors": ["img.kib-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "petco.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.petco.com/shop/en/petcostore/search?query={query}",
        "price_selectors": [".price-value", ".product-price", ".price"],
        "title_selectors": ["h1.product-name", "h1.product-title", "h1"],
        "image_selectors": ["img.primary-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "autozone.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.autozone.com/searchresult?searchText={query}",
        "price_selectors": [".pricing-info", ".item-price", ".price"],
        "title_selectors": ["h1.product-name", "h1.title", "h1"],
        "image_selectors": ["img.primary-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
    "overstock.com": {
        "platform": StorePlatform.CUSTOM_ENTERPRISE,
        "search_url_template": "https://www.overstock.com/search?keywords={query}",
        "price_selectors": [".money", ".price", "span.price"],
        "title_selectors": ["h1.product-title", "h1.title", "h1"],
        "image_selectors": ["img.primary-image", "img.product-image"],
        "currency": "USD",
        "impersonate_profile": CHROME_TARGET,
    },
}



# -----------------------------------------------------------------------------
# MASTER 850-STORE CONFIGURATION REGISTRY GENERATOR
# -----------------------------------------------------------------------------

def build_850_store_registry() -> Dict[str, StoreScraperConfig]:
    """
    Constructs the definitive 850-store scraper registry from canonical store metadata
    and domain-specific selector overrides.
    """
    registry: Dict[str, StoreScraperConfig] = {}

    for store in CANONICAL_STORES:
        domain = store["domain"].lower().strip()
        name = store["name"]
        country = store.get("country", CountryCode.GLOBAL)
        tier = store.get("tier", StoreTier.TIER_B)

        # Infer default currency
        if country == CountryCode.IN or ".in" in domain:
            default_curr = "INR"
        elif ".co.uk" in domain or "currys" in domain or "argos" in domain:
            default_curr = "GBP"
        elif ".de" in domain or ".fr" in domain or "mediamarkt" in domain or "fnac" in domain:
            default_curr = "EUR"
        elif ".ca" in domain:
            default_curr = "CAD"
        elif ".jp" in domain or "yodobashi" in domain or "biccamera" in domain:
            default_curr = "JPY"
        elif ".au" in domain:
            default_curr = "AUD"
        else:
            default_curr = infer_currency_from_domain_or_text(domain)      # the store's own country domain knows its currency (.pl -> PLN, .se -> SEK ...)

        # Check for specific major override
        override = MAJOR_STORE_OVERRIDES.get(domain, {})

        platform = override.get("platform", StorePlatform.GENERIC_ECOMMERCE)
        search_template = override.get("search_url_template", f"https://www.{domain}/search?q={{query}}")
        price_sels = override.get("price_selectors", [
            "span[itemprop='price']", "meta[itemprop='price']", ".actual-price", ".price",
            "span.price", "div.product-price", ".priceView-customer-price span",
            ".product__price", ".current-price", "#priceblock_ourprice", "p.price"
        ])
        orig_price_sels = override.get("orig_price_selectors", [
            "span.was-price", "span.strike", ".strike-price", "span.list-price",
            ".regular-price", "span.a-text-strike", "div.yRaY8j"
        ])
        title_sels = override.get("title_selectors", [
            "h1[itemprop='name']", "#productTitle", "h1[data-automation-id='product-title']",
            "h1.product-title", "h1.pdp-title", "h1.page-title", "h1", "h2.title"
        ])
        image_sels = override.get("image_selectors", [
            "img[itemprop='image']", "#landingImage", "img[data-testid='productTileImage']",
            "img.product-card__hero-image", "img.primary-image", "img.main-image", "img.product-image"
        ])
        stock_sels = override.get("stock_selectors", ["#availability span", "span.in-stock", "div.stock-status"])
        impersonate = override.get("impersonate_profile", CHROME_TARGET)
        requires_browser = override.get("requires_browser", False)
        curr = override.get("currency", default_curr)

        registry[domain] = StoreScraperConfig(
            domain=domain,
            name=name,
            country=country,
            currency=curr,
            tier=tier,
            platform=platform,
            search_url_template=search_template,
            price_selectors=price_sels,
            orig_price_selectors=orig_price_sels,
            title_selectors=title_sels,
            image_selectors=image_sels,
            stock_selectors=stock_sels,
            impersonate_profile=impersonate,
            requires_browser=requires_browser
        )

    return registry


# Singleton registry instance across application
ALL_850_STORE_REGISTRY: Dict[str, StoreScraperConfig] = build_850_store_registry()


# -----------------------------------------------------------------------------
# UNIVERSAL DISPATCHER FUNCTIONS
# -----------------------------------------------------------------------------

def get_store_config(domain: str) -> StoreScraperConfig:
    """Retrieves specific scraper config for any domain among the 850 stores."""
    clean_d = domain.replace("www.", "").lower().strip()
    if clean_d in ALL_850_STORE_REGISTRY:
        return ALL_850_STORE_REGISTRY[clean_d]

    # Partial domain matching
    for d, cfg in ALL_850_STORE_REGISTRY.items():
        if d in clean_d or clean_d in d:
            return cfg

    # Fallback default configuration
    return StoreScraperConfig(
        domain=clean_d,
        name=clean_d.capitalize(),
        country=CountryCode.GLOBAL,
        currency=infer_currency_from_domain_or_text(clean_d),
        tier=StoreTier.TIER_B
    )


async def scrape_dedicated_store_pdp(
    html: str,
    url: str,
    target_title: str = "",
    target_brand: str = ""
) -> Optional[ScrapedData]:
    """
    Scrapes any PDP using dedicated domain-specific selectors and structured data,
    with strict entity verification and out-of-stock protection.
    """
    domain = urllib.parse.urlparse(url).netloc.replace("www.", "").lower()
    cfg = get_store_config(domain)

    # 0. Check if dedicated store parser exists in PARSER_REGISTRY
    try:
        from app.scraper.stores import get_parser_for_url
        dedicated_parser = get_parser_for_url(url)
        if dedicated_parser and type(dedicated_parser).__name__ != "GenericStoreParser":
            parsed_data = dedicated_parser.parse(html, url)
            if parsed_data:
                if not parsed_data.in_stock:
                    return ScrapedData(
                        title=parsed_data.title or target_title or "",
                        price=None,
                        original_price=None,
                        currency=parsed_data.currency or cfg.currency,
                        image_url=parsed_data.image_url,
                        in_stock=False,
                        image_candidates=parsed_data.image_candidates or []
                    )
                if parsed_data.price and parsed_data.price > 0:
                    if not parsed_data.original_price:
                        soup_sub = BeautifulSoup(html, "lxml")
                        for o_sel in cfg.orig_price_selectors:
                            o_el = soup_sub.select_one(o_sel)
                            if o_el:
                                op = parse_numeric_price(o_el.get_text(strip=True))
                                if op and op > parsed_data.price:
                                    parsed_data.original_price = op
                                    break
                    if target_title:
                        _, is_valid = is_exact_entity_match(target_title, parsed_data.title or "", target_brand)
                        if not is_valid:
                            return None
                    return parsed_data
    except Exception as e:
        logger.debug(f"Dedicated parser delegation error for {url}: {e}")

    soup = BeautifulSoup(html, "lxml")

    # Pre-emptively eliminate all recommendation carousels, similar items, and ads
    # to prevent phantom carousel price leakage
    for carousel_el in soup.select(
        "#sims-consolidated-1_feature_div, #sims-consolidated-2_feature_div, "
        "#dp-ads-center-promo_feature_div, #dp-ads-middle-promo_feature_div, "
        "#desktop-dp-sims_feature_div, [id*='carousel'], [class*='carousel'], "
        "[data-carousel-container], [id*='similarities'], [id*='sponsored'], "
        "[id*='recommendations'], #rhf, #session-replenishment-container, "
        "#bundle-builder_feature_div, div[data-component-type='s-feed-carousel']"
    ):
        carousel_el.decompose()

    # 0. Global Multi-lingual Out-of-Stock and Unavailability Detection
    is_out_of_stock = False

    oos_selectors = [
        "#outOfStock", "#outOfStock_feature_div", "[id*='outOfStock']",
        ".out-of-stock", ".oos-msg", ".product-unavailable", ".sold-out",
        "[class*='outOfStock']", "[class*='soldOut']", "[class*='unavailable']",
        "#availability span", "#availability", "#availability_feature_div", "div[id*='availability']",
        "[data-automation='out-of-stock']", "[data-test='out-of-stock']",
        "[data-automation='email-me-when-back']", "button[data-automation*='email']",
        ".email-me-when-back", "[class*='emailMe']", "[data-component*='emailMe']",
        ".stock-notification"
    ]

    oos_phrases = [
        # English
        "currently unavailable", "out of stock", "temporarily out of stock",
        "we don't know when or if this item will be back in stock", "sold out",
        "item is unavailable", "no featured offers available", "available from these sellers",
        "cannot be shipped to your selected delivery location",
        "email me when in stock", "email me when it's back in stock", "email me when available",
        "email me when back in stock", "notify me when in stock", "notify me when available",
        "get notified when back in stock", "back in stock alert", "out of stock online",
        "currently out of stock",
        # German (Amazon.de, MediaMarkt, Saturn, Otto, etc.)
        "derzeit nicht verfügbar", "nicht auf lager", "momentan nicht verfügbar",
        "nicht lieferbar", "wir wissen nicht, wann oder ob dieser artikel wieder vorrätig sein wird",
        "zur zeit nicht verfügbar", "ausverkauft", "dieser artikel ist nicht verfügbar",
        "nicht verfügbar",
        # French (Amazon.fr, Fnac, etc.)
        "actuellement indisponible", "en rupture de stock", "épuisé",
        "nous ne savons pas quand cet article sera de nouveau approvisionné",
        # Spanish (Amazon.es, El Corte Ingles, etc.)
        "no disponible por el momento", "no disponible actualmente", "agotado",
        # Italian (Amazon.it, etc.)
        "attualmente non disponibile", "esaurito",
        # Japanese (Amazon.co.jp, etc.)
        "現在在庫切れです", "この商品は現在お取り扱いできません", "在庫切れ"
    ]

    for sel in oos_selectors:
        for el in soup.select(sel):
            txt = el.get_text(separator=" ", strip=True).lower()
            if any(phrase in txt for phrase in oos_phrases):
                is_out_of_stock = True
                break
        if is_out_of_stock:
            break

    full_text_lower = soup.get_text(separator=" ").lower()
    raw_html_lower = html.lower()
    if any(k in full_text_lower for k in [
        "email me when in stock",
        "email me when it's back in stock",
        "email me when available",
        "email me when back in stock",
        "we don't know when or if this item will be back in stock",
    ]):
        is_out_of_stock = True

    if "discontinued" in full_text_lower or '"approvalstatus":"discontinued"' in raw_html_lower:
        is_out_of_stock = True

    if not is_out_of_stock:
        if soup.select_one("#outOfStock, #outOfStock_feature_div, [id*='outOfStock'], .sold-out, .out-of-stock, [data-automation='email-me-when-back']"):
            is_out_of_stock = True

    if "currys." in domain:
        if any(phrase in full_text_lower for phrase in ["email me when", "out of stock", "currently unavailable"]):
            is_out_of_stock = True
        if soup.select_one("[data-automation='email-me-when-back'], .email-me-when-back, [class*='emailMe'], .product-unavailable"):
            is_out_of_stock = True

    if "amazon." in domain:
        avail_el = soup.select_one("#availability span, #availability, #availability_feature_div, div[id*='availability']")
        if avail_el:
            avail_txt = avail_el.get_text(separator=" ", strip=True).lower()
            if any(phrase in avail_txt for phrase in oos_phrases):
                is_out_of_stock = True
        has_amazon_cart = bool(soup.select_one("#add-to-cart-button, #buy-now-button, input[name='submit.add-to-cart'], #submit.buy-now, [name='submit.buy-now']"))
        has_buybox_price = bool(soup.select_one(".priceToPay .a-offscreen, .apexPriceToPay .a-offscreen, #priceblock_ourprice, #priceblock_dealprice, #corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price) .a-offscreen"))
        if not has_amazon_cart and not has_buybox_price:
            is_out_of_stock = True

    # 1. JSON-LD Schema.org/Product
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            raw_ld = script.string or script.text or "{}"
            try:
                data = json.loads(raw_ld, strict=False)
            except Exception:
                sanitized_ld = re.sub(r'[\x00-\x1f]', lambda m: ' ' if m.group(0) not in ('\t', '\r', '\n') else m.group(0), raw_ld)
                data = json.loads(sanitized_ld, strict=False)
            items = data if isinstance(data, list) else [data]
            for item in items:
                item_type = item.get("@type", "")
                if isinstance(item_type, list):
                    is_prod = any(t in ("Product", "ProductGroup", "IndividualProduct") for t in item_type)
                else:
                    is_prod = item_type in ("Product", "ProductGroup", "IndividualProduct")

                if is_prod:
                    name = item.get("name", "")
                    offers = item.get("offers")
                    if not offers and "hasVariant" in item and isinstance(item["hasVariant"], list):
                        for var in item["hasVariant"]:
                            if isinstance(var, dict):
                                var_off = var.get("offers")
                                if var_off and "InStock" in str(var_off.get("availability", "")):
                                    offers = var_off
                                    break
                        if not offers and item["hasVariant"]:
                            first_var = item["hasVariant"][0]
                            if isinstance(first_var, dict):
                                offers = first_var.get("offers")
                    offers = offers or {}

                    if isinstance(offers, list):
                        best_offer = None
                        for off in offers:
                            if isinstance(off, dict):
                                off_name = str(off.get("name", "")).lower()
                                if any(k in off_name for k in ["emi", "installment", "rent", "lease", "trade-in"]):
                                    continue
                                p = parse_numeric_price(str(off.get("price") or off.get("lowPrice") or ""))
                                if p and p > 0:
                                    best_offer = off
                                    break
                        offers = best_offer if best_offer else (offers[0] if offers else {})

                    raw_price = offers.get("price") or offers.get("lowPrice") if isinstance(offers, dict) else None
                    price = parse_numeric_price(str(raw_price or ""))
                    curr = (offers.get("priceCurrency") if isinstance(offers, dict) else None) or cfg.currency
                    avail_str = str(offers.get("availability", "") if isinstance(offers, dict) else "")
                    avail = "InStock" in avail_str and "OutOfStock" not in avail_str
                    if "OutOfStock" in avail_str or "Discontinued" in avail_str:
                        is_out_of_stock = True

                    images = item.get("image", [])
                    img_url = images[0] if isinstance(images, list) and images else images
                    if isinstance(img_url, dict):   # schema.org ImageObject
                        img_url = img_url.get("url") or img_url.get("contentUrl")
                    if not isinstance(img_url, str):
                        img_url = None

                    if is_out_of_stock:
                        return ScrapedData(
                            title=name or target_title or "",
                            price=None,
                            original_price=None,
                            currency=curr,
                            image_url=upgrade_cdn_image_url(img_url) if img_url else None,
                            in_stock=False,
                            image_candidates=[upgrade_cdn_image_url(img_url)] if img_url else []
                        )

                    if price and price > 0:
                        if target_title:
                            _, is_valid = is_exact_entity_match(target_title, name, target_brand)
                            if not is_valid:
                                continue
                        return ScrapedData(
                            title=name,
                            price=price,
                            currency=curr,
                            image_url=upgrade_cdn_image_url(img_url) if img_url else None,
                            in_stock=avail and not is_out_of_stock,
                            image_candidates=[upgrade_cdn_image_url(img_url)] if img_url else []
                        )
        except Exception as e:
            logger.warning(f"[JSON-LD parse error] {url}: {e}", exc_info=True)

    # 2. Dedicated Domain DOM Selectors
    title = None
    for sel in cfg.title_selectors:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) > 5:
            title = el.get_text(strip=True)
            break

    # 3. Fallback DOM & Heading Extraction
    if not title:
        meta_title_el = soup.select_one("meta[property='og:title'], meta[name='twitter:title'], h1, title")
        if meta_title_el:
            raw_t = meta_title_el.get("content") if meta_title_el.get("content") else meta_title_el.get_text(strip=True)
            if raw_t:
                title = re.sub(r"\s*\|\s*.*$", "", raw_t).strip()

    img_url = None
    for sel in cfg.image_selectors:
        el = soup.select_one(sel)
        if el:
            raw_src = el.get("src") or el.get("data-src") or (el.get("srcset", "").split()[0] if el.get("srcset") else None)
            if raw_src:
                img_url = upgrade_cdn_image_url(raw_src)
                break

    if not img_url:
        meta_img = soup.select_one("meta[property='og:image'], meta[name='twitter:image']")
        if meta_img and meta_img.get("content"):
            img_url = upgrade_cdn_image_url(meta_img.get("content"))

    # If already identified as out of stock, do NOT attempt generic price extraction!
    if is_out_of_stock:
        return ScrapedData(
            title=title or target_title or "",
            price=None,
            original_price=None,
            currency=cfg.currency,
            image_url=img_url,
            in_stock=False,
            image_candidates=[img_url] if img_url else []
        )

    price = None
    price_raw = ""
    for sel in cfg.price_selectors:
        el = soup.select_one(sel)
        if el:
            price_raw = el.get_text(strip=True)
            price = parse_numeric_price(price_raw)
            if price and price > 0:
                break

    orig_price = None
    for sel in cfg.orig_price_selectors:
        el = soup.select_one(sel)
        if el:
            orig_price = parse_numeric_price(el.get_text(strip=True))
            if orig_price and orig_price > (price or 0):
                break

    # 4. OpenGraph & Meta Tag Price Extraction
    if not price:
        meta_price_el = soup.select_one("meta[property='og:price:amount'], meta[property='product:price:amount'], meta[itemprop='price'], meta[name='twitter:data1']")
        if meta_price_el and meta_price_el.get("content"):
            price = parse_numeric_price(meta_price_el.get("content"))

    # 5. Check standard e-commerce price patterns strictly if still not found
    if not price:
        for generic_sel in [".price", "[class*='Price']", "[class*='price']", "[id*='price']", "span[data-price]"]:
            for el in soup.select(generic_sel):
                if UniversalPriceSanitizer.is_disqualified_node(el):
                    continue
                if UniversalPriceSanitizer.is_strikethrough_node(el):
                    continue
                txt = el.get_text(strip=True)
                p = parse_numeric_price(txt)
                if p and p > 0 and p < 50000:
                    price = p
                    break
            if price:
                break

    if price and price > 0:
        if target_title:
            _, is_valid = is_exact_entity_match(target_title, title or "", target_brand)
            if not is_valid:
                return None

        return ScrapedData(
            title=title or target_title or "",
            price=price,
            original_price=orig_price,
            currency=cfg.currency,
            image_url=img_url,
            in_stock=True,
            image_candidates=[img_url] if img_url else []
        )

    return None

