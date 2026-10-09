import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class CurrysParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Currys UK (currys.co.uk).
    Extracts authentic titles, GBP prices, MRP savings, high-res images, and stock availability.
    """

    def __init__(self):
        super().__init__(domain="currys.co.uk")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        m_jsonld = re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.DOTALL | re.IGNORECASE)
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
                        if "outofstock" in avail or "soldout" in avail:
                            data.in_stock = False
                            data.price = None
                            data.original_price = None
                    if not data.image_url and "image" in payload:
                        im = payload["image"]
                        data.image_url = im if isinstance(im, str) else (im[0] if isinstance(im, list) else None)
            except Exception:
                logger.debug("currys._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.product-title, h1[data-product='name'], h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.current-price, span[data-product='price'], div.product-price span")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"£\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one("span.was-price, span.previous-price, span.strike")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"£\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.product-image, img.main-image, img[data-component='product-image']")
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")

        # Currys-specific Out-of-Stock and Back-in-Stock Alert Detection
        text_lower = soup.get_text(separator=" ").lower()
        has_oos_phrase = any(phrase in text_lower for phrase in [
            "out of stock",
            "currently unavailable",
            "email me when it's back in stock",
            "email me when in stock",
            "email me when available",
            "email me when back in stock",
            "notify me when available",
            "notify me when in stock",
        ])
        has_oos_element = bool(soup.select_one(
            "[data-automation='email-me-when-back'], button[data-automation*='email'], "
            ".email-me-when-back, [class*='emailMe'], .product-unavailable, "
            "[data-component*='emailMe'], .stock-notification, .out-of-stock"
        ))

        if has_oos_phrase or has_oos_element:
            data.in_stock = False
            data.price = None
            data.original_price = None

        data.currency = "GBP"

