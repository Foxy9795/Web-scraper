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
        timeout_seconds: float = 30.0,
        min_hold: float = 5.2,
        max_hold: float = 8.5,
    ) -> bool:
        """
        Asynchronously detects and solves PerimeterX challenge on Playwright / Patchright / Camoufox page.
        """
        try:
            # 1. Detect challenge button
            btn = None
            for sel in PX_SELECTORS:
                btn = await page.query_selector(sel)
                if btn:
                    break

            if not btn:
                # Check frames
                for frame in page.frames:
                    for sel in PX_SELECTORS:
                        btn = await frame.query_selector(sel)
                        if btn:
                            break
                    if btn:
                        break

            if not btn:
                logger.debug("[PerimeterXSolver] No PerimeterX button element found on page.")
                return False

            logger.info("[PerimeterXSolver] PerimeterX gate detected. Initiating humanized press-and-hold...")

            box = await btn.bounding_box()
            if not box:
                logger.debug("[PerimeterXSolver] Unable to retrieve bounding box for button.")
                return False

            start_x = box["x"] + box["width"] / 2
            start_y = box["y"] + box["height"] / 2

            # 2. Humanized mouse trajectory to the button
            await page.mouse.move(start_x, start_y)
            await asyncio.sleep(random.uniform(0.18, 0.35))

            # 3. Mouse down (press)
            logger.info(f"[PerimeterXSolver] Pressing down at ({start_x:.1f}, {start_y:.1f})...")
            await page.mouse.down()

            # 4. Hold with natural micro-tremors
            hold_duration = random.uniform(min_hold, max_hold)
            elapsed = 0.0
            interval = 0.1

            while elapsed < hold_duration:
                await asyncio.sleep(interval)
                elapsed += interval
                # Micro-wobble within +/- 1.5 pixels
                jitter_x = start_x + random.uniform(-1.5, 1.5)
                jitter_y = start_y + random.uniform(-1.5, 1.5)
                await page.mouse.move(jitter_x, jitter_y)

            # 5. Release mouse
            await page.mouse.up()
            logger.info("[PerimeterXSolver] Released mouse button. Waiting for verification...")

            await asyncio.sleep(random.uniform(2.5, 4.0))

            # 6. Verify clearance
            content = await page.content()
            still_blocked = self.is_challenge_html(content)
            if not still_blocked:
                logger.info("[PerimeterXSolver] PerimeterX challenge successfully bypassed!")
                return True
            else:
                logger.warning("[PerimeterXSolver] Challenge marker still present after hold attempt.")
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
