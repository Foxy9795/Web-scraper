"""
solvers/anticaptcha_service.py — Anti-Captcha.com Integration for Web Scraping.
Supports Cloudflare Turnstile, reCAPTCHA v2/v3, hCaptcha, and GeeTest.
"""

import os
import time
import asyncio
import logging
from typing import Optional, Dict, Any
import httpx

logger = logging.getLogger("scraper.solvers.anticaptcha")


class AntiCaptchaSolver:
    """
    Automated CAPTCHA solver using Anti-Captcha API (https://anti-captcha.com).
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (
            api_key
            or os.getenv("ANTICAPTCHA_API_KEY", "")
            or os.getenv("ANTI_CAPTCHA_KEY", "")
        ).strip()
        self.base_url = "https://api.anti-captcha.com"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def get_balance(self) -> Optional[float]:
        """Check remaining balance."""
        if not self.is_configured:
            return None
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.base_url}/getBalance", json={"clientKey": self.api_key})
                data = resp.json()
                if data.get("errorId") == 0:
                    return float(data.get("balance", 0.0))
        except Exception as e:
            logger.debug(f"[AntiCaptcha] Balance error: {e}")
        return None

    async def create_task(self, task_payload: Dict[str, Any]) -> Optional[int]:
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
                    logger.info(f"[AntiCaptcha] Created task {task_id} ({task_payload.get('type')})")
                    return task_id
                else:
                    logger.warning(f"[AntiCaptcha] Task creation error: {data.get('errorDescription')}")
        except Exception as e:
            logger.error(f"[AntiCaptcha] createTask error: {e}")
        return None

    async def poll_solution(self, task_id: int, timeout_seconds: float = 60.0, poll_interval: float = 2.5) -> Optional[Dict[str, Any]]:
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
                        logger.info(f"[AntiCaptcha] Task {task_id} successfully resolved!")
                        return data.get("solution", {})
                    elif status == "failed" or data.get("errorId", 0) != 0:
                        logger.warning(f"[AntiCaptcha] Task failed: {data.get('errorDescription')}")
                        return None
        except Exception as e:
            logger.error(f"[AntiCaptcha] Poll error: {e}")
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


anticaptcha_solver = AntiCaptchaSolver()
