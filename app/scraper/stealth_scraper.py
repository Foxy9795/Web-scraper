"""
PriceHound Gen 6 — Stealth Scraper Engine
Unified high-level stealth scraping orchestrator that integrates:
- JA4/TLS ClientHello Fingerprint Emulation (`stealth_engine.py`)
- Anti-Bot Wall & Challenge Detection (`antibot_detector.py`, `cascade_helpers.py`)
- Active CAPTCHA & Challenge Auto-Solving (`captcha_manager.py`)
- Cloudflare & Akamai Harvesters (`cf_clearance_harvester.py`, `akamai_harvester.py`)
- Resource-Optimized Browser Pool with MutationObserver DOM Stability (`browser_pool.py`)
- Smart Dynamic Escalation (`smart_escalator.py`)
- Zero-DOM Enterprise Mobile Microservices (`enterprise_mobile_resolvers.py`)
"""

import asyncio
import logging
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urlparse

from app.scraper.base_parser import ScrapedData
from app.scraper.cascade import ScraperCascade
from app.scraper.stealth_engine import StealthProfileGenerator, BrowserFingerprint
from app.scraper.smart_escalator import SmartEscalationEngine
from app.scraper.browser_pool import BrowserPoolManager
from app.scraper.solvers.captcha_manager import captcha_manager
from app.scraper.enterprise_mobile_resolvers import EnterpriseMobileResolvers
from app.scraper.modules.cf_clearance_harvester import cf_clearance_harvester
from app.scraper.modules.akamai_harvester import akamai_harvester
from app.scraper.session_manager import session_manager

logger = logging.getLogger("pricehound.stealth_scraper")


class StealthScraper:
    """
    Automated stealth scraper providing end-to-end anti-bot evasion,
    fingerprint matching, and challenge clearance.
    """

    def __init__(self, cascade: Optional[ScraperCascade] = None):
        self.cascade = cascade or ScraperCascade()
        self.escalator = SmartEscalationEngine()
        self.captcha = captcha_manager

    async def scrape(self, url: str) -> Tuple[Optional[ScrapedData], str]:
        """
        Public scrape entrypoint that coordinates zero-DOM mobile resolvers,
        cached clearance tokens, smart escalation, and multi-layer cascade fallback.
        """
        domain = urlparse(url).netloc.lower().removeprefix("www.").strip()

        # 1. Zero-DOM Mobile API Fast Path (<150ms)
        try:
            mob_data, mob_layer = await EnterpriseMobileResolvers.try_resolve(url)
            if mob_data and ((mob_data.price and mob_data.price > 0) or mob_data.title):
                logger.info(f"[StealthScraper: Mobile API SUCCESS] {domain} -> {mob_data.title[:40]} (${mob_data.price}) via {mob_layer}")
                return mob_data, mob_layer
        except Exception as e:
            logger.debug(f"[StealthScraper] Mobile resolver error: {e}")

        # 2. Check for existing Cloudflare clearance token
        cf_token = cf_clearance_harvester.get_token(domain)
        if cf_token:
            cookies = cf_token.get("cookies", {})
            if cookies:
                session_manager.store_cookies(domain, cookies)

        # 3. Check for existing Akamai clearance token
        ak_token = akamai_harvester.get_token(domain)
        if ak_token:
            cookies = ak_token.get("cookies", {})
            if cookies:
                session_manager.store_cookies(domain, cookies)

        # 4. Standard Smart Cascade Scrape with Active Solving
        return await self.cascade.scrape(url)

    async def scrape_with_stealth_profile(self, url: str, browser: str = "chrome") -> Tuple[Optional[ScrapedData], str]:
        """
        Executes a scrape using mathematically synchronized JA4/TLS ClientHello fingerprints.
        """
        fingerprint: BrowserFingerprint = StealthProfileGenerator.generate(browser=browser, os_platform="windows")
        headers = fingerprint.to_headers()
        domain = urlparse(url).netloc.lower().removeprefix("www.").strip()

        try:
            from curl_cffi.requests import AsyncSession
            cookies = session_manager.get_cookies(domain)
            from app.scraper.browser_identity import CHROME_TARGET
            async with AsyncSession(impersonate=CHROME_TARGET, cookies=cookies) as s:
                resp = await s.get(url, headers=headers, timeout=12)
                if resp.status_code == 200 and resp.text:
                    from app.scraper.cascade_helpers import is_challenge_page
                    if not is_challenge_page(resp.text, resp.status_code):
                        data, tag = self.cascade._extract_product_from_html(resp.text, url, domain, None, "L2_STEALTH_JA4")
                        if data:
                            return data, "L2_STEALTH_JA4"
        except Exception as e:
            logger.debug(f"[StealthScraper] JA4 fetch error: {e}")

        # Fallback to standard cascade
        return await self.cascade.scrape(url)


# Global default instance
stealth_scraper = StealthScraper()
