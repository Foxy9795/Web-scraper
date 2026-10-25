"""
engines/crawl4ai_engine.py — High-Performance AI-Native Web Crawler Engine.
Powered by Crawl4AI: extracts clean, structured, LLM-ready Markdown, links, and media.
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

try:
    from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
    HAS_CRAWL4AI = True
except ImportError:
    HAS_CRAWL4AI = False

logger = logging.getLogger("scraper.engines.crawl4ai")


class Crawl4AIEngine:
    """
    Crawl4AI engine wrapper for ultra-fast structured LLM extraction.
    """

    def __init__(self, headless: bool = True):
        if not HAS_CRAWL4AI:
            raise ImportError("crawl4ai is not installed. Run: pip install crawl4ai")
        self.headless = headless

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 2.0,
        screenshot_path: Optional[str] = None,
        bypass_cache: bool = True,
    ) -> Dict[str, Any]:
        """Fetch and extract clean LLM-ready markdown using Crawl4AI."""
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS if bypass_cache else CacheMode.ENABLED,
            delay_before_return_html=wait_seconds,
            screenshot=bool(screenshot_path),
            page_timeout=45000,
        )

        async with AsyncWebCrawler(headless=self.headless) as crawler:
            result = await crawler.arun(url=url, config=config)

            if not result.success:
                logger.warning(f"[Crawl4AI] Crawl failed for {url}: {result.error_message}")
                return {
                    "engine": "crawl4ai",
                    "title": "",
                    "url": url,
                    "content": result.html or "",
                    "markdown": "",
                    "status": result.status_code or 500,
                    "screenshot": None,
                }

            # Handle screenshot
            saved_screenshot = None
            if screenshot_path and result.screenshot:
                out_p = Path(screenshot_path)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                import base64
                img_data = base64.b64decode(result.screenshot)
                with open(out_p, "wb") as f:
                    f.write(img_data)
                saved_screenshot = str(out_p)

            title = result.metadata.get("title", "") if result.metadata else ""
            markdown_content = result.markdown.raw_markdown if hasattr(result.markdown, "raw_markdown") else str(result.markdown or "")

            return {
                "engine": "crawl4ai",
                "title": title,
                "url": result.url or url,
                "content": result.html or "",
                "markdown": markdown_content,
                "status": result.status_code or 200,
                "screenshot": saved_screenshot,
                "media": result.media,
                "links": result.links,
                "metadata": result.metadata,
            }


async def scrape_with_crawl4ai(
    url: str,
    headless: bool = True,
    wait_seconds: float = 2.0,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience function for Crawl4AI."""
    engine = Crawl4AIEngine(headless=headless)
    return await engine.fetch(
        url=url,
        wait_seconds=wait_seconds,
        screenshot_path=screenshot_path,
    )
