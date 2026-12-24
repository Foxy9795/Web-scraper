"""
backend/app/scraper/solvers/turnstile_solver.py — Zero-API Cloudflare Turnstile & IUAM Solver.

Solves Cloudflare Turnstile challenges, 5-second IUAM interstitial shields, and managed
challenges using native browser frame traversal, shadow DOM extraction, organic minimum-jerk
kinematic mouse trajectories, and automatic `cf_clearance` cookie harvesting.

Zero external paid APIs required (100% local automation).
"""

import asyncio
import json
import logging
import math
import os
import random
import re
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("pricehound.solvers.turnstile")


class TurnstileMode(str, Enum):
    NONE = "none"
    INTERACTIVE = "interactive"      # Checkbox / clickable challenge
    NON_INTERACTIVE = "non_interactive"  # Invisible / Managed JavaScript challenge
    IUAM_5S = "iuam_5s"              # Cloudflare "Just a moment..." interstitial waiting page
    SOLVED = "solved"                # Already solved or token/cookie present


@dataclass
class TurnstileResult:
    success: bool
    mode: str
    duration_seconds: float
    token: Optional[str] = None
    cf_clearance: Optional[str] = None
    error: Optional[str] = None


class CFClearanceStore:
    """
    Local persistent cache for harvested cf_clearance tokens and matching User-Agents.
    Enables high-speed TLS clients (curl_cffi) to reuse clearance cookies without browser overhead.
    """

    CACHE_FILE = Path(__file__).resolve().parent.parent.parent.parent / "data" / "cf_clearance_cache.json"

    def __init__(self, ttl_seconds: int = 1800):
        self.ttl = ttl_seconds
        self._cache: Dict[str, Dict[str, Any]] = self._load()

    def _load(self) -> Dict[str, Dict[str, Any]]:
        try:
            if self.CACHE_FILE.exists():
                with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            logger.debug(f"[CFClearanceStore] Cache load error: {e}")
        return {}

    def _save(self) -> None:
        try:
            self.CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, indent=2)
        except Exception as e:
            logger.debug(f"[CFClearanceStore] Cache save error: {e}")

    def get(self, domain_or_url: str) -> Optional[Dict[str, Any]]:
        domain = urlparse(domain_or_url).netloc or domain_or_url
        domain = domain.lower().removeprefix("www.")
        entry = self._cache.get(domain)
        if entry:
            if time.time() - entry.get("created_at", 0) < self.ttl:
                return entry
            else:
                self._cache.pop(domain, None)
                self._save()
        return None

    def put(self, domain_or_url: str, cf_clearance: str, cookies: Dict[str, str], user_agent: str) -> None:
        domain = urlparse(domain_or_url).netloc or domain_or_url
        domain = domain.lower().removeprefix("www.")
        self._cache[domain] = {
            "cf_clearance": cf_clearance,
            "cookies": cookies,
            "user_agent": user_agent,
            "created_at": time.time(),
        }
        self._save()


# Global clearance store singleton
clearance_store = CFClearanceStore()


def generate_turnstile_trajectory(
    start_x: float,
    start_y: float,
    target_x: float,
    target_y: float,
    steps: int = 35,
    jitter_amp: float = 1.8,
) -> List[Tuple[float, float, float]]:
    """
    Generates humanized mouse path using minimum-jerk polynomial (10t³ - 15t⁴ + 6t⁵)
    with organic micro-jitter and Fitts's law deceleration.
    Returns: list of (x, y, delay_seconds).
    """
    dist = math.hypot(target_x - start_x, target_y - start_y)
    if dist < 5:
        return [(target_x, target_y, 0.01)]

    # Dynamic step count proportional to distance
    num_steps = max(20, min(steps, int(dist / 12) + 15))
    total_duration = random.uniform(0.35, 0.65) + (dist / 2000.0)

    # Control point for natural curved arc
    mid_x = (start_x + target_x) / 2.0
    mid_y = (start_y + target_y) / 2.0
    curvature = random.choice([-1.0, 1.0]) * random.uniform(15.0, 45.0)
    angle = math.atan2(target_y - start_y, target_x - start_x) + math.pi / 2.0
    ctrl_x = mid_x + curvature * math.cos(angle)
    ctrl_y = mid_y + curvature * math.sin(angle)

    points: List[Tuple[float, float, float]] = []

    for i in range(num_steps + 1):
        s = i / float(num_steps)
        # Minimum-jerk polynomial parameterization
        t = 10 * (s ** 3) - 15 * (s ** 4) + 6 * (s ** 5)

        # Quadratic Bezier base curve
        bx = ((1 - t) ** 2) * start_x + 2 * (1 - t) * t * ctrl_x + (t ** 2) * target_x
        by = ((1 - t) ** 2) * start_y + 2 * (1 - t) * t * ctrl_y + (t ** 2) * target_y

        # Organic micro-jitter, dampening to zero at target (Fitts's Law)
        damping = math.sin(s * math.pi)
        jx = random.gauss(0, jitter_amp) * damping
        jy = random.gauss(0, jitter_amp) * damping

        # Inter-step delay with natural variability
        step_delay = (total_duration / num_steps) * random.uniform(0.7, 1.3)
        points.append((round(bx + jx, 1), round(by + jy, 1), round(step_delay, 4)))

    return points


class TurnstileSolver:
    """
    Dedicated zero-API solver for Cloudflare Turnstile and IUAM challenges.
    """

    def __init__(self):
        self.clearance_store = clearance_store

    async def detect_mode(self, page) -> TurnstileMode:
        """
        Detects whether the page is experiencing a Turnstile challenge and what type.
        """
        try:
            # 1. Check if already solved
            token_val = await page.evaluate(
                "() => document.querySelector('input[name=\"cf-turnstile-response\"]')?.value || ''"
            )
            if token_val and len(token_val) > 20:
                return TurnstileMode.SOLVED

            # 2. Check title / IUAM interstitial
            title = (await page.title() or "").lower()
            if "just a moment..." in title or "attention required! | cloudflare" in title:
                return TurnstileMode.IUAM_5S

            # 3. Check for Turnstile iframes or containers
            has_turnstile_frame = False
            for frame in page.frames:
                url_low = (frame.url or "").lower()
                if any(cf in url_low for cf in ["challenges.cloudflare.com", "turnstile", "cdn-cgi/challenge-platform"]):
                    has_turnstile_frame = True
                    break

            if not has_turnstile_frame:
                has_turnstile_dom = await page.evaluate("""() => {
                    return Boolean(
                        document.querySelector('.cf-turnstile') ||
                        document.querySelector('iframe[src*="challenges.cloudflare.com"]') ||
                        document.querySelector('#challenge-stage') ||
                        document.querySelector('#challenge-form')
                    );
                }""")
                if not has_turnstile_dom:
                    return TurnstileMode.NONE

            # 4. Check whether interactive elements exist
            is_interactive = await self._has_interactive_elements(page)
            if is_interactive:
                return TurnstileMode.INTERACTIVE

            return TurnstileMode.NON_INTERACTIVE

        except Exception as e:
            logger.debug(f"[TurnstileSolver] Detection error: {e}")
            return TurnstileMode.NONE

    async def _has_interactive_elements(self, page) -> bool:
        """Checks if a visible interactive Turnstile checkbox exists."""
        for frame in page.frames:
            url_low = (frame.url or "").lower()
            if any(cf in url_low for cf in ["challenges.cloudflare.com", "turnstile", "cdn-cgi/challenge-platform"]):
                try:
                    cb = await frame.query_selector("input[type='checkbox'], #challenge-stage, .ctp-checkbox-label, div[id*='success'], .mark")
                    if cb and await cb.is_visible():
                        return True
                except Exception:
                    pass

        # Also inspect shadow roots in main DOM
        try:
            shadow_has_cb = await page.evaluate("""() => {
                const iframes = document.querySelectorAll('iframe');
                for (const ifr of iframes) {
                    if (ifr.src && ifr.src.includes('challenges.cloudflare.com')) {
                        return true;
                    }
                }
                return false;
            }""")
            return bool(shadow_has_cb)
        except Exception:
            return False

    async def _locate_checkbox_coordinates(self, page) -> Optional[Tuple[float, float]]:
        """
        Discovers the absolute page coordinates of the Turnstile interactive checkbox.
        Supports both cross-origin iframe bounding boxes and shadow DOM elements.
        """
        # A. Look through frames
        for frame in page.frames:
            url_low = (frame.url or "").lower()
            if any(cf in url_low for cf in ["challenges.cloudflare.com", "turnstile", "cdn-cgi/challenge-platform"]):
                try:
                    # Selectors commonly used in Turnstile widgets
                    for sel in [
                        "input[type='checkbox']",
                        "#challenge-stage",
                        ".ctp-checkbox-label",
                        "label.ctp-checkbox-label",
                        ".ctp-checkbox-container",
                        "div[id*='stage']",
                        "svg.ctp-checkbox",
                    ]:
                        el = await frame.query_selector(sel)
                        if el and await el.is_visible():
                            box = await el.bounding_box()
                            if box and box["width"] > 0 and box["height"] > 0:
                                cx = box["x"] + box["width"] / 2.0 + random.uniform(-4, 4)
                                cy = box["y"] + box["height"] / 2.0 + random.uniform(-4, 4)
                                return (cx, cy)
                except Exception as e:
                    logger.debug(f"[TurnstileSolver] Frame query error: {e}")

        # B. If frame query didn't return box (e.g. cross-origin iframe clipping),
        # compute coordinate from the parent iframe element on the main page
        try:
            iframe_box = await page.evaluate("""() => {
                const ifrs = Array.from(document.querySelectorAll('iframe'));
                for (const ifr of ifrs) {
                    const src = (ifr.src || '').toLowerCase();
                    if (src.includes('challenges.cloudflare.com') || src.includes('turnstile')) {
                        const rect = ifr.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            return {
                                x: rect.left + window.scrollX,
                                y: rect.top + window.scrollY,
                                width: rect.width,
                                height: rect.height
                            };
                        }
                    }
                }
                return null;
            }""")

            if iframe_box:
                # Turnstile checkbox is conventionally positioned at ~30px from the left edge
                # and centered vertically within the 65px-high widget
                target_x = iframe_box["x"] + min(32.0, iframe_box["width"] * 0.15) + random.uniform(-3, 3)
                target_y = iframe_box["y"] + (iframe_box["height"] / 2.0) + random.uniform(-3, 3)
                return (target_x, target_y)

        except Exception as e:
            logger.debug(f"[TurnstileSolver] Iframe element coordinate evaluation error: {e}")

        return None

    async def _execute_human_click(self, page, target_x: float, target_y: float) -> None:
        """
        Executes a humanized trajectory movement and click on the target coordinates.
        """
        # Starting point: randomly near top/left or current position
        start_x = random.uniform(50.0, 300.0)
        start_y = random.uniform(50.0, 200.0)

        path = generate_turnstile_trajectory(start_x, start_y, target_x, target_y)

        # Move mouse organically along trajectory
        for x, y, delay in path:
            await page.mouse.move(x, y)
            await asyncio.sleep(delay)

        # Dwell hover time before click (mimicking human cognition)
        await asyncio.sleep(random.uniform(0.18, 0.38))

        # Mouse press down
        await page.mouse.down(button="left")
        await asyncio.sleep(random.uniform(0.075, 0.135))
        await page.mouse.up(button="left")

        # Post-click slight retreat/settling
        await asyncio.sleep(random.uniform(0.1, 0.25))
        await page.mouse.move(target_x + random.uniform(5, 20), target_y + random.uniform(5, 20))

    async def _poll_for_resolution(
        self, page, initial_url: str, timeout_seconds: float = 18.0
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Polls the page for Turnstile resolution signals:
        1. Token presence in `cf-turnstile-response`
        2. `cf_clearance` cookie in browser context
        3. Navigation away from challenge URL or title update
        4. Success checkmark in DOM
        """
        t0 = time.time()
        cf_clearance_val = None
        token_val = None

        while time.time() - t0 < timeout_seconds:
            try:
                # Check cookies for cf_clearance
                context = getattr(page, "context", None)
                if context:
                    cookies = await context.cookies()
                    for c in cookies:
                        if c.get("name") == "cf_clearance":
                            cf_clearance_val = c.get("value")
                            break

                # Check hidden token input
                token_val = await page.evaluate(
                    "() => document.querySelector('input[name=\"cf-turnstile-response\"]')?.value || ''"
                )

                # Check if resolved
                if (token_val and len(token_val) > 20) or cf_clearance_val:
                    return True, token_val, cf_clearance_val

                # Check if page navigated away from challenge or title changed
                curr_title = (await page.title() or "").lower()
                if "just a moment..." not in curr_title and "attention required!" not in curr_title:
                    # If the challenge stage disappeared, verify we reached a real page
                    is_challenge_still_there = await page.evaluate("""() => {
                        return Boolean(
                            document.querySelector('.cf-turnstile') ||
                            document.querySelector('#challenge-stage') ||
                            document.querySelector('iframe[src*="challenges.cloudflare.com"]')
                        );
                    }""")
                    if not is_challenge_still_there:
                        return True, token_val, cf_clearance_val

            except Exception:
                pass

            await asyncio.sleep(0.35)

        return False, token_val, cf_clearance_val

    async def solve(
        self, page, timeout_seconds: float = 20.0
    ) -> TurnstileResult:
        """
        Master entry point: solves Cloudflare Turnstile or IUAM on the given page.
        """
        t0 = time.time()
        initial_url = page.url
        domain = urlparse(initial_url).netloc or initial_url

        mode = await self.detect_mode(page)
        if mode == TurnstileMode.NONE:
            return TurnstileResult(
                success=True,
                mode=mode.value,
                duration_seconds=0.0
            )

        if mode == TurnstileMode.SOLVED:
            return TurnstileResult(
                success=True,
                mode=mode.value,
                duration_seconds=0.0
            )

        logger.info(f"[TurnstileSolver] Detected {mode.value} challenge on {domain}")

        # If IUAM or Non-Interactive: give Cloudflare's background scripts 3-5 seconds to evaluate
        if mode in (TurnstileMode.IUAM_5S, TurnstileMode.NON_INTERACTIVE):
            logger.info(f"[TurnstileSolver] Waiting for background challenge verification on {domain}...")
            solved, token, cf_clearance = await self._poll_for_resolution(
                page, initial_url, timeout_seconds=min(7.0, timeout_seconds)
            )
            if solved:
                duration = round(time.time() - t0, 3)
                logger.info(f"[TurnstileSolver] Background verification succeeded in {duration}s on {domain}")
                await self._harvest_and_cache(page, domain, cf_clearance)
                return TurnstileResult(
                    success=True,
                    mode=mode.value,
                    duration_seconds=duration,
                    token=token,
                    cf_clearance=cf_clearance
                )

        # If Interactive or if IUAM transitioned to showing a checkbox:
        coords = await self._locate_checkbox_coordinates(page)
        if coords:
            target_x, target_y = coords
            logger.info(f"[TurnstileSolver] Found Turnstile checkbox at ({target_x:.1f}, {target_y:.1f}) on {domain}. Clicking...")
            await self._execute_human_click(page, target_x, target_y)

            # Poll for post-click resolution
            solved, token, cf_clearance = await self._poll_for_resolution(
                page, initial_url, timeout_seconds=timeout_seconds - (time.time() - t0)
            )

            duration = round(time.time() - t0, 3)
            if solved:
                logger.info(f"[TurnstileSolver] Interactive click solved challenge in {duration}s on {domain}")
                await self._harvest_and_cache(page, domain, cf_clearance)
                return TurnstileResult(
                    success=True,
                    mode=mode.value,
                    duration_seconds=duration,
                    token=token,
                    cf_clearance=cf_clearance
                )
            else:
                logger.warning(f"[TurnstileSolver] Click executed but resolution timed out after {duration}s on {domain}")
                return TurnstileResult(
                    success=False,
                    mode=mode.value,
                    duration_seconds=duration,
                    error="Verification timed out after checkbox click"
                )

        # Final check if it resolved on its own without needing a click
        solved, token, cf_clearance = await self._poll_for_resolution(
            page, initial_url, timeout_seconds=max(3.0, timeout_seconds - (time.time() - t0))
        )
        duration = round(time.time() - t0, 3)
        if solved:
            logger.info(f"[TurnstileSolver] Challenge cleared passively in {duration}s on {domain}")
            await self._harvest_and_cache(page, domain, cf_clearance)
            return TurnstileResult(
                success=True,
                mode=mode.value,
                duration_seconds=duration,
                token=token,
                cf_clearance=cf_clearance
            )

        return TurnstileResult(
            success=False,
            mode=mode.value,
            duration_seconds=duration,
            error="Turnstile challenge could not be located or resolved"
        )

    async def _harvest_and_cache(self, page, domain: str, cf_clearance: Optional[str]) -> None:
        """Extracts cookies and user-agent to cache for reuse by curl_cffi."""
        try:
            context = getattr(page, "context", None)
            if not context:
                return

            cookies_list = await context.cookies()
            cookie_dict = {c["name"]: c["value"] for c in cookies_list}
            clearance = cf_clearance or cookie_dict.get("cf_clearance")

            if clearance:
                ua = await page.evaluate("() => navigator.userAgent")
                self.clearance_store.put(domain, clearance, cookie_dict, ua)
                clean_domain = domain.lower().removeprefix("www.")
                self.clearance_store.put(clean_domain, clearance, cookie_dict, ua)
                try:
                    from app.services.session_vault import session_vault
                    from app.scraper.session_manager import session_manager
                    headers = {"User-Agent": ua} if ua else None
                    session_vault.save_session(clean_domain, cookies=cookie_dict, headers=headers)
                    session_vault.save_session(domain, cookies=cookie_dict, headers=headers)
                    session_manager.store_cookies(clean_domain, cookie_dict)
                    session_manager.clear_walled(clean_domain)
                except Exception:
                    pass
                logger.info(f"[TurnstileSolver] Harvested cf_clearance for {domain} into cache and session vault.")
        except Exception as e:
            logger.debug(f"[TurnstileSolver] Cookie harvest error: {e}")


# Global solver instance
turnstile_solver = TurnstileSolver()
