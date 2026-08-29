import json
import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url


class WooCommerceUniversalParser(BaseStoreParser):
    """
    Universal selector and schema engine for 250+ WooCommerce & WordPress-powered stores.
    Extracts native WooCommerce product tables, ins/del pricing tags, and stock classes.
    """

    def __init__(self, domain: str = "woocommerce.store"):
        super().__init__(domain=domain)

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)
        currency = infer_currency_from_domain_or_text(self.domain)

        # Check JSON-LD
        from app.scraper.jsonld_extractor import extract_schema_jsonld
        j_data = extract_schema_jsonld(html, data.url)
        if j_data and j_data.price:
            if not data.title:
                data.title = j_data.title
            if not data.price:
                data.price = j_data.price
            if not data.original_price and j_data.original_price:
                data.original_price = j_data.original_price
            if not data.image_url and j_data.image_url:
                data.image_url = j_data.image_url
            if j_data.currency:
                data.currency = j_data.currency

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        currency = infer_currency_from_domain_or_text(self.domain)

        if not data.title:
            title_el = soup.select_one("h1.product_title, h1.entry-title, .product-title h1, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            # 1. Check <ins> element for active sale price
            price_el = soup.select_one("p.price ins .woocommerce-Price-amount, ins .woocommerce-Price-amount, .single_variation_wrap ins .woocommerce-Price-amount, .wc-block-components-product-price ins")
            if not price_el:
                # 2. Check for non-del price amounts
                for el in soup.select("p.price .woocommerce-Price-amount, .woocommerce-Price-amount, [itemprop='price']"):
                    if not el.find_parent("del"):
                        price_el = el
                        break

            if price_el:
                raw_p = price_el.get("content") or price_el.get_text(strip=True)
                data.price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=self.domain, source_type="dom")

        if not data.original_price:
            was_el = soup.select_one(
                "p.price del .woocommerce-Price-amount, del .woocommerce-Price-amount, "
                ".wc-block-components-product-price del, del .woocommerce-Price-amount bdi"
            )
            if was_el:
                raw_w = was_el.get_text(strip=True)
                data.original_price = UniversalPriceSanitizer.parse_numeric_price(raw_w, currency=currency, domain=self.domain, source_type="dom")

        # Validate price / MSRP
        if data.price:
            data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)

        if not data.image_url:
            img_el = soup.select_one(
                ".woocommerce-product-gallery__image img, .wp-post-image, "
                ".product-images img, img[data-large_image]"
            )
            if img_el:
                src = img_el.get("data-large_image") or img_el.get("src") or img_el.get("data-src")
                if src:
                    data.image_url = upgrade_cdn_image_url(src)

        # Stock check
        stock_el = soup.select_one("p.stock")
        if stock_el:
            txt = stock_el.get_text(strip=True).lower()
            if "out of stock" in txt or "backorder" in txt:
                data.in_stock = False
