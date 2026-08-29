"""
Unified Newegg, Costco, and B&H Photo Store Parsers.
Directly integrates dedicated parser logic to eliminate duplicate selector lists.
"""
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData
from app.scraper.parsers.newegg import NeweggParser as DedicatedNeweggParser
from app.scraper.parsers.costco import CostcoParser as DedicatedCostcoParser
from app.scraper.parsers.bhphoto import BHPhotoParser as DedicatedBHPhotoParser


class NeweggStoreParser(BaseStoreParser):
    """
    Dedicated selector parser for Newegg (newegg.com).
    Delegates to canonical app.scraper.parsers.newegg.NeweggParser.
    """
    def __init__(self):
        super().__init__(domain="newegg.com")
        self._dedicated = DedicatedNeweggParser()

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        # Delegate to dedicated parser (handles JSON-LD, sponsored ad decomposition, and buybox)
        result = self._dedicated.parse(html, url)
        if result and result.price:
            return result
        # Fallback to base parser heuristics
        return super().parse(html, url)


class CostcoParser(BaseStoreParser):
    """
    Dedicated selector parser for Costco (costco.com).
    Delegates to canonical app.scraper.parsers.costco.CostcoParser.
    """
    def __init__(self):
        super().__init__(domain="costco.com")
        self._dedicated = DedicatedCostcoParser()

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        result = self._dedicated.parse(html, url)
        if result and result.price:
            return result
        return super().parse(html, url)


class BHPhotoParser(BaseStoreParser):
    """
    Dedicated selector parser for B&H Photo Video (bhphotovideo.com).
    Delegates to canonical app.scraper.parsers.bhphoto.BHPhotoParser.
    """
    def __init__(self):
        super().__init__(domain="bhphotovideo.com")
        self._dedicated = DedicatedBHPhotoParser()

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        result = self._dedicated.parse(html, url)
        if result and result.price:
            return result
        return super().parse(html, url)


# Backward compatibility alias
NeweggParser = NeweggStoreParser
