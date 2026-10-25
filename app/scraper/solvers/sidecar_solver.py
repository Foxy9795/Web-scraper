"""
solvers/sidecar_solver.py — Local HTTP CAPTCHA Solver Sidecar Connector.
Compatible with FlareSolverr, CloakBrowser, and waguriagentic/captcha-solver.
Provides zero-cost local automated solving for Cloudflare Turnstile, cf_clearance, and WAF challenges.
"""

import os
import logging
from typing import Optional, Dict, Any, Tuple
import httpx

logger = logging.getLogger("scraper.solvers.sidecar")


class SidecarCaptchaBridge:
    """
    Client for local HTTP anti-detect CAPTCHA solving sidecars (FlareSolverr / CloakBrowser).
    """

    def __init__(self, sidecar_url: Optional[str] = None):
        self.sidecar_url = (
            sidecar_url
            or os.getenv("CAPTCHA_SIDECAR_URL", "")
            or os.getenv("FLARESOLVERR_URL", "")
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
            "cmd": "request.get",
            "url": url,
            "maxTimeout": int(timeout_seconds * 1000)
        }
        if proxy:
            payload["proxy"] = {"url": proxy}

        endpoints = [
            f"{self.sidecar_url}/v1",
            f"{self.sidecar_url}/solve",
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

                        # FlareSolverr format
                        if data.get("status") == "ok" and "solution" in data:
                            sol = data["solution"]
                            html = sol.get("response")
                            for c in sol.get("cookies", []):
                                if "name" in c and "value" in c:
                                    cookies_dict[c["name"]] = c["value"]

                        # Custom / CloakBrowser format
                        elif "cookies" in data or "html" in data:
                            html = data.get("html") or data.get("response") or data.get("content")
                            raw_cookies = data.get("cookies", {})
                            if isinstance(raw_cookies, dict):
                                cookies_dict = raw_cookies
                            elif isinstance(raw_cookies, list):
                                for c in raw_cookies:
                                    if "name" in c and "value" in c:
                                        cookies_dict[c["name"]] = c["value"]

                        if html or cookies_dict:
                            logger.info(f"[Sidecar Solver] Resolved challenge for {url}")
                            return html, cookies_dict

            except Exception as e:
                logger.debug(f"[Sidecar Solver] Endpoint {ep} failed: {e}")

        return None, None


sidecar_bridge = SidecarCaptchaBridge()
