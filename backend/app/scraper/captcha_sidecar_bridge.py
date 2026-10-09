"""
captcha_sidecar_bridge.py — Local HTTP CAPTCHA Solver Sidecar Connector for PriceHound Gen 5.
Compatible with waguriagentic/captcha-solver, CloakBrowser, and FlareSolverr.

Provides zero-cost local automated solving for:
  - Cloudflare Turnstile & cf_clearance
  - AWS WAF (aws-waf-token & silent JS challenges)
  - reCAPTCHA v2 / v3 / Enterprise
  - hCaptcha (checkbox & invisible)
"""

import os
import json
import logging
from typing import Optional, Dict, Any, Tuple
import httpx
from app.core.config import settings
from app.scraper.session_manager import session_manager

logger = logging.getLogger("pricehound.captcha_sidecar")


class CaptchaSidecarBridge:
    """
    Client for local HTTP anti-detect CAPTCHA solving sidecars.
    Integrates with CloakBrowser / waguriagentic / FlareSolverr sidecars.
    """

    def __init__(self, sidecar_url: Optional[str] = None):
        self.sidecar_url = (
            sidecar_url
            or getattr(settings, "CAPTCHA_SOLVER_SIDECAR_URL", "")
            or os.getenv("CAPTCHA_SOLVER_SIDECAR_URL", "")
        ).strip().rstrip("/")

    @property
    def is_enabled(self) -> bool:
        return bool(self.sidecar_url)

    async def solve_challenge(
        self,
        url: str,
        challenge_type: str = "auto",
        proxy: Optional[str] = None,
        timeout_seconds: float = 60.0
    ) -> Tuple[Optional[str], Optional[Dict[str, str]]]:
        """
        Submits a URL with an active challenge to the local HTTP sidecar.
        Returns: (decrypted_html, cleared_cookies_dict)
        """
        if not self.is_enabled:
            return None, None

        payload: Dict[str, Any] = {
            "url": url,
            "type": challenge_type,
            "maxTimeout": int(timeout_seconds * 1000)
        }
        if proxy:
            payload["proxy"] = proxy

        endpoints = [
            f"{self.sidecar_url}/solve",
            f"{self.sidecar_url}/v1",
            f"{self.sidecar_url}/api/solve",
            f"{self.sidecar_url}"
        ]

        for ep in endpoints:
            try:
                async with httpx.AsyncClient(timeout=timeout_seconds + 5.0) as client:
                    resp = await client.post(ep, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        html = None
                        cookies_dict = {}

                        # Format 1: waguriagentic / CloakBrowser sidecar
                        if "cookies" in data or "html" in data:
                            html = data.get("html") or data.get("response") or data.get("content")
                            raw_cookies = data.get("cookies", {})
                            if isinstance(raw_cookies, dict):
                                cookies_dict = raw_cookies
                            elif isinstance(raw_cookies, list):
                                for c in raw_cookies:
                                    if "name" in c and "value" in c:
                                        cookies_dict[c["name"]] = c["value"]

                        # Format 2: FlareSolverr format
                        elif data.get("status") == "ok" and "solution" in data:
                            sol = data["solution"]
                            html = sol.get("response")
                            for c in sol.get("cookies", []):
                                if "name" in c and "value" in c:
                                    cookies_dict[c["name"]] = c["value"]

                        if html or cookies_dict:
                            logger.info(f"[Sidecar Solver SUCCESS] Resolved challenge for {url}")
                            # Persist harvested cookies into session_manager
                            if cookies_dict:
                                from urllib.parse import urlparse
                                domain = urlparse(url).netloc.lower().removeprefix("www.")
                                for k, v in cookies_dict.items():
                                    session_manager.set_cookie(domain, k, v)
                            return html, cookies_dict
            except Exception as e:
                logger.debug(f"[Sidecar Solver Endpoint {ep}]: {e}")

        return None, None


captcha_sidecar = CaptchaSidecarBridge()
