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


class MagentoUniversalParser(BaseStoreParser):
    """
    Universal selector and schema engine for 100+ Magento & Adobe Commerce enterprise stores.
    Extracts price-box data-price-amount, old-price containers, and stock status.
    """

    def __init__(self, domain: str = "magento.store"):
        super().__init__(domain=domain)

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)
        currency = infer_currency_from_domain_or_text(self.domain)

        # Check Magento x-magento-init JSON
        soup = BeautifulSoup(html, "lxml")
        scripts = soup.find_all("script", type="text/x-magento-init")
        for sc in scripts:
            if sc.string and "priceConfig" in sc.string:
                try:
                    payload = json.loads(sc.string.strip(), strict=False)
                    for v in payload.values():
                        if isinstance(v, dict) and "[data-role=priceBox]" in v:
                            cfg = v["[data-role=priceBox]"].get("priceBox", {}).get("jsonConfig", {})
                            prices = cfg.get("prices", {})
                            fp = prices.get("finalPrice", {}).get("amount")
                            op = prices.get("oldPrice", {}).get("amount")

                            if fp is not None and not data.price:
                                data.price = UniversalPriceSanitizer.parse_numeric_price(fp, currency=currency, domain=self.domain, source_type="embedded_state")
                            if op is not None and not data.original_price:
                                data.original_price = UniversalPriceSanitizer.parse_numeric_price(op, currency=currency, domain=self.domain, source_type="embedded_state")
                except Exception:
                    logger.debug("magento_universal._parse_embedded_js: ignored error", exc_info=True)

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
            title_el = soup.select_one("h1.page-title span, h1.product-name, .page-title h1, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            # 1. Check for special / final price first
            price_el = soup.select_one(
                "span[data-price-type='finalPrice'] .price, [data-price-type='finalPrice'] span.price, "
                ".special-price .price, .product-info-price .special-price .price"
            )
            if not price_el:
                # 2. Check for non-old prices
                for el in soup.select(".price-box .price, .product-info-price .price, [itemprop='price']"):
                    if not el.find_parent(class_="old-price") and not el.find_parent(attrs={"data-price-type": "oldPrice"}):
                        price_el = el
                        break

            if price_el:
                raw_p = price_el.get("content") or price_el.get_text(strip=True)
                data.price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=self.domain, source_type="dom")

        if not data.original_price:
            was_el = soup.select_one(
                "span[data-price-type='oldPrice'] .price, .old-price .price, "
                ".price-box .old-price .price, .price-box del .price, [data-price-type='oldPrice']"
            )
            if was_el:
                raw_w = was_el.get_text(strip=True)
                data.original_price = UniversalPriceSanitizer.parse_numeric_price(raw_w, currency=currency, domain=self.domain, source_type="dom")

        # Validate price / MSRP
        if data.price:
            data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)

        if not data.image_url:
            img_el = soup.select_one(".gallery-placeholder img, .fotorama__img, .product.media img")
            if img_el:
                src = img_el.get("src") or img_el.get("data-src")
                if src:
                    data.image_url = upgrade_cdn_image_url(src)
