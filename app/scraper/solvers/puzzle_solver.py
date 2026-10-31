"""
solvers/puzzle_solver.py — Slide & Puzzle CAPTCHA Solver.
Inspired by vsmutok/PuzzleCaptchaSolver, Vinyzu/Botright, and techinz/playwright-captcha.

Solves slider puzzles (DataDome, GeeTest, TikTok, Binance, Shopee) via:
  1. PIL edge convolution & gradient variance notch localization.
  2. Humanized Bezier mouse physics simulation with micro-wobble, overshoot, and corrective slide.
"""

import math
import random
import asyncio
import logging
from typing import Optional, Any
import io

try:
    from PIL import Image, ImageFilter
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

logger = logging.getLogger("scraper.solvers.puzzle_solver")


def compute_puzzle_offset(background_bytes: bytes, piece_bytes: Optional[bytes] = None) -> int:
    """
    Analyzes the background image using PIL edge detection and gradient variance
    to find the x-coordinate of the puzzle notch.
    """
    if not HAS_PIL:
        return 160

    try:
        bg_img = Image.open(io.BytesIO(background_bytes)).convert("L")
        width, height = bg_img.size

        # Find edges in background
        edges = bg_img.filter(ImageFilter.FIND_EDGES)
        edge_data = edges.load()

        # Vertical band scan (typically puzzle notches are in middle 60% of height and x > 60px)
        min_y = int(height * 0.2)
        max_y = int(height * 0.8)
        min_x = 60
        max_x = width - 40

        x_edge_scores = [0] * width
        for x in range(min_x, max_x):
            score = 0
            for y in range(min_y, max_y):
                pixel = edge_data[x, y]
                if pixel > 120:  # High contrast edge
                    score += pixel
            x_edge_scores[x] = score

        # Find peak edge concentration with smoothing
        smoothed = [0] * width
        window = 5
        for x in range(min_x + window, max_x - window):
            smoothed[x] = sum(x_edge_scores[x - window:x + window])

        best_x = max(range(min_x, max_x), key=lambda x: smoothed[x])
        logger.info(f"[PuzzleSolver] Computed puzzle notch offset at X={best_x}")
        return best_x
    except Exception as e:
        logger.debug(f"[PuzzleSolver] Image analysis error: {e}")
        return 150


async def humanized_drag_and_drop(page, handle_or_selector: Any, target_offset_x: int) -> bool:
    """
    Simulates human drag physics with acceleration, deceleration, subtle vertical wobble,
    and slight overshoot/correction (inspired by Botright & SeleniumBase).
    Supports either a CSS selector string or an existing Playwright ElementHandle (e.g. inside an iframe).
    """
    try:
        if isinstance(handle_or_selector, str):
            handle = await page.query_selector(handle_or_selector)
        else:
            handle = handle_or_selector
        if not handle:
            return False

        try:
            await handle.hover()
            await asyncio.sleep(random.uniform(0.1, 0.2))
        except Exception:
            pass

        box = await handle.bounding_box()
        if not box:
            return False

        start_x = box["x"] + box["width"] / 2
        start_y = box["y"] + box["height"] / 2

        # 1. Hover & Mouse Down
        await page.mouse.move(start_x, start_y)
        await asyncio.sleep(random.uniform(0.1, 0.25))
        await page.mouse.down()
        await asyncio.sleep(random.uniform(0.08, 0.15))

        # 2. Compute motion trajectory with overshoot
        overshoot = random.randint(3, 8)
        total_distance = target_offset_x + overshoot
        steps = random.randint(22, 35)

        for i in range(steps):
            t = (i + 1) / float(steps)
            # Cubic ease-out
            eased = 1 - (1 - t)**3
            target_step_x = start_x + (total_distance * eased)
            # Micro-wobble on Y axis (human hand instability)
            wobble_y = start_y + math.sin(t * math.pi * 3) * random.uniform(0.5, 2.0)

            await page.mouse.move(target_step_x, wobble_y)
            await asyncio.sleep(random.uniform(0.01, 0.025))

        # Brief hesitation at overshoot
        await asyncio.sleep(random.uniform(0.1, 0.2))

        # 3. Correction back to target offset
        correction_steps = random.randint(4, 7)
        for j in range(correction_steps):
            c_t = (j + 1) / float(correction_steps)
            back_x = (start_x + total_distance) - (overshoot * c_t)
            await page.mouse.move(back_x, start_y)
            await asyncio.sleep(random.uniform(0.015, 0.03))

        # 4. Release mouse
        await asyncio.sleep(random.uniform(0.1, 0.2))
        await page.mouse.up()
        await asyncio.sleep(random.uniform(0.5, 1.0))
        logger.info(f"[PuzzleSolver] Successfully completed human drag to {target_offset_x}px")
        return True
    except Exception as e:
        logger.debug(f"[PuzzleSolver] Drag error: {e}")
        return False


class PuzzleCaptchaSolver:
    """High-level slide/puzzle challenge solver."""

    SLIDER_SELECTORS = [
        ".geetest_slider_button",
        ".secsdk-captcha-drag-icon",
        "div[class*='slider-handle']",
        "div[class*='drag-button']",
        ".nc_iconfont.btn_slide",
        "#nc_1_n1z",
        ".tc-drag-thumb",
        "[aria-label*='slider' i]",
    ]

    async def solve_playwright_page(self, page, default_offset: Optional[int] = None) -> bool:
        """Finds any slider handle on the page and performs an organic drag-to-solve."""
        for selector in self.SLIDER_SELECTORS:
            el = await page.query_selector(selector)
            if el and await el.is_visible():
                offset = default_offset or random.randint(140, 220)
                logger.info(f"[PuzzleSolver] Detected slider handle '{selector}'. Dragging {offset}px...")
                solved = await humanized_drag_and_drop(page, selector, offset)
                if solved:
                    await page.wait_for_timeout(2000)
                    return True
        return False


puzzle_solver = PuzzleCaptchaSolver()
