import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
import logging
logger = logging.getLogger(__name__)


class CromaParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Croma India (croma.com).
    Extracts authentic titles, selling prices, MRPs, high-res images, and stock availability.
    """

    def __init__(self):
        super().__init__(domain="croma.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        # 1. Check window.__INITIAL_STATE__ or PDP JSON
        m = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
        if m:
            try:
                state = json.loads(m.group(1))
                pdp = state.get("pdp", {}).get("productDetails", {}) or state.get("product", {})
                if pdp:
                    if not data.title:
                        data.title = pdp.get("name") or pdp.get("title")
                    p_info = pdp.get("price", {})
                    p = parse_numeric_price(str(p_info.get("sellingPrice") or p_info.get("finalPrice") or p_info.get("amount")))
                    if p and not data.price:
                        data.price = p
                    orig = parse_numeric_price(str(p_info.get("mrp") or p_info.get("originalPrice")))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                    if "images" in pdp and isinstance(pdp["images"], list):
                        for im in pdp["images"]:
                            if isinstance(im, dict) and "url" in im:
                                data.image_candidates.append(im["url"])
                            elif isinstance(im, str):
                                data.image_candidates.append(im)
            except Exception:
                logger.debug("croma._parse_embedded_js: ignored error", exc_info=True)

        # 2. Check JSON-LD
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
                logger.debug("croma._parse_embedded_js: ignored error", exc_info=True)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.pd-title, h1.pdp-title, h1[data-testid='pdp-title'], h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.amount, span.pdp-cp, span.new-price, span[data-testid='new-price']")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one("span.old-price, span.mrp, span.pdp-mrp, span[data-testid='old-price']")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"₹\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.pdp-image, img[data-testid='pdp-image'], .main-img-container img")
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")

        from app.scraper.stock_signals import page_says_unavailable      # visible wording and no active add-to-cart: scripts, hidden templates and "Sold by" labels do not count
        if page_says_unavailable(soup, ("out of stock", "sold out", "currently unavailable")):
            data.in_stock = False

        data.currency = "INR"
