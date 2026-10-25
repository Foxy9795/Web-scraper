"""
Camoufox Stealth Firefox Engine
Specialized Gecko/Firefox browser with C++ level fingerprint randomization,
canvas noise injection, and authentic hardware emulation.
"""

import asyncio
from typing import Optional, Dict, Any
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

try:
    from camoufox.async_api import AsyncCamoufox
except ImportError:
    AsyncCamoufox = None


class CamoufoxEngine:
    def __init__(self, headless: bool = True):
        if AsyncCamoufox is None:
            raise ImportError("Camoufox is not installed. Run: pip install camoufox")
        self.headless = headless

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        screenshot_path: Optional[str] = None,
        solve_captcha: bool = True,
    ) -> Dict[str, Any]:
        """Fetch a page using Camoufox's randomized C++ fingerprinting."""
        async with AsyncCamoufox(headless=self.headless) as browser:
            page = await browser.new_page()
            try:
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                except Exception:
                    await page.goto(url, wait_until="commit", timeout=15000)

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
                    "engine": "camoufox",
                    "title": title,
                    "url": final_url,
                    "content": content,
                    "status": 200,
                    "screenshot": screenshot_path,
                }
            finally:
                await page.close()


async def scrape_with_camoufox(
    url: str,
    headless: bool = True,
    wait_seconds: float = 3.0,
    screenshot_path: Optional[str] = None,
    solve_captcha: bool = True,
) -> Dict[str, Any]:
    """Convenience functional interface for Camoufox."""
    engine = CamoufoxEngine(headless=headless)
    return await engine.fetch(
        url=url,
        wait_seconds=wait_seconds,
        screenshot_path=screenshot_path,
        solve_captcha=solve_captcha,
    )
