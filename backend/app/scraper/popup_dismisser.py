"""
PriceHound Gen 6 — Popup Dismisser & Human Interaction Engine.
Dismisses intrusive DOM overlays (Cookie consent, newsletter modals, geo-location prompts, age gates)
and executes humanized micro-scrolling to trigger lazy-loaded product content.
"""

import asyncio
import logging
import random
from typing import Optional, List

logger = logging.getLogger("pricehound.popup_dismisser")

# Common cookie banner and modal dismiss selectors
COMMON_DISMISS_SELECTORS = [
    # Cookie consent
    "#onetrust-accept-btn-handler",
    ".onetrust-close-btn-handler",
    "#accept-all-cookies",
    "#accept-cookie",
    "button[data-testid='accept-cookie-button']",
    ".cookie-banner__accept",
    ".cookie-consent-accept",
    ".js-cookie-accept",
    "button:has-text('Accept All')",
    "button:has-text('Accept Cookies')",
    "button:has-text('I Accept')",
    "button:has-text('Agree')",

    # Newsletter / Email signup modals
    ".klaviyo-close-form",
    "[aria-label='Close dialog']",
    "[aria-label='Close modal']",
    "[aria-label='Close']",
    ".modal-close",
    ".close-modal",
    "button[data-testid='close-button']",
    "button[data-testid='modal-close']",
    ".ui-dialog-titlebar-close",
    ".popup-close",
    ".newsletter-popup-close",

    # Location / Country selectors
    "#country-select-confirm",
    ".close-country-prompt",
    "button:has-text('Stay on')",
    "button:has-text('Continue to')",

    # Age Gate
    "button:has-text('I am 21 or older')",
    "button:has-text('I am 18 or older')",
    ".age-gate-yes"
]


class PopupDismisser:
    """
    Automated dismissal of overlays and interaction triggers in Playwright & Camoufox.
    """

    @staticmethod
    async def dismiss_all_overlays(page) -> int:
        """
        Attempts to click through common cookie banners and subscription modals.
        Returns the count of dismissed overlays.
        """
        dismissed = 0
        for sel in COMMON_DISMISS_SELECTORS:
            try:
                # Check with short timeout so it doesn't slow down clean pages
                el = await page.wait_for_selector(sel, timeout=350, state="visible")
                if el:
                    await el.click(timeout=500)
                    dismissed += 1
                    logger.debug(f"[PopupDismisser] Successfully dismissed overlay via selector: {sel}")
                    await asyncio.sleep(0.15)
            except Exception:
                continue
        return dismissed

    @staticmethod
    async def humanized_scroll(page, max_scrolls: int = 3):
        """
        Simulates natural human micro-scrolling to trigger lazy loading of prices, images, and reviews.
        """
        try:
            viewport_height = await page.evaluate("window.innerHeight")
            total_height = await page.evaluate("document.body.scrollHeight")

            # Scroll down in randomized chunks
            scroll_count = min(max_scrolls, max(1, int(total_height / (viewport_height * 1.5))))
            for i in range(scroll_count):
                scroll_delta = random.randint(300, 700)
                await page.evaluate(f"window.scrollBy({{top: {scroll_delta}, behavior: 'smooth'}});")
                await asyncio.sleep(random.uniform(0.15, 0.35))

            # Quick scroll back up to hero buy-box
            await page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'});")
            await asyncio.sleep(0.2)
        except Exception as e:
            logger.debug(f"[PopupDismisser] Scroll simulation note: {e}")
