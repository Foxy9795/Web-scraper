"""
ad_blocker.py — High-Performance Network Resource & Tracker Filter.
Inspired by puppeteer-extra-plugin-adblocker and cliqz-oss/adblocker.

Blocks heavy advertising networks, tracking beacons, telemetry, and sponsored widgets
to accelerate browser scraping by 3x–5x, save bandwidth, and prevent sponsored ad price traps.
Whitelists essential anti-bot verification frames (Turnstile, Akamai, Kasada, PerimeterX).
"""

import re
import logging
from typing import Set

logger = logging.getLogger("pricehound.ad_blocker")

# Domain patterns to abort immediately at the network layer
BLOCKED_DOMAINS_REGEX = re.compile(
    r"(?:"
    r"google-analytics\.com|"
    r"googletagmanager\.com|"
    r"googlesyndication\.com|"
    r"doubleclick\.net|"
    r"googleadservices\.com|"
    r"criteo\.(?:com|net)|"
    r"outbrain\.com|"
    r"taboola\.com|"
    r"adroll\.com|"
    r"rubiconproject\.com|"
    r"pubmatic\.com|"
    r"openx\.net|"
    r"casalemedia\.com|"
    r"advertising\.com|"
    r"adnxs\.com|"
    r"connect\.facebook\.net|"
    r"bat\.bing\.com|"
    r"clarity\.ms|"
    r"hotjar\.com|"
    r"fullstory\.com|"
    r"heapanalytics\.com|"
    r"segment\.(?:io|com)|"
    r"branch\.io|"
    r"appsflyer\.com|"
    r"optimizely\.com|"
    r"quantummetric\.com|"
    r"mouseflow\.com|"
    r"scorecardresearch\.com|"
    r"quantserve\.com|"
    r"rlcdn\.com|"
    r"advertising\.amazon\.com"
    r")",
    re.IGNORECASE
)

# Essential security and verification domains that must NEVER be blocked
WHITELISTED_SECURITY_REGEX = re.compile(
    r"(?:"
    r"challenges\.cloudflare\.com|"
    r"turnstile|"
    r"_bm/_data|"
    r"akamai|"
    r"kpsdk|"
    r"perimeterx|"
    r"hcaptcha\.com|"
    r"recaptcha|"
    r"captcha-delivery\.com"
    r")",
    re.IGNORECASE
)

# Resource types to safely block on product pages to maximize scraping speed
BLOCKED_RESOURCE_TYPES = {"image", "media", "font"} if False else set()  # Retain images if parser extracts src


class ScraperAdBlocker:
    """
    Manages Playwright and Camoufox route filtering to eliminate ad traps and latency.
    """

    @staticmethod
    def should_block_url(url: str) -> bool:
        """
        Determines whether a network request should be aborted.
        """
        if not url:
            return False
            
        # 1. Never block anti-bot security endpoints
        if WHITELISTED_SECURITY_REGEX.search(url):
            return False

        # 2. Block known ad and tracking networks
        if BLOCKED_DOMAINS_REGEX.search(url):
            return True

        return False

    async def attach_to_playwright_page(self, page):
        """
        Attaches route interception to a Playwright page.
        """
        async def route_handler(route):
            url = route.request.url
            if self.should_block_url(url):
                try:
                    await route.abort()
                    return
                except Exception:
                    logger.debug("ad_blocker.route_handler: ignored error", exc_info=True)
            try:
                await route.continue_()
            except Exception:
                logger.debug("ad_blocker.route_handler: ignored error", exc_info=True)

        try:
            await page.route("**/*", route_handler)
        except Exception as e:
            logger.debug(f"Failed to attach ad blocker route: {e}")


ad_blocker = ScraperAdBlocker()
