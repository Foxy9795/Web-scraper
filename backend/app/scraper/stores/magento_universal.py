import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class MagentoUniversalParser(BaseStoreParser):
    """
    Universal selector and schema engine for 100+ Magento & Adobe Commerce enterprise stores.
    Extracts price-box data-price-amount, old-price containers, and stock status.
    """

    def __init__(self, domain: str = "magento.store"):
        super().__init__(domain=domain)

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
                        curr = offers.get("priceCurrency")
                        if curr:
                            data.currency = curr
                        avail = str(offers.get("availability", "")).lower()
                        if "outofstock" in avail or "soldout" in avail:
                            data.in_stock = False
                    if not data.image_url and "image" in payload:
                        im = payload["image"]
                        data.image_url = im if isinstance(im, str) else (im[0] if isinstance(im, list) else None)
            except Exception:
                pass

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.page-title span, h1.product-name, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one(".price-box .special-price .price, .price-box .price-final_price .price, .product-info-price .price, [data-price-type='finalPrice'] .price")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"(?:₹|\$|£|€)\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one(".price-box .old-price .price, [data-price-type='oldPrice'] .price")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"(?:₹|\$|£|€)\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.gallery-placeholder__image, img.fotorama__img, .product.media img")
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")

        if soup.select_one(".stock.unavailable") or "out of stock" in soup.get_text().lower():
            data.in_stock = False
