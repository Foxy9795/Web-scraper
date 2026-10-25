"""
solvers/nopecha_solver.py — Production NopeCHA Integration for Web Scraping.
Compatible with NopeCHALLC/nopecha-extension and api.nopecha.com.

Capabilities:
  1. Direct Token Solving API (Cloudflare Turnstile, reCAPTCHA v2/v3/Enterprise, hCaptcha, AWS WAF, GeeTest v3/v4).
  2. Direct Image / Recognition API (image classification, bounding boxes, click grids).
  3. Playwright / Patchright Page Auto-Solver (detects challenge in DOM, solves token, injects into hidden response fields).
  4. Organic click / heuristic Turnstile checkbox resolution.
  5. Browser extension CLI launcher args generator.
"""

import os
import time
import random
import asyncio
import logging
from typing import Optional, Dict, Any, List, Union
import httpx

logger = logging.getLogger("scraper.solvers.nopecha")


class NopeCHASolver:
    """
    Automated CAPTCHA and Cloudflare Turnstile solver using NopeCHA API.
    Can be used via HTTP API directly or by injecting extension args into browser context.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (
            api_key
            or os.getenv("NOPECHA_API_KEY", "")
            or os.getenv("NOPECHA_KEY", "")
        ).strip()
        self.base_url = "https://api.nopecha.com"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def get_playwright_extension_args(self, extension_path: Optional[str] = None) -> List[str]:
        """
        Returns Chrome launch args to load the NopeCHA extension.
        """
        ext_path = extension_path or os.getenv("NOPECHA_EXTENSION_PATH", "")
        if ext_path and os.path.exists(ext_path):
            return [
                f"--disable-extensions-except={ext_path}",
                f"--load-extension={ext_path}"
            ]
        return []

    async def get_balance(self) -> Optional[Dict[str, Any]]:
        """Query NopeCHA account balance and remaining quota."""
        if not self.is_configured:
            return None
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self.base_url}/status", params={"key": self.api_key})
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.debug(f"[NopeCHA] Balance check failed: {e}")
        return None

    async def solve_token(
        self,
        captcha_type: str,
        sitekey: str,
        url: str,
        data: Optional[Dict[str, Any]] = None,
        timeout_seconds: float = 60.0,
        poll_interval: float = 2.0
    ) -> Optional[str]:
        """
        Submits a token-based CAPTCHA challenge:
          - 'turnstile' (Cloudflare Turnstile)
          - 'recaptcha_v2' or 'recaptcha_v3' or 'recaptcha_enterprise'
          - 'hcaptcha'
          - 'awswaf'
          - 'geetest'
        Polls until solved or timeout.
        """
        if not self.is_configured:
            logger.warning("[NopeCHA] API key not configured. Set NOPECHA_API_KEY environment variable.")
            return None

        # Normalize type
        c_type = captcha_type.lower().strip()
        if c_type in ("cf", "cloudflare", "turnstile"):
            c_type = "turnstile"
        elif c_type in ("recaptcha", "recaptcha2", "recaptchav2"):
            c_type = "recaptcha_v2"
        elif c_type in ("recaptcha3", "recaptchav3"):
            c_type = "recaptcha_v3"

        payload: Dict[str, Any] = {
            "key": self.api_key,
            "type": c_type,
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
                logger.info(f"[NopeCHA] Submitted {c_type} task (ID: {task_id}). Polling for solution...")

                # 2. Poll for solution token
                start_time = time.time()
                while time.time() - start_time < timeout_seconds:
                    await asyncio.sleep(poll_interval)
                    poll_resp = await client.get(
                        f"{self.base_url}/token",
                        params={"key": self.api_key, "id": task_id}
                    )
                    poll_data = poll_resp.json()
                    if "data" in poll_data and isinstance(poll_data["data"], str):
                        solution_token = poll_data["data"]
                        logger.info(f"[NopeCHA] Resolved {c_type} token successfully: {solution_token[:25]}...")
                        return solution_token
                    elif poll_data.get("error"):
                        logger.warning(f"[NopeCHA] Solving error: {poll_data.get('message')}")
                        return None

        except Exception as e:
            logger.error(f"[NopeCHA] Error during CAPTCHA resolution: {e}")

        return None

    async def solve_recognition(
        self,
        captcha_type: str,
        task_instruction: str,
        images: List[str],
        timeout_seconds: float = 30.0
    ) -> Optional[List[Any]]:
        """
        Solves image-based recognition challenges (e.g. hCaptcha 3x3 grids, reCAPTCHA image challenges).
        `images` should be a list of Base64 strings or image URLs.
        """
        if not self.is_configured:
            return None

        payload = {
            "key": self.api_key,
            "type": captcha_type,
            "task": task_instruction,
            "image_urls": images
        }

        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(f"{self.base_url}/recognition", json=payload)
                data = resp.json()
                if "data" in data:
                    return data["data"]
        except Exception as e:
            logger.error(f"[NopeCHA] Recognition request error: {e}")
        return None

    async def solve_playwright_page(self, page, timeout_seconds: float = 30.0) -> bool:
        """
        Inspects an active Playwright / Patchright page for CAPTCHAs,
        solves them using NopeCHA, and injects the tokens back into the DOM.
        """
        try:
            # 1. Cloudflare Turnstile
            turnstile_el = await page.query_selector("[data-sitekey], .cf-turnstile, iframe[src*='challenges.cloudflare.com']")
            if turnstile_el:
                sitekey = await page.evaluate("""() => {
                    const el = document.querySelector('[data-sitekey]');
                    if (el && el.getAttribute('data-sitekey')) return el.getAttribute('data-sitekey');
                    const ifr = document.querySelector("iframe[src*='challenges.cloudflare.com']");
                    if (ifr) {
                        const m = ifr.src.match(/sitekey=([^&]+)/);
                        if (m) return m[1];
                    }
                    return null;
                }""")

                if sitekey and self.is_configured:
                    logger.info(f"[NopeCHA] Detected Cloudflare Turnstile with sitekey: {sitekey}")
                    token = await self.solve_token("turnstile", sitekey, page.url, timeout_seconds=timeout_seconds)
                    if token:
                        await page.evaluate("""(tok) => {
                            const inputs = document.querySelectorAll("input[name='cf-turnstile-response'], input[name='g-recaptcha-response']");
                            inputs.forEach(i => i.value = tok);
                            if (window.tsCallback) window.tsCallback(tok);
                        }""", token)
                        await page.wait_for_timeout(1000)
                        return True

            # 2. hCaptcha
            hcaptcha_el = await page.query_selector("iframe[src*='hcaptcha.com'], div.h-captcha")
            if hcaptcha_el and self.is_configured:
                sitekey = await page.evaluate("""() => {
                    const el = document.querySelector('[data-sitekey]');
                    return el ? el.getAttribute('data-sitekey') : null;
                }""")
                if sitekey:
                    logger.info(f"[NopeCHA] Detected hCaptcha with sitekey: {sitekey}")
                    token = await self.solve_token("hcaptcha", sitekey, page.url, timeout_seconds=timeout_seconds)
                    if token:
                        await page.evaluate("""(tok) => {
                            const el = document.querySelector("textarea[name='h-captcha-response']");
                            if (el) el.value = tok;
                            if (window.hcaptcha && window.hcaptcha.setResponse) window.hcaptcha.setResponse(tok);
                        }""", token)
                        await page.wait_for_timeout(1000)
                        return True

            # 3. reCAPTCHA v2 / v3
            recaptcha_el = await page.query_selector("iframe[src*='recaptcha'], div.g-recaptcha")
            if recaptcha_el and self.is_configured:
                sitekey = await page.evaluate("""() => {
                    const el = document.querySelector('[data-sitekey]');
                    if (el) return el.getAttribute('data-sitekey');
                    const ifr = document.querySelector("iframe[src*='google.com/recaptcha']");
                    if (ifr) {
                        const m = ifr.src.match(/k=([^&]+)/);
                        if (m) return m[1];
                    }
                    return null;
                }""")
                if sitekey:
                    logger.info(f"[NopeCHA] Detected reCAPTCHA with sitekey: {sitekey}")
                    token = await self.solve_token("recaptcha_v2", sitekey, page.url, timeout_seconds=timeout_seconds)
                    if token:
                        await page.evaluate("""(tok) => {
                            const el = document.querySelector("#g-recaptcha-response, textarea[name='g-recaptcha-response']");
                            if (el) el.value = tok;
                            if (window.___grecaptcha_cfg && window.___grecaptcha_cfg.clients) {
                                try {
                                    Object.values(window.___grecaptcha_cfg.clients).forEach(c => {
                                        Object.values(c).forEach(sub => {
                                            if (sub && typeof sub.callback === 'function') sub.callback(tok);
                                        });
                                    });
                                } catch(e) {}
                            }
                        }""", token)
                        await page.wait_for_timeout(1000)
                        return True

            # 4. Organic heuristic click on Cloudflare Turnstile checkbox (free fallback)
            for frame in page.frames:
                if any(cf_kw in frame.url for cf_kw in ["challenges.cloudflare.com", "turnstile", "cdn-cgi/challenge-platform"]):
                    try:
                        checkbox = await frame.query_selector("input[type='checkbox'], #challenge-stage, .ctp-checkbox-label, div[id*='success'], .mark")
                        if checkbox:
                            box = await checkbox.bounding_box()
                            if box:
                                logger.info("[CaptchaSolver] Attempting organic click on Cloudflare Turnstile checkbox...")
                                await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                                await asyncio.sleep(random.uniform(0.1, 0.25))
                                await checkbox.click()
                                await page.wait_for_timeout(2500)
                                return True
                    except Exception:
                        pass

        except Exception as e:
            logger.debug(f"[NopeCHA] solve_playwright_page check error: {e}")

        return False


nopecha_solver = NopeCHASolver()
