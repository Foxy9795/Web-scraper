import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class SamsClubParser(BaseStoreParser):
    """
    Dedicated selector parser for Sam's Club (samsclub.com).
    """

    def __init__(self, domain: str = "samsclub.com"):
        super().__init__(domain=domain)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.find("h1", class_=re.compile(r"product-title|title")) or soup.find("h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = (
                soup.select_one('[data-fs-element="price"]')
                or soup.select_one('[data-seo-id="hero-price"]')
                or soup.select_one('[itemprop="price"]')
                or soup.select_one(".sc-price")
                or soup.select_one(".Price-characteristic")
                or soup.select_one("span.price")
                or soup.select_one("span[data-automation-id='product-price']")
            )
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True), currency=data.currency, domain=self.domain)
                if p:
                    data.price = p

        if not data.original_price:
            strike_el = (
                soup.select_one(".sc-original-price")
                or soup.select_one(".strike-through")
                or soup.select_one("span.was-price")
            )
            if strike_el:
                orig = parse_numeric_price(strike_el.get_text(strip=True), currency=data.currency, domain=self.domain)
                if orig and data.price and orig > data.price:
                    data.original_price = orig

        if not data.image_url:
            img_el = soup.select_one("img.sc-image-viewer-img, img.product-image, img[data-automation-id='product-image']")
            if img_el:
                src = img_el.get("src")
                if src:
                    data.image_url = src
                    data.image_candidates.append(src)

        # Stock checking
        oos_el = soup.select_one(".out-of-stock, [data-automation-id='out-of-stock-pill']")
        if oos_el:
            data.in_stock = False
