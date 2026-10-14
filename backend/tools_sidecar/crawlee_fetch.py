"""Crawlee for Python: PlaywrightCrawler (real Chrome, headless) with its fingerprint injection."""
import asyncio
import os
import tempfile

from _emit import arg, emit

# Crawlee keeps its request queue on disk (./storage by default): two runs at once share it, purge it under each other and skip a URL the other already queued.
os.environ["CRAWLEE_STORAGE_DIR"] = tempfile.mkdtemp(prefix="crawlee_")

url, chrome = arg("--url"), arg("--chrome")


async def main():
    from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext
    result = {}
    crawler = PlaywrightCrawler(headless=True, browser_type="chromium", browser_launch_options={"executable_path": chrome} if chrome else None, max_requests_per_crawl=1, request_handler_timeout=__import__("datetime").timedelta(seconds=90))

    @crawler.router.default_handler
    async def handler(context: PlaywrightCrawlingContext) -> None:
        await asyncio.sleep(4)
        result["html"] = await context.page.content()
        result["url"] = context.page.url

    await crawler.run([url])
    emit(result.get("html", ""), result.get("url", url), 200 if result else 0)


try:
    asyncio.run(main())
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
