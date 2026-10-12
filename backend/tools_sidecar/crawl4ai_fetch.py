"""Crawl4AI: Playwright crawler; --undetected switches on its undetected-browser adapter (deep patches), otherwise stealth mode."""
import asyncio

from _emit import arg, emit

url, undetected, chrome = arg("--url"), "--undetected" in __import__("sys").argv, arg("--chrome")


async def main():
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
    bc = BrowserConfig(headless=True, enable_stealth=True)   # Playwright Chromium, installed once in the tools environment
    run = CrawlerRunConfig(wait_until="domcontentloaded", delay_before_return_html=4, page_timeout=60000)
    if undetected:
        from crawl4ai import UndetectedAdapter
        from crawl4ai.async_crawler_strategy import AsyncPlaywrightCrawlerStrategy
        strategy = AsyncPlaywrightCrawlerStrategy(browser_config=bc, browser_adapter=UndetectedAdapter())
        crawler = AsyncWebCrawler(crawler_strategy=strategy, config=bc)
    else:
        crawler = AsyncWebCrawler(config=bc)
    async with crawler:
        r = await crawler.arun(url, config=run)
        emit(getattr(r, "html", "") or "", getattr(r, "redirected_url", None) or getattr(r, "url", url), getattr(r, "status_code", 0))


try:
    asyncio.run(main())
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
