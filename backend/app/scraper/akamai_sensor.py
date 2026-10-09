"""
akamai_sensor.py — Akamai Bot Manager v3 Sensor & Cookie Lifecycle Manager.
Inspired by jesterfoidchopped/akamai-v3-sensor and glizzykingdreko/akamai-v3-tools.

Features:
  - Akamai v3 sensor_data inspection & validation tracking
  - _abck cookie state analysis (evaluates ~0~ valid vs ~-1~ challenge states)
  - Intercepts _bm/_data telemetry POSTs in browser tiers
  - Automatically caches validated _abck / bm_sz session tokens into SessionManager
"""

import re
import time
import asyncio
import logging
from typing import Optional, Dict, Any, Tuple
from app.scraper.session_manager import session_manager


logger = logging.getLogger("pricehound.akamai_sensor")

AKAMAI_DOMAINS = {
    "bestbuy.com", "nike.com", "sephora.com", "homedepot.com",
    "lowes.com", "costco.com", "target.com", "dickssportinggoods.com"
}


class AkamaiSensorManager:
    """
    Manages Akamai v3 sensor validation and _abck cookie lifecycle.
    """

    @staticmethod
    def is_abck_valid(abck_cookie: str) -> bool:
        """
        Validates whether an _abck cookie represents an unlocked, valid session.
        In Akamai v3, ~0~ or ~0~... indicates a passed challenge, whereas ~-1~
        indicates an unvalidated or challenged session.
        """
        if not abck_cookie:
            return False
        # Akamai format: <token>~<status>~...
        if "~0~" in abck_cookie or abck_cookie.endswith("~0"):
            return True
        if "~-1~" in abck_cookie or abck_cookie.endswith("~-1"):
            return False
        return len(abck_cookie) > 30

    @staticmethod
    def is_akamai_protected(domain: str) -> bool:
        clean = domain.lower().removeprefix("www.")
        return any(d in clean for d in AKAMAI_DOMAINS)

    async def attach_akamai_listener(self, page, domain: str) -> asyncio.Event:
        """
        Attaches response listeners to track Akamai _bm/_data POSTs and _abck cookie updates.
        Returns an asyncio.Event that fires when a valid _abck cookie is confirmed.
        """
        import asyncio
        akamai_passed = asyncio.Event()

        async def on_response(response):
            try:
                url_lower = response.url.lower()
                if "/_bm/_data" in url_lower or "akamai" in url_lower:
                    if response.status == 200:
                        logger.info(f"[Akamai v3] Received successful _bm/_data telemetry response for {domain}")
                        # Check updated cookies
                        cookies = await page.context.cookies()
                        for c in cookies:
                            if c.get("name") == "_abck":
                                val = c.get("value", "")
                                if self.is_abck_valid(val):
                                    logger.info(f"[Akamai v3 SUCCESS] Harvested valid _abck cookie for {domain}")
                                    session_manager.set_cookie(domain, "_abck", val)
                                    akamai_passed.set()
                            elif c.get("name") == "bm_sz":
                                session_manager.set_cookie(domain, "bm_sz", c.get("value", ""))
            except Exception as e:
                logger.debug(f"[Akamai listener exception] {e}")

        page.on("response", on_response)
        return akamai_passed


akamai_sensor = AkamaiSensorManager()
