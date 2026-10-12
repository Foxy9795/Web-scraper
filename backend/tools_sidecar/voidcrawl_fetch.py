"""VoidCrawl: Rust-native CDP browser automation (PyO3)."""
import asyncio

from _emit import arg, emit

url = arg("--url")


async def main():
    from voidcrawl import BrowserConfig, BrowserSession
    async with BrowserSession(BrowserConfig(headless=True)) as browser:
        page = await browser.new_page(url)
        await asyncio.sleep(6)
        html = await page.content()
        final = url
        try:
            final = await page.url()
        except Exception:
            pass
        await page.close()
        emit(html, final, 200)


try:
    asyncio.run(main())
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
