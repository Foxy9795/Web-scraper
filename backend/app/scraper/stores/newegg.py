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
from app.scraper.newegg_solver import newegg_solver, extract_newegg_item_id


class NeweggStoreParser(BaseStoreParser):
    """
    Dedicated selector parser for Newegg (newegg.com).
    Delegates to canonical app.scraper.parsers.newegg.NeweggParser and newegg_solver.
    """
    def __init__(self):
        super().__init__(domain="newegg.com")
        self._dedicated = DedicatedNeweggParser()
        self.solver = newegg_solver

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        # Delegate to dedicated parser (handles JSON-LD, sponsored ad decomposition, and buybox)
        result = self._dedicated.parse(html, url)
        if result and result.price:
            return result
        # Fallback to base parser heuristics
        return super().parse(html, url)

    async def solve_async(self, url: str) -> Optional[ScrapedData]:
        """Direct Realtime API solver bridge for Newegg URLs."""
        return await self.solver.solve_via_realtime_api(url)


# Backward compatibility aliases and canonical re-exports
from app.scraper.stores.costco import CostcoParser
from app.scraper.stores.bhphoto import BHPhotoParser
NeweggParser = NeweggStoreParser

