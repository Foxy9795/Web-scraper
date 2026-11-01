import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class GameStopParser(BaseStoreParser):
    """
    Dedicated selector and state parser for GameStop (gamestop.com).
    Parses authentic titles, prices, MRP / Was prices, conditions (New, Refurbished), and stock availability.
    """

    def __init__(self):
        super().__init__(domain="gamestop.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        # 1. Check embedded Product JSON / window.__INITIAL_STATE__ / productData
        m_prod = re.search(r'productData\s*=\s*({.*?});', html, re.DOTALL)
        if m_prod:
            try:
                p_json = json.loads(m_prod.group(1))
                if not data.title and "name" in p_json:
                    data.title = p_json["name"]
                if not data.price and "price" in p_json:
                    data.price = parse_numeric_price(str(p_json["price"]))
                if not data.original_price and "originalPrice" in p_json:
                    orig = parse_numeric_price(str(p_json["originalPrice"]))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                if "images" in p_json and isinstance(p_json["images"], list):
                    for im in p_json["images"]:
                        if isinstance(im, str) and im.startswith("http"):
                            data.image_candidates.append(im)
            except Exception:
                logger.debug("gamestop._parse_embedded_js: ignored error", exc_info=True)

        # 2. Check JSON-LD in HTML for GameStop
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
                logger.debug("gamestop._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        # 1. Product Title
        if not data.title:
            title_el = soup.select_one("h1.product-name, h1.product-title, h1[data-product-name], h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        # 2. Current Selling Price
        if not data.price:
            price_el = soup.select_one(".primary-price-container span.actual-price, .actual-price, span.price-value, span[itemprop='price'], div.product-price span")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_p)
                if m:
                    data.price = float(m.group(1).replace(",", ""))
                else:
                    data.price = parse_numeric_price(raw_p)

        # 3. Original List Price (MRP / Was Price)
        if not data.original_price:
            was_el = soup.select_one(".strike-price, span.strike-price, .strike-through, .original-price, span.old-price, .was-price, span.list-price")
            if was_el:
                raw_was = was_el.get_text(strip=True)
                m_w = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_was)
                if m_w:
                    orig_val = float(m_w.group(1).replace(",", ""))
                    if data.price and orig_val > data.price:
                        data.original_price = orig_val

        # 4. Hero Image
        if not data.image_url:
            img_el = soup.select_one("img.primary-image, img.product-image, img[data-image-index='0'], .product-carousel img")
            if img_el:
                src = img_el.get("src") or img_el.get("data-src")
                if src:
                    data.image_url = src
                    data.image_candidates.append(src)

        # 5. Availability
        from app.scraper.stock_signals import page_says_unavailable      # visible wording and no active add-to-cart: scripts, hidden templates and "Sold by" labels do not count
        if page_says_unavailable(soup, ("out of stock", "currently unavailable", "sold out")):
            data.in_stock = False
