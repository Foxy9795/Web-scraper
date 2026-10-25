"""
Cloudscraper Engine
Specialized Python Requests wrapper engineered to bypass Cloudflare's
anti-bot 'I'm Under Attack Mode' (IUAM) and JavaScript challenges seamlessly.
"""

from typing import Optional, Dict, Any
import warnings
warnings.filterwarnings("ignore")

try:
    import cloudscraper
except ImportError:
    cloudscraper = None


class CloudscraperEngine:
    def __init__(self, browser_profile: str = "chrome"):
        if cloudscraper is None:
            raise ImportError("cloudscraper is not installed. Run: pip install cloudscraper")
        self.scraper = cloudscraper.create_scraper(
            browser={
                "browser": browser_profile,
                "platform": "windows",
                "mobile": False,
            }
        )

    def fetch(self, url: str, timeout: int = 25) -> Dict[str, Any]:
        """Fetch a page through Cloudflare IUAM challenge bypass."""
        resp = self.scraper.get(url, timeout=timeout)
        return {
            "engine": "cloudscraper",
            "title": "",
            "url": resp.url,
            "content": resp.text,
            "status": resp.status_code,
            "headers": dict(resp.headers),
        }


def scrape_with_cloudscraper(url: str) -> Dict[str, Any]:
    """Convenience functional interface for Cloudscraper."""
    engine = CloudscraperEngine()
    return engine.fetch(url)
