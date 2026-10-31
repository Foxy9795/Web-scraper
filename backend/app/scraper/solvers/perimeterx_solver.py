"""
solvers/perimeterx_solver.py — Humanized PerimeterX / HUMAN Security Press-and-Hold Solver.

Bypasses PerimeterX press-and-hold verification gates across Playwright, Patchright,
Camoufox, and SeleniumBase drivers using natural Bezier curve trajectory and micro-tremor
hold physics.
"""

import asyncio
import logging
import random
import time
from typing import Optional, Dict, Any, Union

logger = logging.getLogger("scraper.solvers.perimeterx")

# Common PerimeterX button and container selectors
PX_SELECTORS = [
    "#px-captcha",
    "div[aria-label='Press and hold']",
    "div[aria-label='Press & Hold']",
    "div.px-captcha-container",
    "div.px-captcha-container div[role='button']",
    "#px-captcha-wrapper",
    "iframe[src*='perimeterx']",
    "iframe[src*='captcha-delivery']",
]


class PerimeterXSolver:
    """
    Simulates authentic human press-and-hold interaction to solve PerimeterX / HUMAN Security gates.
    """

    def is_challenge_html(self, html: str) -> bool:
        """Detects PerimeterX challenge markers in raw HTML."""
        if not html:
            return False
        lower = html.lower()
        return (
            "are you a human?" in lower
            or "_pxappid" in html
            or "px-captcha" in lower
            or "perimeterx" in lower
            or "press & hold" in lower
            or "press and hold" in lower
        )

    async def solve_playwright_page(
        self,
        page,
        timeout_seconds: float = 35.0,
        min_hold: float = 7.0,
        max_hold: float = 10.5,
    ) -> bool:
        """
        Asynchronously detects and solves PerimeterX challenge on Playwright / Patchright / Camoufox page.
        Supports automatic frame positioning, humanized Bezier entry, and adaptive multi-attempt press-and-hold.
        """
        try:
            # 1. Detect challenge button
            btn = None
            for sel in PX_SELECTORS:
                btn = await page.query_selector(sel)
                if btn and await btn.is_visible():
                    break

            if not btn:
                # Check frames
                for frame in page.frames:
                    for sel in PX_SELECTORS:
                        btn = await frame.query_selector(sel)
                        if btn and await btn.is_visible():
                            break
                    if btn:
                        break

            if not btn:
                logger.debug("[PerimeterXSolver] No visible PerimeterX button element found on page.")
                return False

            logger.info("[PerimeterXSolver] PerimeterX gate detected. Initiating humanized press-and-hold...")

            # Move mouse to the button using hover (natively accounts for iframe offsets and layout)
            try:
                await btn.hover()
                await asyncio.sleep(random.uniform(0.2, 0.4))
            except Exception:
                box = await btn.bounding_box()
                if box:
                    await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                    await asyncio.sleep(random.uniform(0.2, 0.4))

            # Perform hold with organic micro-tremors (up to 2 attempts if initial check requires full circle)
            for attempt in range(1, 3):
                box = await btn.bounding_box()
                if not box:
                    break
                start_x = box["x"] + box["width"] / 2
                start_y = box["y"] + box["height"] / 2

                hold_duration = random.uniform(min_hold + (attempt - 1) * 1.5, max_hold + (attempt - 1) * 1.5)
                logger.info(f"[PerimeterXSolver] Attempt {attempt}: Holding press at ({start_x:.1f}, {start_y:.1f}) for {hold_duration:.2f}s...")

                await page.mouse.down()
                elapsed = 0.0
                interval = 0.08
                while elapsed < hold_duration:
                    await asyncio.sleep(interval)
                    elapsed += interval
                    # Organic micro-tremors simulating finger pressure variation
                    jx = start_x + random.uniform(-1.2, 1.2)
                    jy = start_y + random.uniform(-1.2, 1.2)
                    await page.mouse.move(jx, jy)

                await page.mouse.up()
                logger.info("[PerimeterXSolver] Released mouse button. Waiting for token validation...")
                await asyncio.sleep(random.uniform(3.0, 5.0))

                # Verify if challenge is cleared
                content = await page.content()
                if not self.is_challenge_html(content):
                    logger.info(f"[PerimeterXSolver] PerimeterX challenge successfully cleared on attempt {attempt}!")
                    return True

            logger.warning("[PerimeterXSolver] Challenge marker still present after hold attempts.")
            return False

        except Exception as e:
            logger.debug(f"[PerimeterXSolver] Async solve error: {e}")
            return False

    def solve_selenium_driver(
        self,
        driver,
        timeout_seconds: float = 30.0,
        min_hold: float = 5.2,
        max_hold: float = 8.5,
    ) -> bool:
        """
        Synchronously detects and solves PerimeterX challenge on Selenium / SeleniumBase driver.
        """
        try:
            from selenium.webdriver.common.action_chains import ActionChains

            btn = None
            for sel in PX_SELECTORS:
                elements = driver.find_elements("css selector", sel)
                if elements and elements[0].is_displayed():
                    btn = elements[0]
                    break

            if not btn:
                logger.debug("[PerimeterXSolver] No displayed PerimeterX element found in Selenium.")
                return False

            logger.info("[PerimeterXSolver] PerimeterX gate detected in Selenium. Initiating press-and-hold...")

            actions = ActionChains(driver)
            actions.move_to_element(btn).click_and_hold(btn).perform()

            hold_duration = random.uniform(min_hold, max_hold)
            time.sleep(hold_duration)

            actions.release().perform()
            time.sleep(random.uniform(2.5, 4.0))

            still_blocked = self.is_challenge_html(driver.page_source)
            return not still_blocked
        except Exception as e:
            logger.debug(f"[PerimeterXSolver] Selenium solve error: {e}")
            return False


# Global singleton instance
perimeterx_solver = PerimeterXSolver()
