"""
modules/cf_clearance_harvester.py — Zero-Cost Cloudflare cf_clearance Cookie Harvester.
Harvests valid `cf_clearance` cookies and matching user-agents using headless Patchright
or SeleniumBase UC, caching them locally so curl_cffi can bypass Cloudflare at raw HTTP speed.
"""

from app.scraper.browser_identity import CHROME_TARGET, CHROME_WIN_UA
import os
import json
import time
import asyncio
import logging
from typing import Optional, Dict, Any, Tuple
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger("scraper.modules.cf_clearance")


class CFClearanceHarvester:
    """
    Automated background harvester and cache manager for Cloudflare clearance tokens.
    """

    CACHE_FILE = Path(__file__).resolve().parent.parent / "cf_tokens.json"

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
            logger.debug(f"[CFClearance] Save cache error: {e}")

    def get_token(self, domain_or_url: str) -> Optional[Dict[str, Any]]:
        """Get cached clearance cookies if not expired."""
        raw = (urlparse(domain_or_url).netloc or domain_or_url).lower().strip()
        candidates = [raw, raw.removeprefix("www."), f"www.{raw.removeprefix('www.')}"]
        for domain in candidates:
            data = self._cache.get(domain)
            if data:
                # Check if token is still within TTL
                created_at = data.get("created_at", 0)
                if time.time() - created_at < self.ttl:
                    return data

            # Check turnstile_solver clearance_store
            try:
                from app.scraper.solvers.turnstile_solver import clearance_store
                ts_data = clearance_store.get(domain)
                if ts_data:
                    return ts_data
            except Exception:
                pass

        return None

    async def harvest_with_patchright(self, url: str, wait_seconds: float = 6.0) -> Optional[Dict[str, Any]]:
        """
        Launches Patchright, solves Turnstile, extracts cf_clearance, and saves to cache.
        """
        from patchright.async_api import async_playwright

        domain = urlparse(url).netloc or url
        logger.info(f"[CFClearance] Harvesting token for {domain} with Patchright...")

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            ua = CHROME_WIN_UA
            context = await browser.new_context(user_agent=ua)
            page = await context.new_page()

            try:
                await page.goto(url, wait_until="networkidle", timeout=30000)
                await asyncio.sleep(wait_seconds)

                # Check if challenge exists and solve
                from solvers.captcha_manager import captcha_manager
                await captcha_manager.solve_page(page)

                cookies = await context.cookies()
                cookie_dict = {c["name"]: c["value"] for c in cookies}

                if "cf_clearance" in cookie_dict:
                    record = {
                        "domain": domain,
                        "cf_clearance": cookie_dict["cf_clearance"],
                        "cookies": cookie_dict,
                        "user_agent": ua,
                        "created_at": time.time(),
                    }
                    self._cache[domain] = record
                    self._save_cache()
                    logger.info(f"[CFClearance] Successfully harvested cf_clearance for {domain}!")
                    return record
                else:
                    logger.warning(f"[CFClearance] No cf_clearance cookie found after navigation to {url}")
            except Exception as e:
                logger.error(f"[CFClearance] Harvest error: {e}")
            finally:
                await browser.close()

        return None

    def get_curl_session(self, url: str):
        """
        Returns a configured curl_cffi session with valid cf_clearance and matching user-agent.
        """
        from curl_cffi.requests import Session

        domain = urlparse(url).netloc or url
        token_data = self.get_token(domain)

        if not token_data:
            # Harvest synchronously via asyncio.run
            token_data = asyncio.run(self.harvest_with_patchright(url))

        session = Session(impersonate=CHROME_TARGET)
        if token_data:
            session.headers.update({"User-Agent": token_data["user_agent"]})
            for k, v in token_data.get("cookies", {}).items():
                session.cookies.set(k, v, domain=domain)

        return session


cf_clearance_harvester = CFClearanceHarvester()
