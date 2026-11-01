import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class RelianceDigitalParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Reliance Digital India (reliancedigital.in).
    Extracts authentic titles, prices, MRPs, high-resolution CDN images, and stock availability.
    """

    def __init__(self):
        super().__init__(domain="reliancedigital.in")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
        if m:
            try:
                state = json.loads(m.group(1))
                prod = state.get("product", {}).get("data", {}) or state.get("pdp", {})
                if prod:
                    if not data.title:
                        data.title = prod.get("name") or prod.get("title")
                    p = parse_numeric_price(str(prod.get("offerPrice") or prod.get("price")))
                    if p and not data.price:
                        data.price = p
                    orig = parse_numeric_price(str(prod.get("mrp") or prod.get("originalPrice")))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                    if "images" in prod and isinstance(prod["images"], list):
                        for im in prod["images"]:
                            if isinstance(im, dict) and "url" in im:
                                data.image_candidates.append(im["url"])
                            elif isinstance(im, str):
                                data.image_candidates.append(im)
            except Exception:
                logger.debug("reliancedigital._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.pdp__title, h1[data-testid='pdp-title'], h1.product-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.pdp__offerPrice, span.pdp-price, span.new-price, span.text-red-500")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one("span.pdp__mrp, span.old-price, span.line-through")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.pdp__heroImage, img.product-image, img[data-testid='pdp-hero-image']")
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")

        from app.scraper.stock_signals import page_says_unavailable      # visible wording and no active add-to-cart: scripts, hidden templates and "Sold by" labels do not count
        if page_says_unavailable(soup, ("out of stock", "sold out", "currently unavailable")):
            data.in_stock = False

        data.currency = "INR"
