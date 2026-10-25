"""
modules/akamai_harvester.py — Akamai Bot Manager v2 Cookie & Sensor Harvester.

Inspired by luluhoc/akamai_v2_toolkit. Solves Akamai Bot Manager challenges by
orchestrating authentic browser sensor execution, validating the _abck cookie
clearance state (~0~), and caching cookies for high-speed curl_cffi reuse.

Akamai Cookie States:
  - _abck ending in ~-1~... indicates unverified / challenge state
  - _abck ending in ~0~... indicates human verification passed!
"""

import time
import json
import logging
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("scraper.modules.akamai")


class AkamaiHarvester:
    """
    Manages Akamai Bot Manager v2 sensor execution and clearance cookie extraction.
    """

    CACHE_FILE = Path(__file__).resolve().parent.parent / "akamai_tokens.json"

    def __init__(self, token_ttl_seconds: int = 1800):
        self.ttl = token_ttl_seconds
        self._cache: Dict[str, Any] = self._load_cache()

    def _load_cache(self) -> Dict[str, Any]:
        if self.CACHE_FILE.exists():
            try:
                with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def _save_cache(self) -> None:
        try:
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, indent=2)
        except Exception as e:
            logger.debug(f"[AkamaiHarvester] Save cache error: {e}")

    def is_cookie_cleared(self, abck_value: str) -> bool:
        """
        Validates if the Akamai _abck cookie is in the cleared state (~0~).
        """
        if not abck_value:
            return False
        # Akamai clears cookie when delimiter contains ~0~
        return "~0~" in abck_value or abck_value.endswith("~0")

    def get_token(self, domain_or_url: str) -> Optional[Dict[str, Any]]:
        """Retrieves cached valid Akamai cookies if still within TTL."""
        domain = urlparse(domain_or_url).netloc or domain_or_url
        data = self._cache.get(domain)
        if data:
            created_at = data.get("created_at", 0)
            if time.time() - created_at < self.ttl:
                if self.is_cookie_cleared(data.get("abck", "")):
                    return data
        return None

    async def harvest_with_patchright(
        self,
        url: str,
        wait_seconds: float = 6.0,
        max_attempts: int = 3,
    ) -> Optional[Dict[str, Any]]:
        """
        Launches Patchright, triggers natural mouse/scroll events to generate
        valid Akamai sensor data, and extracts the verified _abck cookie.
        """
        from patchright.async_api import async_playwright

        domain = urlparse(url).netloc or url
        logger.info(f"[AkamaiHarvester] Initiating sensor harvest for {domain}...")

        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            context = await browser.new_context(
                user_agent=ua,
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()

            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)

                # Trigger natural sensor events (move mouse, random scroll)
                for _ in range(max_attempts):
                    await page.mouse.move(250 + time.time() % 300, 300 + time.time() % 200)
                    await page.evaluate("window.scrollBy(0, 150);")
                    await asyncio.sleep(wait_seconds / max_attempts)

                cookies = await context.cookies()
                cookie_dict = {c["name"]: c["value"] for c in cookies}

                abck = cookie_dict.get("_abck", "")
                bm_sz = cookie_dict.get("bm_sz", "")

                is_cleared = self.is_cookie_cleared(abck)
                logger.info(f"[AkamaiHarvester] _abck present: {bool(abck)} | Verified cleared: {is_cleared}")

                if abck:
                    record = {
                        "domain": domain,
                        "abck": abck,
                        "bm_sz": bm_sz,
                        "cookies": cookie_dict,
                        "user_agent": ua,
                        "cleared": is_cleared,
                        "created_at": time.time(),
                    }
                    self._cache[domain] = record
                    self._save_cache()
                    return record
                else:
                    logger.warning(f"[AkamaiHarvester] No _abck cookie received from {domain}")
                    return None
            except Exception as e:
                logger.error(f"[AkamaiHarvester] Harvest error: {e}")
                return None
            finally:
                await browser.close()


akamai_harvester = AkamaiHarvester()
