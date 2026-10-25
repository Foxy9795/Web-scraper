"""
Unified Newegg, Costco, and B&H Photo Store Parsers.
Directly integrates dedicated parser logic to eliminate duplicate selector lists.
"""
import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData
from app.scraper.parsers.newegg import NeweggParser as DedicatedNeweggParser
from app.scraper.newegg_solver import newegg_solver

# Blocks that show ANOTHER product's price on a Newegg product page: a sponsored band and the "alternative item" panel.
# (The owner's AMD Ryzen page was stored at the sponsored RAM's $279.99 instead of the processor's $389.00 because a page-wide reader took the first price.)
_AD_LABEL_RE = re.compile(r"^\s*(?:sponsored|ad)\s*[ⓘi]?\s*$|alternative item is available|frequently bought together", re.I)
_MAX_CLIMB = 4


def strip_ad_blocks(html: str) -> str:
    """The page without its sponsored / alternative-item blocks. A block is the label's nearest ancestor (up to four levels) that does not contain the page's own title."""
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    for label in list(soup.find_all(string=_AD_LABEL_RE)):
        node = label.parent
        block = None
        for _ in range(_MAX_CLIMB):
            if node is None or node.name in ("body", "html", "main") or (h1 is not None and h1 in node.descendants):
                break
            block = node
            node = node.parent
        if block is not None and not getattr(block, "decomposed", False):
            block.decompose()
    return str(soup)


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
        # Fallback to the generic reader, but never over the sponsored / alternative-item blocks (they carry other products' prices).
        return super().parse(strip_ad_blocks(html), url)

    def dom_price_is_in_product_area(self, html: str, price: float) -> bool:
        """
        A price read from the page text must survive removing the sponsored / alternative-item blocks. A price that is not written as page text at all
        (an attribute or a script value) cannot be judged here and is allowed.
        """
        whole = int(price)
        pattern = re.compile(r"(?<![\d,.])(?:" + "|".join(re.escape(f) for f in {f"{whole}", f"{whole:,}"}) + r")(?!\d)")
        if not pattern.search(BeautifulSoup(html, "html.parser").get_text(" ")):
            return True
        return bool(pattern.search(BeautifulSoup(strip_ad_blocks(html), "html.parser").get_text(" ")))

    async def solve_async(self, url: str) -> Optional[ScrapedData]:
        """Direct Realtime API solver bridge for Newegg URLs."""
        return await self.solver.solve_via_realtime_api(url)


# Backward compatibility aliases and canonical re-exports
NeweggParser = NeweggStoreParser
