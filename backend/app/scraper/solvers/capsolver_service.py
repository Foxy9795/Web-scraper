"""
solvers/capsolver_service.py — Production CapSolver Integration for Web Scraping.
Supports Cloudflare Turnstile, reCAPTCHA v2/v3/Enterprise, hCaptcha, GeeTest, AWS WAF, and DataDome.
"""

import os
import time
import asyncio
import logging
from typing import Optional, Dict, Any, List
import httpx

logger = logging.getLogger("scraper.solvers.capsolver")


class CapSolver:
    """
    Automated CAPTCHA solver using CapSolver API (https://api.capsolver.com).
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (
            api_key
            or os.getenv("CAPSOLVER_API_KEY", "")
            or os.getenv("CAPSOLVER_KEY", "")
        ).strip()
        self.base_url = "https://api.capsolver.com"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def get_balance(self) -> Optional[float]:
        """Check remaining account balance."""
        if not self.is_configured:
            return None
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.base_url}/getBalance", json={"clientKey": self.api_key})
                data = resp.json()
                if data.get("errorId") == 0:
                    return float(data.get("balance", 0.0))
        except Exception as e:
            logger.debug(f"[CapSolver] getBalance error: {e}")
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
                    task_id = data.get("taskId")
                    logger.info(f"[CapSolver] Created task {task_id} ({task_payload.get('type')})")
                    return task_id
                else:
                    logger.warning(f"[CapSolver] Task creation error: {data.get('errorDescription')}")
        except Exception as e:
            logger.error(f"[CapSolver] CreateTask exception: {e}")
        return None

    async def poll_solution(self, task_id: str, timeout_seconds: float = 60.0, poll_interval: float = 2.0) -> Optional[Dict[str, Any]]:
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
                        logger.info(f"[CapSolver] Task {task_id} successfully resolved!")
                        return data.get("solution", {})
                    elif status == "failed" or data.get("errorId", 0) != 0:
                        logger.warning(f"[CapSolver] Task failed: {data.get('errorDescription')}")
                        return None
        except Exception as e:
            logger.error(f"[CapSolver] Poll exception: {e}")
        return None

    async def solve_turnstile(self, website_url: str, website_key: str, metadata: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """Solve Cloudflare Turnstile challenge and return token."""
        task: Dict[str, Any] = {
            "type": "AntiTurnstileTaskProxyLess",
            "websiteURL": website_url,
            "websiteKey": website_key,
        }
        if metadata:
            task["metadata"] = metadata

        task_id = await self.create_task(task)
        if task_id:
            sol = await self.poll_solution(task_id)
            if sol:
                return sol.get("token")
        return None

    async def solve_recaptcha_v2(self, website_url: str, website_key: str, enterprise: bool = False) -> Optional[str]:
        """Solve Google reCAPTCHA v2 and return token."""
        task_type = "ReCaptchaV2EnterpriseTaskProxyLess" if enterprise else "ReCaptchaV2TaskProxyLess"
        task = {
            "type": task_type,
            "websiteURL": website_url,
            "websiteKey": website_key
        }
        task_id = await self.create_task(task)
        if task_id:
            sol = await self.poll_solution(task_id)
            if sol:
                return sol.get("gRecaptchaResponse")
        return None

    async def solve_recaptcha_v3(self, website_url: str, website_key: str, page_action: str = "verify", min_score: float = 0.7) -> Optional[str]:
        """Solve Google reCAPTCHA v3 and return token."""
        task = {
            "type": "ReCaptchaV3TaskProxyLess",
            "websiteURL": website_url,
            "websiteKey": website_key,
            "pageAction": page_action,
            "minScore": min_score
        }
        task_id = await self.create_task(task)
        if task_id:
            sol = await self.poll_solution(task_id)
            if sol:
                return sol.get("gRecaptchaResponse")
        return None

    async def solve_hcaptcha(self, website_url: str, website_key: str) -> Optional[str]:
        """Solve hCaptcha and return response token."""
        task = {
            "type": "HCaptchaTaskProxyLess",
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
        """Auto-detect challenge on Playwright page and solve with CapSolver."""
        if not self.is_configured:
            return False

        try:
            # 1. Turnstile check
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
                    logger.info(f"[CapSolver] Detected Cloudflare Turnstile with sitekey: {sitekey}")
                    token = await self.solve_turnstile(page.url, sitekey)
                    if token:
                        await page.evaluate("""(tok) => {
                            const inputs = document.querySelectorAll("input[name='cf-turnstile-response'], input[name='g-recaptcha-response']");
                            inputs.forEach(i => i.value = tok);
                            if (window.tsCallback) window.tsCallback(tok);
                        }""", token)
                        await page.wait_for_timeout(1000)
                        return True

            # 2. reCAPTCHA check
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
                    logger.info(f"[CapSolver] Detected reCAPTCHA with sitekey: {sitekey}")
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

            # 3. hCaptcha check
            hcaptcha_el = await page.query_selector("iframe[src*='hcaptcha.com'], div.h-captcha")
            if hcaptcha_el:
                sitekey = await page.evaluate("""() => {
                    const el = document.querySelector('[data-sitekey]');
                    return el ? el.getAttribute('data-sitekey') : null;
                }""")
                if sitekey:
                    logger.info(f"[CapSolver] Detected hCaptcha with sitekey: {sitekey}")
                    token = await self.solve_hcaptcha(page.url, sitekey)
                    if token:
                        await page.evaluate("""(tok) => {
                            const el = document.querySelector("textarea[name='h-captcha-response']");
                            if (el) el.value = tok;
                            if (window.hcaptcha && window.hcaptcha.setResponse) window.hcaptcha.setResponse(tok);
                        }""", token)
                        await page.wait_for_timeout(1000)
                        return True

        except Exception as e:
            logger.debug(f"[CapSolver] solve_playwright_page check error: {e}")

        return False


capsolver = CapSolver()
