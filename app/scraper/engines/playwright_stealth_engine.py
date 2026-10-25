"""
Playwright Stealth Engine
Standard Playwright with automated evasion injections from playwright-stealth,
overriding navigator.webdriver, hardware concurrency, languages, and plugins.
"""

from app.scraper.browser_identity import CHROME_WIN_UA
import asyncio
from typing import Optional, Dict, Any
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

try:
    from playwright.async_api import async_playwright
    from playwright_stealth import Stealth
except ImportError:
    async_playwright = None
    Stealth = None


class PlaywrightStealthEngine:
    def __init__(self, headless: bool = True):
        if async_playwright is None or Stealth is None:
            raise ImportError("playwright or playwright-stealth is not installed.")
        self.headless = headless

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        solve_captcha: bool = True,
        screenshot_path: Optional[str] = None,
        timeout_ms: int = 45000,
    ) -> Dict[str, Any]:
        """Fetch a page using Playwright + Stealth evasions."""
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=self.headless,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent=CHROME_WIN_UA,
            )
            page = await context.new_page()

            # Apply stealth evasions
            stealth = Stealth()
            await stealth.apply_stealth_async(page)

            try:
                await page.goto(url, wait_until="networkidle", timeout=timeout_ms)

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
                    "engine": "playwright_stealth",
                    "title": title,
                    "url": final_url,
                    "content": content,
                    "status": 200,
                    "screenshot": screenshot_path,
                }
            finally:
                await browser.close()


async def scrape_with_playwright_stealth(
    url: str,
    headless: bool = True,
    wait_seconds: float = 3.0,
    solve_captcha: bool = True,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience functional interface for Playwright Stealth."""
    engine = PlaywrightStealthEngine(headless=headless)
    return await engine.fetch(
        url=url,
        wait_seconds=wait_seconds,
        solve_captcha=solve_captcha,
        screenshot_path=screenshot_path,
    )
