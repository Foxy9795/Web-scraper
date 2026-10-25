"""
Patchright Stealth Engine
Custom undetected Playwright build with native C++ patches to eliminate
CDP leaks, blink features, and runtime instrumentation flags.
"""

from app.scraper.browser_identity import CHROME_WIN_UA
import asyncio
from typing import Optional, Dict, Any
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

try:
    from patchright.async_api import async_playwright as async_patchright
except ImportError:
    async_patchright = None


class PatchrightEngine:
    def __init__(self, headless: bool = True):
        if async_patchright is None:
            raise ImportError("Patchright is not installed. Run: pip install patchright")
        self.headless = headless

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        solve_captcha: bool = True,
        screenshot_path: Optional[str] = None,
        timeout_ms: int = 45000,
    ) -> Dict[str, Any]:
        """Fetch a web page using Patchright's leak-free browser."""
        async with async_patchright() as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-infobars",
                ],
            )
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent=CHROME_WIN_UA,
            )
            page = await context.new_page()

            try:
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                except Exception:
                    await page.goto(url, wait_until="commit", timeout=timeout_ms)

                if wait_seconds > 0:
                    await page.wait_for_timeout(int(wait_seconds * 1000))

                if solve_captcha:
                    try:
                        try:
                            from app.scraper.solvers.captcha_manager import captcha_manager
                        except ImportError:
                            from solvers.captcha_manager import captcha_manager
                        await captcha_manager.solve_page(page)
                    except Exception:
                        pass

                title = await page.title()
                content = await page.content()
                final_url = page.url

                if screenshot_path:
                    out_p = Path(screenshot_path)
                    out_p.parent.mkdir(parents=True, exist_ok=True)
                    await page.screenshot(path=str(out_p), full_page=True)

                return {
                    "engine": "patchright",
                    "title": title,
                    "url": final_url,
                    "content": content,
                    "status": 200,
                    "screenshot": screenshot_path,
                }
            finally:
                await browser.close()


async def scrape_with_patchright(
    url: str,
    headless: bool = True,
    wait_seconds: float = 3.0,
    solve_captcha: bool = True,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience functional interface for Patchright."""
    engine = PatchrightEngine(headless=headless)
    return await engine.fetch(
        url=url,
        wait_seconds=wait_seconds,
        solve_captcha=solve_captcha,
        screenshot_path=screenshot_path,
    )
