from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.parsers.bhphoto import BHPhotoParser as DedicatedBHPhotoParser


class BHPhotoParser(BaseStoreParser):
    """
    Dedicated selector parser for B&H Photo Video (bhphotovideo.com).
    """

    def __init__(self):
        super().__init__(domain="bhphotovideo.com")
        self._dedicated = DedicatedBHPhotoParser()

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        res = self._dedicated.parse(html, url)
        if res and res.price:
            return res
        return super().parse(html, url)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1[data-selenium='productTitle'], h1.product-title, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one("div[data-selenium='pricingPrice'], span[data-selenium='pricingPrice'], [data-selenium='price'], [itemprop='price']")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("img[data-selenium='inlineMediaMainImage']")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)
