"""
flaresolverr_bridge.py — Optional FlareSolverr Proxy Connector for PriceHound Gen 5.
Bypasses Cloudflare & DDoS-GUARD challenge pages by delegating to a local or remote FlareSolverr daemon.
"""

import os
import logging
from typing import Optional, Tuple
import httpx
from app.core.config import settings
from app.scraper.base_parser import ScrapedData

logger = logging.getLogger("pricehound.flaresolverr")


class FlareSolverrBridge:
    """
    Client for FlareSolverr v1 API (http://localhost:8191/v1).
    """

    def __init__(self, endpoint: Optional[str] = None):
        self.endpoint = (endpoint or os.getenv("FLARESOLVERR_URL", "")).strip()

    @property
    def is_enabled(self) -> bool:
        return bool(self.endpoint)

    async def solve_url(self, url: str, max_timeout_ms: int = 45000) -> Tuple[Optional[str], Optional[dict]]:
        """
        Sends a request command to FlareSolverr and returns (html_content, cookies_dict).
        """
        if not self.is_enabled:
            return None, None

        payload = {
            "cmd": "request.get",
            "url": url,
            "maxTimeout": max_timeout_ms
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(self.endpoint, json=payload)
                data = resp.json()
                if data.get("status") == "ok":
                    solution = data.get("solution", {})
                    html = solution.get("response")
                    cookies_list = solution.get("cookies", [])
                    cookies_dict = {c["name"]: c["value"] for c in cookies_list if "name" in c and "value" in c}
                    logger.info(f"[FlareSolverr SUCCESS] Solved Cloudflare challenge for {url}")
                    return html, cookies_dict
                else:
                    logger.warning(f"[FlareSolverr FAILED] {data.get('message')}")
        except Exception as e:
            logger.debug(f"[FlareSolverr Error] {e}")

        return None, None


flaresolverr_bridge = FlareSolverrBridge()
