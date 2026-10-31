"""
solvers/universal_interactive_solver.py — 100% Local / Free Universal Interactive Verification Solver.
Zero external APIs. Detects, hovers, and interacts with human verification checkboxes,
1-click interstitials, and challenge barriers across ANY website.

Handles:
  1. Google reCAPTCHA v2 Checkbox ("I'm not a robot")
  2. Cloudflare Turnstile & 5s IUAM Checkbox
  3. hCaptcha Verification Checkbox
  4. Amazon 1-Click Verification Interstitial ("Continue shopping")
  5. Universal Arbitrary Site Verification Containers ([role='checkbox'], [aria-label*='robot'], etc.)
"""

import math
import time
import random
import asyncio
import logging
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass

logger = logging.getLogger("scraper.solvers.interactive")


@dataclass
class InteractiveSolveResult:
    success: bool
    method: str
    target_selector: Optional[str] = None
    duration_seconds: float = 0.0
    error: Optional[str] = None


class UniversalInteractiveSolver:
    """
    Universal, zero-API interactive challenge solver for active Playwright pages.
    """

    # Universal selectors for verification checkboxes across any website
    CHECKBOX_SELECTORS = [
        # reCAPTCHA
        ".recaptcha-checkbox",
        "#recaptcha-anchor",
        "[role='checkbox']",
        
        # Cloudflare Turnstile
        "input[type='checkbox']",
        ".cf-turnstile",
        ".ctp-checkbox-label",
        "#challenge-stage",
        "div[id*='success']",
        ".mark",
        
        # Amazon 1-click
        "button:has-text('Continue shopping')",
        "form[action*='validateCaptcha'] button[type='submit']",
        
        # Generic / Custom interactive verification widgets
        "[aria-label*='robot' i]",
        "[aria-label*='human' i]",
        "[aria-label*='verify' i]",
        "div[class*='captcha-box-checkbox']",
        "div[class*='check-box']",
        "div[class*='checkbox-input']",
        "button:has-text('Verify')",
        "button:has-text('Verify you are human')",
        "a[href*='myracloud']",
        "a[href*='captcha']",
        "a:has-text('hier')",
        "a:has-text('click here')",
        "button:has-text('Continue')",
        "button:has-text('Proceed')",
        "button:has-text('I am not a robot')",
        "input[value*='Verify']",
    ]

    @staticmethod
    def generate_human_mouse_path(
        start_x: float,
        start_y: float,
        target_x: float,
        target_y: float,
        steps: Optional[int] = None
    ) -> List[Tuple[float, float, float]]:
        """
        Generates humanized cubic Bezier cursor trajectory with natural hand tremble and velocity curves.
        """
        n_steps = steps or random.randint(18, 30)
        trajectory: List[Tuple[float, float, float]] = []

        # Random control points for cubic Bezier curve
        ctrl1_x = start_x + (target_x - start_x) * random.uniform(0.1, 0.4) + random.uniform(-25, 25)
        ctrl1_y = start_y + (target_y - start_y) * random.uniform(0.1, 0.4) + random.uniform(-25, 25)
        ctrl2_x = start_x + (target_x - start_x) * random.uniform(0.6, 0.9) + random.uniform(-15, 15)
        ctrl2_y = start_y + (target_y - start_y) * random.uniform(0.6, 0.9) + random.uniform(-15, 15)

        for i in range(n_steps):
            t = (i + 1) / float(n_steps)
            # Cubic Bezier formula: B(t) = (1-t)^3*P0 + 3(1-t)^2*t*P1 + 3(1-t)*t^2*P2 + t^3*P3
            x = (math.pow(1 - t, 3) * start_x +
                 3 * math.pow(1 - t, 2) * t * ctrl1_x +
                 3 * (1 - t) * math.pow(t, 2) * ctrl2_x +
                 math.pow(t, 3) * target_x)
            y = (math.pow(1 - t, 3) * start_y +
                 3 * math.pow(1 - t, 2) * t * ctrl1_y +
                 3 * (1 - t) * math.pow(t, 2) * ctrl2_y +
                 math.pow(t, 3) * target_y)

            # Physiological micro-tremor
            tremor_y = y + math.sin(t * math.pi * 4) * random.uniform(0.3, 1.2)
            delay = random.uniform(0.008, 0.022)
            trajectory.append((x, tremor_y, delay))

        return trajectory

    async def human_click_element(self, page, element) -> bool:
        """
        Executes humanized cursor movement, pause, down/up click, and release on an element.
        """
        try:
            box = await element.bounding_box()
            if not box:
                await element.click()
                return True

            # Target randomized point inside element bounds
            target_x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
            target_y = box["y"] + box["height"] * random.uniform(0.3, 0.7)

            # Starting cursor location
            start_x = target_x + random.uniform(-120, 120)
            start_y = target_y + random.uniform(-120, 120)

            path = self.generate_human_mouse_path(start_x, start_y, target_x, target_y)
            for x, y, delay in path:
                await page.mouse.move(x, y)
                await asyncio.sleep(delay)

            # Human reaction hesitation before click
            await asyncio.sleep(random.uniform(0.12, 0.28))
            await page.mouse.down()
            # Physical mouse click duration
            await asyncio.sleep(random.uniform(0.06, 0.14))
            await page.mouse.up()
            # Post-click hesitation
            await asyncio.sleep(random.uniform(0.15, 0.35))
            return True
        except Exception as e:
            logger.debug(f"[InteractiveSolver] human_click_element error: {e}")
            try:
                await element.click()
                return True
            except Exception:
                return False

    async def solve_interactive_challenge(
        self,
        page,
        timeout_seconds: float = 15.0
    ) -> InteractiveSolveResult:
        """
        Auto-detects and resolves interactive verification checkboxes on the page or inside frames.
        """
        t0 = time.time()
        logger.info(f"[InteractiveSolver] Scanning {page.url} for interactive verification elements...")

        # 1. Search in main page DOM
        for selector in self.CHECKBOX_SELECTORS:
            try:
                el = await page.query_selector(selector)
                if el and await el.is_visible():
                    logger.info(f"[InteractiveSolver] Found visible verification element: '{selector}'. Interacting...")
                    clicked = await self.human_click_element(page, el)
                    if clicked:
                        # Wait for verification state update
                        cleared = await self._wait_for_verification_success(page, timeout_seconds=8.0)
                        duration = round(time.time() - t0, 3)
                        if cleared:
                            logger.info(f"[InteractiveSolver] Successfully cleared verification via '{selector}' in {duration}s!")
                            return InteractiveSolveResult(
                                success=True,
                                method="humanized_organic_click",
                                target_selector=selector,
                                duration_seconds=duration
                            )
            except Exception:
                continue

        # 2. Search inside child frames (reCAPTCHA, Turnstile, hCaptcha iframes)
        for frame in page.frames:
            for selector in self.CHECKBOX_SELECTORS:
                try:
                    el = await frame.query_selector(selector)
                    if el and await el.is_visible():
                        logger.info(f"[InteractiveSolver] Found verification element in frame {frame.url[:40]}: '{selector}'")
                        clicked = await self.human_click_element(page, el)
                        if clicked:
                            cleared = await self._wait_for_verification_success(page, timeout_seconds=8.0)
                            duration = round(time.time() - t0, 3)
                            if cleared:
                                logger.info(f"[InteractiveSolver] Successfully cleared frame verification in {duration}s!")
                                return InteractiveSolveResult(
                                    success=True,
                                    method="frame_humanized_click",
                                    target_selector=f"frame:{selector}",
                                    duration_seconds=duration
                                )
                            break
                except Exception:
                    continue

        duration = round(time.time() - t0, 3)
        return InteractiveSolveResult(
            success=False,
            method="no_interactive_element_cleared",
            duration_seconds=duration,
            error="No interactive verification element successfully cleared"
        )

    async def _wait_for_verification_success(self, page, timeout_seconds: float = 8.0) -> bool:
        """
        Polls for verification indicators confirming that the barrier has cleared.
        """
        start = time.time()
        while time.time() - start < timeout_seconds:
            try:
                # 1. Check if challenge tokens appeared in inputs or textareas
                has_token = await page.evaluate("""() => {
                    const selectors = [
                        'textarea[name="g-recaptcha-response"]',
                        'textarea[name="h-captcha-response"]',
                        'input[name="cf-turnstile-response"]',
                        'input[name*="captcha-response"]',
                        'input[name*="turnstile-response"]'
                    ];
                    for (const s of selectors) {
                        const el = document.querySelector(s);
                        if (el && el.value && el.value.trim().length > 20) return true;
                    }
                    return false;
                }""")
                if has_token:
                    return True

                # 2. Check specific verification element states inside frames
                for frame in page.frames:
                    try:
                        checked_el = await frame.query_selector(
                            "#recaptcha-anchor[aria-checked='true'], "
                            ".recaptcha-checkbox[aria-checked='true'], "
                            ".recaptcha-checkbox-checked, "
                            "#checkbox[aria-checked='true'], "
                            ".ctp-checkbox-checked, "
                            ".cf-turnstile-checked"
                        )
                        if checked_el:
                            return True
                    except Exception:
                        pass

                # 3. Check if standalone challenge stage cleared (interstitial wall pages)
                is_challenge_wall = await page.evaluate("""() => {
                    return Boolean(
                        document.querySelector('#challenge-stage') ||
                        document.querySelector('#challenge-running') ||
                        document.querySelector('.cf-turnstile')
                    );
                }""")
                if not is_challenge_wall and not any('captcha' in f.url or 'turnstile' in f.url for f in page.frames):
                    return True

                await asyncio.sleep(0.5)
            except Exception:
                await asyncio.sleep(0.5)

        return False


universal_interactive_solver = UniversalInteractiveSolver()
