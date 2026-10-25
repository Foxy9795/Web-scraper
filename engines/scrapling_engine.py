"""
Scrapling Stealth Engine
Modern undetectable web scraping engine featuring StealthyFetcher and DynamicFetcher
with adaptive element tracking and automated browser camouflage.
"""

from typing import Optional, Dict, Any
import warnings
warnings.filterwarnings("ignore")

try:
    from scrapling import Fetcher, StealthyFetcher
except ImportError:
    Fetcher = None
    StealthyFetcher = None


class ScraplingEngine:
    def __init__(self, stealth: bool = True):
        if Fetcher is None or StealthyFetcher is None:
            raise ImportError("Scrapling is not installed. Run: pip install scrapling")
        self.stealth = stealth

    def fetch(self, url: str, follow_redirects: bool = True, timeout: int = 30) -> Dict[str, Any]:
        """Fetch a page using Scrapling's stealth camouflage engine."""
        if self.stealth:
            response = StealthyFetcher.fetch(url, headless=True, timeout=timeout * 1000)
        else:
            response = Fetcher.get(url, follow_redirects=follow_redirects, timeout=timeout)

        status = getattr(response, "status", getattr(response, "status_code", 200))
        content = getattr(response, "html_content", getattr(response, "text", str(response)))

        title = ""
        try:
            title_node = response.css("title::text").first
            title = title_node.text if title_node else ""
        except Exception:
            pass

        return {
            "engine": "scrapling",
            "title": title,
            "url": url,
            "content": content,
            "status": status,
            "scrapling_response": response,
        }


def scrape_with_scrapling(url: str, stealth: bool = True) -> Dict[str, Any]:
    """Convenience functional interface for Scrapling."""
    engine = ScraplingEngine(stealth=stealth)
    return engine.fetch(url)
