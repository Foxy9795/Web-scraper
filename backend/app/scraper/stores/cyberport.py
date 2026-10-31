"""
Dedicated parser for Cyberport Germany (cyberport.de).
Extracts authentic German EUR pricing, availability, and product details.
"""

import json
import logging
import re
from bs4 import BeautifulSoup
from typing import Optional
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price

logger = logging.getLogger("pricehound.stores.cyberport")


class CyberportParser(BaseStoreParser):
    def __init__(self):
        super().__init__(domain="cyberport.de")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        # 1. Parse JSON-LD Product schema
        m_jsonld = re.findall(
            r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            html,
            re.DOTALL | re.IGNORECASE,
        )
        for block in m_jsonld:
            try:
                payload = json.loads(block.strip())
                if isinstance(payload, list):
                    payload = payload[0] if payload else {}
                if payload.get("@type") in ("Product", "IndividualProduct"):
                    if not data.title and "name" in payload:
                        data.title = payload["name"]
                    offers = payload.get("offers", {})
                    if isinstance(offers, list):
                        offers = offers[0] if offers else {}
                    if isinstance(offers, dict):
                        p_val = offers.get("price")
                        if p_val and not data.price:
                            data.price = parse_numeric_price(str(p_val))
                        avail = str(offers.get("availability", "")).lower()
                        if any(oos in avail for oos in ("outofstock", "soldout", "discontinued")):
                            data.in_stock = False
                            data.stock_status = "out_of_stock"
                        elif "instock" in avail:
                            data.in_stock = True
                            data.stock_status = "in_stock"
                    if not data.image_url and "image" in payload:
                        im = payload["image"]
                        data.image_url = im if isinstance(im, str) else (im[0] if isinstance(im, list) else None)
            except Exception:
                logger.debug("cyberport json-ld parse error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        # 2. Title
        if not data.title:
            title_el = soup.select_one("h1[data-test-id='product-title'], h1.product-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        # 3. Price
        if not data.price:
            price_el = soup.select_one(
                "div[data-test-id='product-price'], span[data-test-id='product-price'], "
                "[data-test-id='product-details-price'], .product-price, .price"
            )
            if price_el:
                p_text = price_el.get_text(strip=True)
                p = parse_numeric_price(p_text)
                if p and p > 0:
                    data.price = p

        data.currency = data.currency or "EUR"

        # 4. Stock
        avail_el = soup.select_one("[data-test-id='delivery-status'], .delivery-status, .availability")
        if avail_el:
            txt = avail_el.get_text(strip=True).lower()
            if any(w in txt for w in ("nicht lieferbar", "ausverkauft", "derzeit nicht", "nicht auf lager")):
                data.in_stock = False
                data.stock_status = "out_of_stock"
            elif any(w in txt for w in ("sofort verfügbar", "auf lager", "lieferbar")):
                data.in_stock = True
                data.stock_status = "in_stock"
