import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class TataCliqParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Tata CLiQ India (tatacliq.com).
    Extracts authentic titles, prices, MRPs, images, and brand telemetry.
    """

    def __init__(self):
        super().__init__(domain="tatacliq.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
        if m:
            try:
                state = json.loads(m.group(1))
                prod = state.get("productDetails", {}) or state.get("pdp", {})
                if prod:
                    if not data.title:
                        data.title = prod.get("productTitle") or prod.get("productName")
                    price_info = prod.get("price", {})
                    p = parse_numeric_price(str(price_info.get("sellingPrice") or price_info.get("priceFormatted")))
                    if p and not data.price:
                        data.price = p
                    orig = parse_numeric_price(str(price_info.get("mrpPrice") or price_info.get("mrpFormatted")))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                    if "galleryImages" in prod and isinstance(prod["galleryImages"], list):
                        for im in prod["galleryImages"]:
                            if isinstance(im, dict) and "galleryUrl" in im:
                                data.image_candidates.append(im["galleryUrl"])
            except Exception:
                logger.debug("tatacliq._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.ProductDetailsMainCard__productName, h1.product-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("h3.ProductDescriptionPage__price, span.ProductDetailsMainCard__price, span.price")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one("span.ProductDescriptionPage__mrp, span.ProductDetailsMainCard__mrp")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.ProductDetailsMainCard__productImage, img.pdp-main-image")
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")

        from app.scraper.stock_signals import page_says_unavailable      # visible wording and no active add-to-cart: scripts, hidden templates and "Sold by" labels do not count
        if page_says_unavailable(soup, ("out of stock", "sold out")):
            data.in_stock = False

        data.currency = "INR"
