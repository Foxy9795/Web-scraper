"""
PriceHound Gen 5 — Kasada & Akamai Telemetry Token Bridge & Pre-Warming Cache.
Pre-warms sessions on enterprise domain roots to compute Proof-of-Work (PoW) scripts,
intercepts active telemetry headers (x-kpsdk-ct, x-kpsdk-st, x-kpsdk-cd, _abck), and
pipes them into high-speed curl_cffi HTTP/2 sessions.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("pricehound.token_bridge")


@dataclass
class CachedTelemetrySession:
    domain: str
    headers: Dict[str, str] = field(default_factory=dict)
    cookies: Dict[str, str] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    ttl_seconds: float = 600.0  # 10 minutes default lifespan

    @property
    def is_valid(self) -> bool:
        return (time.time() - self.created_at) < self.ttl_seconds and bool(self.headers or self.cookies)


class TelemetryTokenBridge:
    """
    Manages session pre-warming and token bridge caching for Kasada, Akamai,
    and PerimeterX protected targets.
    """

    def __init__(self):
        self._cache: Dict[str, CachedTelemetrySession] = {}
        self._lock = asyncio.Lock()

    def get_cached_telemetry(self, domain: str) -> Optional[CachedTelemetrySession]:
        """Retrieves cached telemetry headers/cookies if still valid."""
        clean_d = domain.lower().replace("www.", "").strip()
        session = self._cache.get(clean_d)
        if session and session.is_valid:
            logger.info(f"[TokenBridge] Reusing valid cached telemetry tokens for {clean_d} (age: {int(time.time() - session.created_at)}s)")
            return session
        return None

    async def prewarm_domain_session(self, url: str, proxy: Optional[str] = None) -> Optional[CachedTelemetrySession]:
        """
        Launches a headless browser session on the target root domain,
        allows Kasada/Akamai Proof-of-Work scripts to complete, intercepts
        the resulting telemetry headers/cookies, and stores them in cache.
        """
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().replace("www.", "").strip()
        root_url = f"{parsed.scheme}://{parsed.netloc}/"

        async with self._lock:
            # Check cache again inside lock to prevent redundant browser pre-warms
            existing = self.get_cached_telemetry(domain)
            if existing:
                return existing

            logger.info(f"[TokenBridge] Pre-warming session on {root_url} to generate PoW telemetry...")
            try:
                from camoufox.async_api import AsyncCamoufox
                proxy_dict = {"server": proxy} if proxy else None
                
                captured_headers: Dict[str, str] = {}
                captured_cookies: Dict[str, str] = {}

                async with AsyncCamoufox(
                    headless=True,
                    humanize=2.0,
                    os="windows",
                    proxy=proxy_dict
                ) as browser:
                    context = await browser.new_context()
                    page = await context.new_page()

                    # Intercept telemetry headers from outgoing requests
                    def on_request(req):
                        for h_name, h_val in req.headers.items():
                            if h_name.lower().startswith("x-kpsdk-") or h_name.lower().startswith("x-px-"):
                                captured_headers[h_name] = h_val

                    page.on("request", on_request)

                    # Navigate to root domain to trigger initial PoW challenge
                    await page.goto(root_url, timeout=30000, wait_until="domcontentloaded")

                    # Allow Kasada / Akamai / PerimeterX background workers to solve PoW (up to 6s)
                    for _ in range(6):
                        await page.wait_for_timeout(1000)
                        if any(k.startswith("x-kpsdk-") for k in captured_headers):
                            logger.info(f"[TokenBridge] Captured Kasada telemetry headers: {list(captured_headers.keys())}")
                            break

                    # Collect cookies
                    cookies_list = await context.cookies()
                    for c in cookies_list:
                        captured_cookies[c["name"]] = c["value"]

                    # Cache the active session
                    telemetry_session = CachedTelemetrySession(
                        domain=domain,
                        headers=captured_headers,
                        cookies=captured_cookies,
                        created_at=time.time(),
                        ttl_seconds=600.0
                    )
                    self._cache[domain] = telemetry_session
                    logger.info(f"[TokenBridge] Session pre-warmed for {domain} (Cookies: {len(captured_cookies)}, Headers: {len(captured_headers)})")
                    return telemetry_session

            except Exception as e:
                logger.debug(f"[TokenBridge] Pre-warming error for {domain}: {e}")
                return None


# Global singleton instance
token_bridge = TelemetryTokenBridge()
