from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.parsers.costco import CostcoParser as DedicatedCostcoParser


class CostcoParser(BaseStoreParser):
    """
    Dedicated selector parser for Costco (costco.com).
    """

    def __init__(self):
        super().__init__(domain="costco.com")
        self._dedicated = DedicatedCostcoParser()

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        res = self._dedicated.parse(html, url)
        if res and res.price:
            return res
        return super().parse(html, url)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1[itemprop='name'], h1.product-name, h1[automation-id='productName']")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("span.your-price span.value, div.your-price span, [automation-id='itemPriceOutput'], div.price")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("img#initial_image, img.product-image, img.img-responsive")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)
