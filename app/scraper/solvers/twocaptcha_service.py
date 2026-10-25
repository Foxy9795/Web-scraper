"""
solvers/twocaptcha_service.py — 2Captcha Integration for Web Scraping.
Supports Cloudflare Turnstile, reCAPTCHA v2/v3, hCaptcha, GeeTest, and Amazon WAF challenges.
"""

import os
import time
import asyncio
import logging
from typing import Optional, Dict, Any
import httpx

logger = logging.getLogger("scraper.solvers.twocaptcha")


class TwoCaptchaSolver:
    """
    Automated CAPTCHA solver using 2Captcha API (https://2captcha.com / https://api.2captcha.com).
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (
            api_key
            or os.getenv("TWOCAPTCHA_API_KEY", "")
            or os.getenv("TWO_CAPTCHA_KEY", "")
            or os.getenv("2CAPTCHA_API_KEY", "")
        ).strip()
        self.base_url = "https://api.2captcha.com"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def get_balance(self) -> Optional[float]:
        """Check 2Captcha balance."""
        if not self.is_configured:
            return None
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.base_url}/getBalance", json={"clientKey": self.api_key})
                data = resp.json()
                if data.get("errorId") == 0:
                    return float(data.get("balance", 0.0))
        except Exception as e:
            logger.debug(f"[2Captcha] Balance error: {e}")
        return None

    async def create_task(self, task_payload: Dict[str, Any]) -> Optional[str]:
        """Create a task and return taskId."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{self.base_url}/createTask",
                    json={"clientKey": self.api_key, "task": task_payload}
                )
                data = resp.json()
                if data.get("errorId") == 0:
                    task_id = str(data.get("taskId"))
                    logger.info(f"[2Captcha] Created task {task_id} ({task_payload.get('type')})")
                    return task_id
                else:
                    logger.warning(f"[2Captcha] Task creation error: {data.get('errorDescription')}")
        except Exception as e:
            logger.error(f"[2Captcha] createTask exception: {e}")
        return None

    async def poll_solution(self, task_id: str, timeout_seconds: float = 60.0, poll_interval: float = 2.5) -> Optional[Dict[str, Any]]:
        """Poll task until status is ready."""
        start_time = time.time()
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                while time.time() - start_time < timeout_seconds:
                    await asyncio.sleep(poll_interval)
                    resp = await client.post(
                        f"{self.base_url}/getTaskResult",
                        json={"clientKey": self.api_key, "taskId": task_id}
                    )
                    data = resp.json()
                    status = data.get("status")
                    if status == "ready":
                        logger.info(f"[2Captcha] Task {task_id} successfully resolved!")
                        return data.get("solution", {})
                    elif status == "failed" or data.get("errorId", 0) != 0:
                        logger.warning(f"[2Captcha] Task failed: {data.get('errorDescription')}")
                        return None
        except Exception as e:
            logger.error(f"[2Captcha] Poll exception: {e}")
        return None

    async def solve_turnstile(self, website_url: str, website_key: str, action: Optional[str] = None) -> Optional[str]:
        """Solve Cloudflare Turnstile challenge."""
        task: Dict[str, Any] = {
            "type": "TurnstileTaskProxyless",
            "websiteURL": website_url,
            "websiteKey": website_key,
        }
        if action:
            task["action"] = action

        task_id = await self.create_task(task)
        if task_id:
            sol = await self.poll_solution(task_id)
            if sol:
                return sol.get("token")
        return None

    async def solve_recaptcha_v2(self, website_url: str, website_key: str) -> Optional[str]:
        """Solve reCAPTCHA v2 challenge."""
        task = {
            "type": "RecaptchaV2TaskProxyless",
            "websiteURL": website_url,
            "websiteKey": website_key
        }
        task_id = await self.create_task(task)
        if task_id:
            sol = await self.poll_solution(task_id)
            if sol:
                return sol.get("gRecaptchaResponse")
        return None

    async def solve_hcaptcha(self, website_url: str, website_key: str) -> Optional[str]:
        """Solve hCaptcha challenge."""
        task = {
            "type": "HCaptchaTaskProxyless",
            "websiteURL": website_url,
            "websiteKey": website_key
        }
        task_id = await self.create_task(task)
        if task_id:
            sol = await self.poll_solution(task_id)
            if sol:
                return sol.get("gRecaptchaResponse")
        return None

    async def solve_playwright_page(self, page, timeout_seconds: float = 30.0) -> bool:
        """Auto-detect challenge on Playwright page and solve with 2Captcha."""
        if not self.is_configured:
            return False

        try:
            # 1. Turnstile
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
                if sitekey:
                    logger.info(f"[2Captcha] Detected Cloudflare Turnstile with sitekey: {sitekey}")
                    token = await self.solve_turnstile(page.url, sitekey)
                    if token:
                        await page.evaluate("""(tok) => {
                            const inputs = document.querySelectorAll("input[name='cf-turnstile-response'], input[name='g-recaptcha-response']");
                            inputs.forEach(i => i.value = tok);
                            if (window.tsCallback) window.tsCallback(tok);
                        }""", token)
                        await page.wait_for_timeout(1000)
                        return True

            # 2. reCAPTCHA
            recaptcha_el = await page.query_selector("iframe[src*='recaptcha'], div.g-recaptcha")
            if recaptcha_el:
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
                    logger.info(f"[2Captcha] Detected reCAPTCHA with sitekey: {sitekey}")
                    token = await self.solve_recaptcha_v2(page.url, sitekey)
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

        except Exception as e:
            logger.debug(f"[2Captcha] solve_playwright_page check error: {e}")

        return False


twocaptcha_solver = TwoCaptchaSolver()
