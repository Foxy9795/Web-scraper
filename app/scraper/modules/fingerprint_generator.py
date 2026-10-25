"""
modules/fingerprint_generator.py — Statistical Browser Fingerprint Synthesizer.
Uses browserforge to generate mathematically consistent, realistic fingerprints
and headers across Chrome, Firefox, Safari, Windows, macOS, Linux, and iOS.
"""

import random
import logging
from typing import Optional, Dict, Any, List

try:
    from browserforge.fingerprints import FingerprintGenerator
    from browserforge.headers import HeaderGenerator
    HAS_BROWSERFORGE = True
except ImportError:
    HAS_BROWSERFORGE = False

logger = logging.getLogger("scraper.modules.fingerprint")


class FingerprintFactory:
    """
    Factory for producing realistic, statistically valid browser fingerprints
    that pass CreepJS, FingerprintJS Pro, and Cloudflare correlation checks.
    """

    def __init__(self):
        self._fp_gen = FingerprintGenerator() if HAS_BROWSERFORGE else None
        self._hdr_gen = HeaderGenerator() if HAS_BROWSERFORGE else None

    def generate_headers(
        self,
        browser: str = "chrome",
        os_name: str = "windows",
        device: str = "desktop",
    ) -> Dict[str, str]:
        """Generate statistically correlated HTTP request headers."""
        if self._hdr_gen:
            try:
                b = browser.lower()
                o = os_name.lower()
                return self._hdr_gen.generate(browser=b, os=o)
            except Exception as e:
                logger.debug(f"[FingerprintFactory] Header generation fallback: {e}")

        # Fallback static headers
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }

    def generate_playwright_context_options(
        self,
        browser: str = "chrome",
        os_name: str = "windows",
    ) -> Dict[str, Any]:
        """
        Generates matched launch parameters for Playwright / Patchright browser contexts:
        viewport, user_agent, locale, timezone, and screen resolution.
        """
        if self._fp_gen:
            try:
                fp = self._fp_gen.generate(browser=browser, os=os_name)
                return {
                    "user_agent": fp.navigator.userAgent,
                    "viewport": {
                        "width": fp.screen.width,
                        "height": fp.screen.height,
                    },
                    "screen": {
                        "width": fp.screen.width,
                        "height": fp.screen.height,
                    },
                    "device_scale_factor": 1,
                    "locale": "en-US",
                    "timezone_id": "America/New_York",
                    "extra_http_headers": self.generate_headers(browser, os_name),
                }
            except Exception as e:
                logger.debug(f"[FingerprintFactory] FP generation fallback: {e}")

        # Default fallback
        return {
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "viewport": {"width": 1920, "height": 1080},
            "locale": "en-US",
            "timezone_id": "America/New_York",
        }


fingerprint_factory = FingerprintFactory()
