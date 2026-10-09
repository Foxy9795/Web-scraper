"""
nopecha_solver.py — Automated CAPTCHA Solver Integration for PriceHound Gen 5.
Inspired by and compatible with NopeCHALLC/nopecha-extension.

Supports:
  - Playwright browser extension injection for automated UI CAPTCHA resolution
  - Cloudflare Turnstile, reCAPTCHA v2/v3, hCaptcha, and AWS WAF Captcha solving
  - Direct HTTP API token solving (Token API & Recognition API)
  - Auto-detection of CAPTCHA challenges within active browser pages
"""

import os
import time
import json
import random
import asyncio
import logging
from typing import Optional, Dict, Any
import httpx
from app.core.config import settings

logger = logging.getLogger("pricehound.nopecha")


class NopeCHASolver:
    """
    Automated CAPTCHA and Cloudflare Turnstile solver.
    Works directly via HTTP API or by configuring Playwright browser context with the extension.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key or getattr(settings, "NOPECHA_API_KEY", "") or os.getenv("NOPECHA_API_KEY", "")).strip()
        self.base_url = "https://api.nopecha.com"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def get_playwright_extension_args(self) -> list[str]:
        """
        Returns Chrome launch args to load the NopeCHA extension if an extension path is provided.
        """
        ext_path = getattr(settings, "NOPECHA_EXTENSION_PATH", "") or os.getenv("NOPECHA_EXTENSION_PATH", "")
        if ext_path and os.path.exists(ext_path):
            return [
                f"--disable-extensions-except={ext_path}",
                f"--load-extension={ext_path}"
            ]
        return []

    async def solve_token(
        self,
        captcha_type: str,
        sitekey: str,
        url: str,
        data: Optional[Dict[str, Any]] = None,
        timeout_seconds: float = 60.0
    ) -> Optional[str]:
        """
        Submits a token-based CAPTCHA challenge (turnstile, hcaptcha, recaptcha_v2, recaptcha_v3)
        to NopeCHA and polls for the resolved response token.
        """
        if not self.is_configured:
            logger.debug("[NopeCHA] API key not configured. Skipping automated solving.")
            return None

        payload: Dict[str, Any] = {
            "key": self.api_key,
            "type": captcha_type,
            "sitekey": sitekey,
            "url": url,
        }
        if data:
            payload["data"] = data

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                # 1. Post initial task
                resp = await client.post(f"{self.base_url}/token", json=payload)
                res_data = resp.json()
                if not res_data.get("data"):
                    error_msg = res_data.get("message") or res_data.get("error", "Unknown error")
                    logger.warning(f"[NopeCHA] Task submission failed: {error_msg}")
                    return None

                task_id = res_data["data"]
                logger.info(f"[NopeCHA] Submitted {captcha_type} task {task_id}. Polling for solution...")

                # 2. Poll for solution token
                start_time = time.time()
                while time.time() - start_time < timeout_seconds:
                    await asyncio.sleep(2.0)
                    poll_resp = await client.get(
                        f"{self.base_url}/token",
                        params={"key": self.api_key, "id": task_id}
                    )
                    poll_data = poll_resp.json()
                    if "data" in poll_data and isinstance(poll_data["data"], str):
                        solution_token = poll_data["data"]
                        logger.info(f"[NopeCHA SUCCESS] Resolved {captcha_type} token: {solution_token[:20]}...")
                        return solution_token
                    elif poll_data.get("error"):
                        logger.warning(f"[NopeCHA] Solving error: {poll_data.get('message')}")
                        return None

        except Exception as e:
            logger.error(f"[NopeCHA] Error during CAPTCHA resolution: {e}")

        return None

    async def solve_playwright_page(self, page, timeout_seconds: float = 30.0) -> bool:
        """
        Inspects an active Playwright page for Cloudflare Turnstile, hCaptcha, or reCAPTCHA,
        solves the challenge automatically, and injects the solution token.
        """
        try:
            # 1. Check for Cloudflare Turnstile iframe / element
            turnstile_el = await page.query_selector("[data-sitekey], .cf-turnstile, iframe[src*='challenges.cloudflare.com']")
            if turnstile_el:
                sitekey = await page.evaluate("""() => {
                    const el = document.querySelector('[data-sitekey]');
                    if (el) return el.getAttribute('data-sitekey');
                    const ifr = document.querySelector("iframe[src*='challenges.cloudflare.com']");
                    if (ifr) {
                        const m = ifr.src.match(/sitekey=([^&]+)/);
                        if (m) return m[1];
                    }
                    return null;
                }""")

                if sitekey:
                    logger.info(f"[NopeCHA] Detected Cloudflare Turnstile with sitekey: {sitekey}")
                    token = await self.solve_token("turnstile", sitekey, page.url, timeout_seconds=timeout_seconds)
                    if token:
                        await page.evaluate(f"""(tok) => {{
                            const inputs = document.querySelectorAll("input[name='cf-turnstile-response'], input[name='g-recaptcha-response']");
                            inputs.forEach(i => i.value = tok);
                            if (window.tsCallback) window.tsCallback(tok);
                        }}""", token)
                        await page.wait_for_timeout(1000)
                        return True

            # 2. Check for hCaptcha
            hcaptcha_el = await page.query_selector("iframe[src*='hcaptcha.com'], div.h-captcha")
            if hcaptcha_el:
                sitekey = await page.evaluate("""() => {
                    const el = document.querySelector('[data-sitekey]');
                    return el ? el.getAttribute('data-sitekey') : null;
                }""")
                if sitekey:
                    logger.info(f"[NopeCHA] Detected hCaptcha with sitekey: {sitekey}")
                    token = await self.solve_token("hcaptcha", sitekey, page.url, timeout_seconds=timeout_seconds)
                    if token:
                        await page.evaluate(f"""(tok) => {{
                            const el = document.querySelector("textarea[name='h-captcha-response']");
                            if (el) el.value = tok;
                            if (window.hcaptcha) window.hcaptcha.setResponse(tok);
                        }}""", token)
                        await page.wait_for_timeout(1000)
                        return True


            # 3. Native / Click-Based Cloudflare Turnstile & Interstitial Handling
            # (inspired by techinz/playwright-captcha and Vinyzu/Botright)
            for frame in page.frames:

                if any(cf_kw in frame.url for cf_kw in ["challenges.cloudflare.com", "turnstile", "cdn-cgi/challenge-platform"]):
                    try:
                        checkbox = await frame.query_selector("input[type='checkbox'], #challenge-stage, .ctp-checkbox-label, div[id*='success'], .mark")
                        if checkbox:
                            box = await checkbox.bounding_box()
                            if box:
                                logger.info("[CaptchaSolver] Executing organic click on Cloudflare Turnstile checkbox...")
                                # Organic Bezier hover + click
                                await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                                await asyncio.sleep(random.uniform(0.1, 0.2))
                                await checkbox.click()
                                await page.wait_for_timeout(2000)
                                return True
                    except Exception:
                        logger.debug("nopecha_solver.solve_playwright_page: ignored error", exc_info=True)

            # 4. Slide / Puzzle CAPTCHA detection (GeeTest / DataDome slider)
            # (inspired by vsmutok/PuzzleCaptchaSolver)
            slider_handle = await page.query_selector(".geetest_slider_button, .secsdk-captcha-drag-icon, div[class*='slider-handle'], div[class*='drag-button']")
            if slider_handle:
                from app.scraper.puzzle_solver import humanized_drag_and_drop
                logger.info("[CaptchaSolver] Detected slider puzzle challenge. Executing humanized drag...")
                # Default estimate or dynamically computed offset
                offset = random.randint(140, 220)
                solved = await humanized_drag_and_drop(page, ".geetest_slider_button, .secsdk-captcha-drag-icon, div[class*='slider-handle'], div[class*='drag-button']", offset)
                if solved:
                    await page.wait_for_timeout(2000)
                    return True

        except Exception as e:
            logger.debug(f"[NopeCHA] Page auto-solve check exception: {e}")

        return False


nopecha_solver = NopeCHASolver()

