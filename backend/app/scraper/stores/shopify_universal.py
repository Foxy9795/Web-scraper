import json
import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url
import logging
logger = logging.getLogger(__name__)


class ShopifyUniversalParser(BaseStoreParser):
    """
    Universal selector and schema engine for 500+ Shopify-powered online stores.
    Extracts native product JSON, Shopify variant trees, Was-prices, and live inventory.
    """

    def __init__(self, domain: str = "myshopify.com"):
        super().__init__(domain=domain)

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        # Check live currency from ShopifyAnalytics
        m_curr = re.search(r'ShopifyAnalytics\.meta\.currency\s*=\s*[\x27\x22]([A-Z]{3})[\x27\x22]', html)
        if m_curr:
            currency = m_curr.group(1).upper()
            data.currency = currency
        else:
            currency = data.currency or infer_currency_from_domain_or_text(self.domain)

        # 1. Check schema JSON-LD (most reliable for authentic currency and selling price)
        from app.scraper.jsonld_extractor import extract_schema_jsonld
        j_data = extract_schema_jsonld(html, data.url)
        if j_data and j_data.price:
            data.title = j_data.title or data.title
            data.price = j_data.price
            if j_data.original_price:
                data.original_price = j_data.original_price
            if j_data.image_url:
                data.image_url = j_data.image_url
            if j_data.currency:
                data.currency = j_data.currency
                currency = j_data.currency
            data.in_stock = j_data.in_stock

        # 2. Check window.ShopifyAnalytics / product JSON variable if price not yet resolved
        if not data.price:
            m_prod = re.search(r'(?:var\s+product\s*=|window\.__product\s*=|"product":\s*)({.*?});', html, re.DOTALL)
            if m_prod:
                try:
                    p_json = json.loads(m_prod.group(1))
                    if not data.title and "title" in p_json:
                        data.title = p_json["title"]

                    variants = p_json.get("variants", [])
                    if variants and isinstance(variants, list):
                        v_chosen = next((v for v in variants if v.get("available")), variants[0])
                        p_val = v_chosen.get("price")
                        if p_val and not data.price:
                            data.price = UniversalPriceSanitizer.parse_numeric_price(p_val, currency=currency, domain=self.domain, source_type="shopify_variant")

                        c_val = v_chosen.get("compare_at_price")
                        if c_val and not data.original_price:
                            data.original_price = UniversalPriceSanitizer.parse_numeric_price(c_val, currency=currency, domain=self.domain, source_type="shopify_variant")

                        data.in_stock = any(bool(v.get("available", False)) for v in variants) if variants else bool(v_chosen.get("available", True))
                        data.sku = str(v_chosen.get("sku", "")) if v_chosen.get("sku") else None

                    if "images" in p_json and isinstance(p_json["images"], list):
                        for im in p_json["images"]:
                            if isinstance(im, str):
                                im_url = f"https:{im}" if im.startswith("//") else im
                                data.image_candidates.append(upgrade_cdn_image_url(im_url))
                        if data.image_candidates and not data.image_url:
                            data.image_url = data.image_candidates[0]
                except Exception:
                    logger.debug("shopify_universal._parse_embedded_js: ignored error", exc_info=True)

        if not data.price:
            super()._parse_embedded_js(html, data)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        currency = infer_currency_from_domain_or_text(self.domain)

        if not data.title:
            title_el = soup.select_one("h1.product__title, h1.product-title, h1.product-single__title, .product-title h1, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one(
                ".price-item--sale, span.price__current, span.product-price, span[data-product-price], "
                ".price__sale .price-item, .product-single__price, span.price, [itemprop='price']"
            )
            if price_el:
                raw_p = price_el.get("content") or price_el.get_text(strip=True)
                data.price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=self.domain, source_type="dom")

        if not data.original_price:
            was_el = soup.select_one(".price-item--regular s, span.price__compare, s.product-price--compare, .price__sale .price-item--regular, s.was-price")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                data.original_price = UniversalPriceSanitizer.parse_numeric_price(raw_w, currency=currency, domain=self.domain, source_type="dom")

        # Validate price / MSRP
        if data.price:
            data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)

        if not data.image_url:
            img_el = soup.select_one(".product__media img, .product-single__photo img, .product-featured-image, img[data-main-image]")
            if img_el:
                src = img_el.get("src") or img_el.get("data-src") or img_el.get("srcset")
                if src:
                    if "," in src:
                        src = src.split(",")[-1].split(" ")[0].strip()
                    im_url = f"https:{src}" if src.startswith("//") else src
                    data.image_url = upgrade_cdn_image_url(im_url)
