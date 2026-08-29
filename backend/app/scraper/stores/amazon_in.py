from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.stores.amazon_us import AmazonUSParser
from app.scraper.base_parser import ScrapedData


class AmazonINParser(AmazonUSParser):
    """
    Dedicated selector-based parser for Amazon India (amazon.in).
    """

    def __init__(self):
        super().__init__()
        self.domain = "amazon.in"

    def parse(self, html: str, url: str = "") -> Optional[ScrapedData]:
        data = super().parse(html, url)
        if data:
            data.currency = "INR"
        return data
