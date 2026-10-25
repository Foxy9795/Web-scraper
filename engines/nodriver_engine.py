"""
nodriver Stealth Engine
Next-generation asynchronous driverless browser automation by Ultrafunkamsterdam
(creator of undetected-chromedriver). Communicates directly with Chrome DevTools Protocol
via WebSockets with no WebDriver binary, completely invisible to anti-bot systems.
"""

import asyncio
from typing import Optional, Dict, Any
from pathlib import Path
import warnings
import os

warnings.filterwarnings("ignore")

try:
    import nodriver as uc
except ImportError:
    uc = None


class NodriverEngine:
    def __init__(self, headless: bool = True):
        if uc is None:
            raise ImportError("nodriver is not installed. Run: pip install nodriver")
        self.headless = headless

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        screenshot_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fetch a page using nodriver's driverless protocol."""
        browser = await uc.start(headless=self.headless)
        try:
            page = await browser.get(url)

            if wait_seconds > 0:
                await asyncio.sleep(wait_seconds)

            title = await page.evaluate("document.title")
            content = await page.get_content()
            final_url = page.url if hasattr(page, "url") else url

            if screenshot_path:
                out_p = Path(screenshot_path)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                await page.save_screenshot(str(out_p))

            return {
                "engine": "nodriver",
                "title": title or "",
                "url": final_url,
                "content": content or "",
                "status": 200,
                "screenshot": screenshot_path,
            }
        finally:
            try:
                browser.stop()
            except Exception:
                pass


async def scrape_with_nodriver(
    url: str,
    headless: bool = True,
    wait_seconds: float = 3.0,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience functional interface for nodriver."""
    engine = NodriverEngine(headless=headless)
    return await engine.fetch(
        url=url,
        wait_seconds=wait_seconds,
        screenshot_path=screenshot_path,
    )
