import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class FlipkartParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Flipkart (flipkart.com).
    """

    def __init__(self):
        super().__init__(domain="flipkart.com")

    def parse(self, html: str, url: str = "") -> Optional[ScrapedData]:
        data = super().parse(html, url)
        if not data:
            return None
        data.currency = "INR"

        # 1. Check Out of Stock / Notify Me indicators
        text_lower = html.lower()
        if (
            "notify me" in text_lower
            or "sold out" in text_lower
            or "currently unavailable" in text_lower
            or "https://schema.org/outofstock" in text_lower
            or '"availability":"https://schema.org/outofstock"' in text_lower
            or '"availability":"outofstock"' in text_lower
            or '"listingstatus":"out_of_stock"' in text_lower
        ):
            data.in_stock = False

        # 2. Extract MRP from embedded INITIAL_STATE if missing
        if not data.original_price or data.original_price <= (data.price or 0):
            mrp_matches = re.findall(r'"mrp"\s*:\s*(\d+(?:\.\d+)?)', html)
            if mrp_matches:
                for m_val in mrp_matches:
                    m_f = parse_numeric_price(m_val)
                    if m_f and data.price and m_f > data.price:
                        data.original_price = m_f
                        break

        # 3. Extract MRP from JSON-LD description if missing
        if not data.original_price:
            m_desc = re.search(r'(?:only for\s+)?Rs\.?\s*([\d.,]+)', html, re.I)
            if m_desc:
                m_f = parse_numeric_price(m_desc.group(1))
                if m_f and data.price and m_f > data.price:
                    data.original_price = m_f

        return data

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("span.B_NuCI, h1.VU-ZEz, h1.yhB1nd span, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("div.Nx9bqj.CxhGGd, div._30jeq3._16Jk6d, div.Nx9bqj, div._30jeq3, div.hl05eU")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.original_price:
            orig_el = soup.select_one("div.yRaY8j.A68aAq, div._3I9_wc._2p6lqe, div.yRaY8j, div._3I9_wc, span.yRaY8j, span._3I9_wc, div.kRYCnD")
            if orig_el:
                orig = parse_numeric_price(orig_el.get_text(strip=True))
                if orig and data.price and orig > data.price:
                    data.original_price = orig

        if not data.image_url:
            img_el = soup.select_one("img._396cs4._2amPTt, img._2r_T1I, img.DByuf4, img.UCc1lI, img")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)


class MyntraParser(BaseStoreParser):
    """
    Dedicated selector parser for Myntra (myntra.com).
    """

    def __init__(self):
        super().__init__(domain="myntra.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.pdp-name, h1.pdp-title")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.pdp-price strong, span.pdp-price")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("div.image-grid-image")
            if img_el and img_el.get("style"):
                m = re.search(r'url\(["\']?(.*?)["\']?\)', img_el["style"])
                if m:
                    data.image_url = m.group(1)
                    data.image_candidates.append(data.image_url)


class CromaParser(BaseStoreParser):
    """
    Dedicated selector parser for Croma (croma.com).
    """

    def __init__(self):
        super().__init__(domain="croma.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.pd-title, h1.product-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.amount, span.pdp-cp, span#pdp-product-price")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("img.main-img, img#pdp-hero-image")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)


class AjioParser(BaseStoreParser):
    """
    Dedicated selector parser for Ajio (ajio.com).
    """

    def __init__(self):
        super().__init__(domain="ajio.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.prod-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("div.prod-sp, span.prod-sp")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("img.prod-image, img.rilrtl-lazy-img")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)


class RelianceDigitalParser(BaseStoreParser):
    """
    Dedicated selector parser for Reliance Digital (reliancedigital.in).
    """

    def __init__(self):
        super().__init__(domain="reliancedigital.in")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1.pdp__title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.pdp__offerPrice, span.amount")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("img.pdp__mainImage, img#pdpMainImg")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)
