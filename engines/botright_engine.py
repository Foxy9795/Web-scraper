"""
Botright Stealth Engine
High-stealth Playwright-based browser automation with fingerprint masking,
human mouse movement simulation, and automated CAPTCHA solving.
"""

import asyncio
from typing import Optional, Dict, Any
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

import botright


class BotrightEngine:
    def __init__(
        self,
        headless: bool = True,
        user_action_layer: bool = True,
        mask_fingerprint: bool = True,
        spoof_canvas: bool = True,
        block_images: bool = False,
        proxy: Optional[str] = None,
        **kwargs
    ):
        self.headless = headless
        self.user_action_layer = user_action_layer
        self.mask_fingerprint = mask_fingerprint
        self.spoof_canvas = spoof_canvas
        self.block_images = block_images
        self.client: Optional[botright.Botright] = None

    async def __aenter__(self):
        self.client = await botright.Botright(
            headless=self.headless,
            user_action_layer=self.user_action_layer,
            mask_fingerprint=self.mask_fingerprint,
            spoof_canvas=self.spoof_canvas,
            block_images=self.block_images,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.close()
            self.client = None

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        solve_captcha: bool = False,
        screenshot_path: Optional[str] = None,
        timeout_ms: int = 45000,
    ) -> Dict[str, Any]:
        """Fetch a web page using Botright with anti-bot evasion."""
        if not self.client:
            raise RuntimeError("BotrightEngine must be used within an 'async with' context.")

        browser = await self.client.new_browser()
        page = await browser.new_page()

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
                    try:
                        await page.solve_recaptcha()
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
                "engine": "botright",
                "title": title,
                "url": final_url,
                "content": content,
                "status": 200,
                "screenshot": screenshot_path if screenshot_path else None,
            }
        finally:
            await page.close()


async def scrape_with_botright(
    url: str,
    headless: bool = True,
    wait_seconds: float = 3.0,
    solve_captcha: bool = False,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience functional interface for Botright."""
    async with BotrightEngine(headless=headless) as engine:
        return await engine.fetch(
            url=url,
            wait_seconds=wait_seconds,
            solve_captcha=solve_captcha,
            screenshot_path=screenshot_path,
        )
