import json
import re
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class ShopifyUniversalParser(BaseStoreParser):
    """
    Universal selector and schema engine for 500+ Shopify-powered online stores.
    Extracts native product JSON, Shopify variant trees, Was-prices, and live inventory.
    """

    def __init__(self, domain: str = "myshopify.com"):
        super().__init__(domain=domain)

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)

        # 1. Check window.ShopifyAnalytics / product JSON variable
        m_prod = re.search(r'(?:var\s+product\s*=|window\.__product\s*=|"product":\s*)({.*?});', html, re.DOTALL)
        if m_prod:
            try:
                p_json = json.loads(m_prod.group(1))
                if not data.title and "title" in p_json:
                    data.title = p_json["title"]
                price_val = p_json.get("price") or (p_json.get("variants", [{}])[0].get("price"))
                if price_val and not data.price:
                    p_num = parse_numeric_price(str(price_val))
                    if p_num and p_num >= 1000 and ("." not in str(price_val) or str(price_val).endswith(".0")):
                        p_num /= 100.0
                    data.price = p_num

                cmp_price = p_json.get("compare_at_price") or (p_json.get("variants", [{}])[0].get("compare_at_price"))
                if cmp_price and not data.original_price:
                    c_num = parse_numeric_price(str(cmp_price))
                    if c_num and c_num >= 1000 and ("." not in str(cmp_price) or str(cmp_price).endswith(".0")):
                        c_num /= 100.0
                    if c_num and data.price and c_num > data.price:
                        data.original_price = c_num
                if "images" in p_json and isinstance(p_json["images"], list):
                    for im in p_json["images"]:
                        if isinstance(im, str):
                            im_url = f"https:{im}" if im.startswith("//") else im
                            data.image_candidates.append(im_url)
            except Exception:
                pass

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
                            parsed_p = parse_numeric_price(str(p_val))
                            if parsed_p and parsed_p >= 1000 and (isinstance(p_val, int) or (isinstance(p_val, str) and "." not in p_val)):
                                parsed_p /= 100.0
                            data.price = parsed_p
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
            title_el = soup.select_one("h1.product__title, h1.product-title, h1.product-single__title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one(".price-item--sale, .price-item--regular, span.price__current, span.product-price, span[data-product-price]")
            if price_el:
                raw_p = price_el.get_text(strip=True)
                m = re.search(r"(?:₹|\$|£|€)\s*([\d,]+(?:\.\d{2})?)", raw_p)
                data.price = float(m.group(1).replace(",", "")) if m else parse_numeric_price(raw_p)

        if not data.original_price:
            was_el = soup.select_one(".price-item--regular s, span.price__compare, s.product-price--compare")
            if was_el:
                raw_w = was_el.get_text(strip=True)
                m_w = re.search(r"(?:₹|\$|£|€)\s*([\d,]+(?:\.\d{2})?)", raw_w)
                orig_val = float(m_w.group(1).replace(",", "")) if m_w else parse_numeric_price(raw_w)
                if orig_val and data.price and orig_val > data.price:
                    data.original_price = orig_val

        if not data.image_url:
            img_el = soup.select_one("img.product__media-image, img.product-featured-media, img[data-featured-image]")
            if img_el:
                src = img_el.get("src") or img_el.get("data-src")
                if src:
                    data.image_url = f"https:{src}" if src.startswith("//") else src

        text_lower = soup.get_text().lower()
        if "sold out" in text_lower or "out of stock" in text_lower or "unavailable" in text_lower:
            data.in_stock = False
