import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class SephoraUSParser(BaseStoreParser):
    """
    Dedicated selector parser for Sephora US (sephora.com).
    """

    def __init__(self):
        super().__init__(domain="sephora.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = (
                soup.select_one("h1[data-at='product_name']") or
                soup.select_one("span[data-at='product_name']") or
                soup.select_one("h1")
            )
            brand_el = soup.select_one("span[data-at='brand_name'], a[data-at='brand_name']")
            if title_el:
                raw_title = title_el.get_text(strip=True)
                brand = brand_el.get_text(strip=True) if brand_el else ""
                if brand and not raw_title.lower().startswith(brand.lower()):
                    data.title = f"{brand} {raw_title}"
                else:
                    data.title = raw_title

        if not data.price:
            price_el = (
                soup.select_one("span[data-at='price']") or
                soup.select_one("span[data-comp='Price']") or
                soup.select_one("b[data-at='sku_item_price']")
            )
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = (
                soup.select_one("img[data-comp='Image']") or
                soup.select_one("picture img")
            )
            if img_el:
                data.image_url = img_el.get("src") or img_el.get("data-src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)
