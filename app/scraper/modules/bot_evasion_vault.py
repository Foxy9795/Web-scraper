"""
bot_evasion_vault.py — Advanced Browser Client Hints, Fingerprint Morphing & WAF Evasion.

Provides:
  1. Full Modern Chrome 124–128 Client Hints (Architecture, Platform Version, Bitness).
  2. Realistic Gaussian Human Dwell Timing Jitter.
  3. WAF & Challenge Classifier (Cloudflare Turnstile, Datadome, Kasada, Akamai, PerimeterX).
  4. Sticky Domain Proxy & Session Preservation.
"""

import asyncio
import logging
import random
import re
from typing import Dict, Optional, Tuple

from app.scraper.browser_identity import CHROME_MAJOR, CHROME_WIN_UA
logger = logging.getLogger("pricehound.bot_evasion")


CHROME_VERSIONS = [
    {"version": str(CHROME_MAJOR), "full": f"{CHROME_MAJOR}.0.6613.120", "ua": CHROME_WIN_UA},
    {"version": str(CHROME_MAJOR - 2), "full": f"{CHROME_MAJOR - 2}.0.6478.127", "ua": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{CHROME_MAJOR - 2}.0.6478.127 Safari/537.36"},
    {"version": str(CHROME_MAJOR - 4), "full": f"{CHROME_MAJOR - 4}.0.6367.208", "ua": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{CHROME_MAJOR - 4}.0.6367.208 Safari/537.36"},
]


class BotEvasionVault:
    """
    Supplies hyper-authentic browser fingerprints to prevent detection by Tier-1 enterprise anti-bot defenses.
    """

    @classmethod
    def get_client_hints_headers(cls, target_url: str, os_type: str = "windows") -> Dict[str, str]:
        """
        Builds a full HTTP/2 compliant Client Hints header payload.
        """
        browser = random.choice(CHROME_VERSIONS)
        v = browser["version"]

        headers = {
            "User-Agent": browser["ua"],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Sec-Ch-Ua": f'"Chromium";v="{v}", "Not=A?Brand";v="24", "Google Chrome";v="{v}"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": f'"{ "Windows" if os_type == "windows" else "macOS" }"',
            "Sec-Ch-Ua-Platform-Version": '"15.0.0"' if os_type == "windows" else '"14.5.0"',
            "Sec-Ch-Ua-Arch": '"x86"',
            "Sec-Ch-Ua-Bitness": '"64"',
            "Sec-Ch-Ua-Full-Version-List": f'"Chromium";v="{browser["full"]}", "Not=A?Brand";v="24.0.0.0", "Google Chrome";v="{browser["full"]}"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }
        return headers

    @classmethod
    async def human_dwell_jitter(cls, min_seconds: float = 0.2, max_seconds: float = 0.8) -> None:
        """
        Simulates natural human micro-delays using Gaussian random distribution.
        """
        mean = (min_seconds + max_seconds) / 2.0
        sigma = (max_seconds - min_seconds) / 4.0
        dwell = max(min_seconds, min(random.gauss(mean, sigma), max_seconds))
        await asyncio.sleep(dwell)

    @classmethod
    def classify_anti_bot_challenge(cls, status_code: int, headers: Dict[str, str], body_text: str) -> Optional[Tuple[str, str]]:
        """
        Identifies the exact vendor of an anti-bot challenge:
        Returns: (VendorName, Severity) e.g. ("CLOUDFLARE_TURNSTILE", "HARD_BLOCK")
        """
        h_lower = {k.lower(): v.lower() for k, v in headers.items()}
        body_lower = (body_text or "")[:4000].lower()

        # Cloudflare
        if "cf-mitigated" in h_lower or "cf-ray" in h_lower:
            if "just a moment..." in body_lower or "challenge-platform" in body_lower or status_code in (403, 503):
                return ("CLOUDFLARE_TURNSTILE", "HARD_BLOCK")

        # Datadome
        if "x-datadome" in h_lower or "datadome" in body_lower or "datadome.js" in body_lower:
            return ("DATADOME", "HARD_BLOCK")

        # Akamai Bot Manager
        if "akamai" in h_lower.get("server", "") or "akamai-grn" in h_lower or "_abck" in body_lower:
            if status_code in (403, 418) or "access denied" in body_lower:
                return ("AKAMAI_BOT_MANAGER", "HARD_BLOCK")

        # PerimeterX (HUMAN Security)
        if "_pxhd" in body_lower or "perimeterx" in body_lower or "px-captcha" in body_lower:
            return ("PERIMETERX", "HARD_BLOCK")

        # Kasada
        if "149e9513-01fa-4fb0-a84e-568686141418" in body_lower or "/ips.js" in body_lower or "kpsdk" in body_lower:
            return ("KASADA", "HARD_BLOCK")

        # Amazon Robot Check
        if "amazon.com" in h_lower.get("server", "") or "robot check" in body_lower or "validatecaptcha" in body_lower:
            return ("AMAZON_CAPTCHA", "CHALLENGE")

        return None
