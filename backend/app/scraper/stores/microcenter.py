import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class MicroCenterParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Micro Center (microcenter.com).
    Extracts authentic titles, prices, original list prices, SKU/part numbers, and in-store stock availability.
    """

    def __init__(self):
        super().__init__(domain="microcenter.com")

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
                    if not data.image_url and "image" in payload:
                        im = payload["image"]
                        data.image_url = im if isinstance(im, str) else (im[0] if isinstance(im, list) else None)
            except Exception:
                logger.debug("microcenter._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1 span[data-name], h1.product-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("#pricing, span[itemprop='price'], .price span, span.price")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one(".original-price, .strike, span.savings span")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.productImageZoom, img.main-image, img[data-zoom-image]")
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")

        from app.scraper.stock_signals import page_says_unavailable      # visible wording and no active add-to-cart: scripts, hidden templates and "Sold by" labels do not count
        if page_says_unavailable(soup, ("out of stock", "sold out", "currently unavailable")):
            data.in_stock = False

        data.currency = "USD"
