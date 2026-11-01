import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class MyntraParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Myntra India (myntra.com).
    Extracts authentic titles, selling prices, MRPs, high-resolution fashion images, and sizes.
    """

    def __init__(self):
        super().__init__(domain="myntra.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        m = re.search(r'window\.__myx\s*=\s*({.*?});', html, re.DOTALL)
        if m:
            try:
                state = json.loads(m.group(1))
                pdp = state.get("pdpData", {})
                if pdp:
                    if not data.title:
                        name = pdp.get("name", "")
                        brand = pdp.get("brand", {}).get("name", "")
                        data.title = f"{brand} {name}".strip() if brand else name
                    price_info = pdp.get("price", {})
                    p = parse_numeric_price(str(price_info.get("discounted") or price_info.get("mrp")))
                    if p and not data.price:
                        data.price = p
                    orig = parse_numeric_price(str(price_info.get("mrp")))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                    media = pdp.get("media", {}).get("albums", [])
                    if media and isinstance(media, list):
                        for alb in media:
                            for im in alb.get("images", []):
                                if isinstance(im, dict) and "src" in im:
                                    data.image_candidates.append(im["src"])
            except Exception:
                logger.debug("myntra._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.pdp-title, h1.pdp-name, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.pdp-price strong, span.pdp-price, div.pdp-price")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one("span.pdp-mrp s, span.pdp-mrp, span.pdp-discount")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("div.image-grid-image, img.image-grid-image")
            if img_el:
                style = img_el.get("style", "")
                m_bg = re.search(r'url\(["\']?(.*?)["\']?\)', style)
                if m_bg:
                    data.image_url = m_bg.group(1)
                else:
                    data.image_url = img_el.get("src")

        from app.scraper.stock_signals import page_says_unavailable      # visible wording and no active add-to-cart: scripts, hidden templates and "Sold by" labels do not count
        if page_says_unavailable(soup, ("out of stock", "sold out")):
            data.in_stock = False

        data.currency = "INR"
