"""
Selectolax Parser
Ultra-fast Modest/Lexbor DOM parser in C for lightning-speed CSS selector queries.
"""

from typing import List, Optional, Dict, Any
from selectolax.lexbor import LexborHTMLParser as HTMLParser


class FastDOMParser:
    def __init__(self, html: str):
        self.parser = HTMLParser(html)

    def css(self, selector: str) -> List[Any]:
        """Query elements by CSS selector."""
        return self.parser.css(selector)

    def css_first(self, selector: str) -> Optional[Any]:
        """Query first element matching CSS selector."""
        return self.parser.css_first(selector)

    def text(self, selector: str) -> str:
        """Extract inner text from first matching element."""
        node = self.css_first(selector)
        return node.text(strip=True) if node else ""

    def attributes(self, selector: str, attribute: str) -> List[str]:
        """Extract a specific attribute from all matching elements."""
        results = []
        for node in self.css(selector):
            val = node.attributes.get(attribute)
            if val:
                results.append(val)
        return results

    def links(self) -> List[str]:
        """Extract all href links on the page."""
        return self.attributes("a[href]", "href")
