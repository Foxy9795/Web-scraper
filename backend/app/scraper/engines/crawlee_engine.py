"""
Crawlee Pipeline Engine
Production-grade crawling engine by Apify. Handles multi-page traversal,
request queues, automatic retries, and session persistence.
"""

import asyncio
from typing import List, Dict, Any, Callable, Optional
import warnings
warnings.filterwarnings("ignore")

try:
    from crawlee.crawlers import BeautifulSoupCrawler, BeautifulSoupCrawlingContext
except ImportError:
    BeautifulSoupCrawler = None


class CrawleeEngine:
    def __init__(self, max_requests_per_crawl: int = 50):
        if BeautifulSoupCrawler is None:
            raise ImportError("Crawlee is not installed. Run: pip install crawlee")
        self.max_requests_per_crawl = max_requests_per_crawl
        self.results: List[Dict[str, Any]] = []

    async def crawl_urls(
        self,
        start_urls: List[str],
        custom_handler: Optional[Callable[[BeautifulSoupCrawlingContext], Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Crawl a list of URLs with automatic queue management."""
        self.results.clear()
        crawler = BeautifulSoupCrawler(max_requests_per_crawl=self.max_requests_per_crawl)

        @crawler.router.default_handler
        async def request_handler(context: BeautifulSoupCrawlingContext) -> None:
            if custom_handler:
                res = await custom_handler(context)
                if res:
                    self.results.append(res)
            else:
                title = context.soup.title.string if context.soup.title else ""
                self.results.append({
                    "url": context.request.url,
                    "title": title,
                    "status": 200,
                    "text_length": len(context.soup.get_text()),
                })

        await crawler.run(start_urls)
        return self.results


async def crawl_with_crawlee(urls: List[str], max_pages: int = 20) -> List[Dict[str, Any]]:
    """Convenience functional interface for Crawlee."""
    engine = CrawleeEngine(max_requests_per_crawl=max_pages)
    return await engine.crawl_urls(urls)
