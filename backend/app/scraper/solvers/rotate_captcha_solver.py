"""
solvers/rotate_captcha_solver.py — Computer Vision Rotate CAPTCHA Solver.

Inspired by ycq0125/rotate_captcha. Solves rotation-based orientation challenges
(GeeTest v4 Rotate, Baidu Rotate, TikTok Rotate, Arkose/FunCaptcha orientation).

Algorithms:
  1. Dual-layer Boundary Pixel Continuity: Compares edge pixel color differences
     between an inner circular target and outer fixed background across 360 degrees.
  2. Single Composite Ring Decomposition: Automatically masks inner circle and outer
     boundary ring, sweeping angles [0, 360) to find the minimum gradient delta.
  3. Humanized Drag / Slider Bridge: Converts predicted angle theta into slider pixels
     and drags with authentic Bezier curvature.
"""

import io
import math
import asyncio
import logging
import random
from typing import Optional, Tuple, Union
import numpy as np

try:
    import cv2
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False

from PIL import Image

logger = logging.getLogger("scraper.solvers.rotate")


class RotateCaptchaSolver:
    """
    Solves rotation CAPTCHAs via circular edge color difference minimization.
    """

    def __init__(self, angle_step: float = 1.0):
        self.angle_step = angle_step

    def find_rotation_angle(
        self,
        inner_image: Union[str, bytes, Image.Image, np.ndarray],
        outer_image: Union[str, bytes, Image.Image, np.ndarray],
        sample_radius: Optional[int] = None,
        step: Optional[float] = None,
    ) -> float:
        """
        Calculates the rotation angle (in degrees) of inner_image relative to outer_image
        that minimizes edge boundary color differences.
        """
        step = step or self.angle_step
        inner_np = self._to_cv2(inner_image)
        outer_np = self._to_cv2(outer_image)

        if inner_np is None or outer_np is None:
            logger.warning("[RotateSolver] Invalid input images")
            return 0.0

        h, w = inner_np.shape[:2]
        cx, cy = w // 2, h // 2
        r = sample_radius or int(min(cx, cy) * 0.95)

        # Generate sample points along a multi-radius boundary band for robust matching
        num_points = 360
        sample_angles = np.linspace(0, 2 * np.pi, num_points, endpoint=False)
        radii = [r + dr for dr in [-2, -1, 0, 1, 2] if 0 < r + dr < min(cx, cy)]
        all_pts_x = []
        all_pts_y = []
        for rad in radii:
            px = np.clip((cx + rad * np.cos(sample_angles)).astype(int), 0, w - 1)
            py = np.clip((cy + rad * np.sin(sample_angles)).astype(int), 0, h - 1)
            all_pts_x.append(px)
            all_pts_y.append(py)

        pts_x = np.concatenate(all_pts_x)
        pts_y = np.concatenate(all_pts_y)

        outer_samples = outer_np[pts_y, pts_x].astype(np.float32)

        best_angle = 0.0
        min_diff = float("inf")

        # Evaluate candidate angles from 0 to 360 degrees
        test_angles = np.arange(0, 360, step)
        for theta in test_angles:
            # Rotate inner image around center
            mat = cv2.getRotationMatrix2D((cx, cy), theta, 1.0)
            rotated_inner = cv2.warpAffine(
                inner_np,
                mat,
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT,
            )

            inner_samples = rotated_inner[pts_y, pts_x].astype(np.float32)
            # Sum of squared color differences across edge pixels
            diff = np.sum((inner_samples - outer_samples) ** 2)

            if diff < min_diff:
                min_diff = diff
                best_angle = float(theta)

        logger.info(f"[RotateSolver] Optimal alignment angle: {best_angle:.1f}° (min_diff={min_diff:.1f})")
        return best_angle

    def find_rotation_angle_composite(
        self,
        composite_image: Union[str, bytes, Image.Image, np.ndarray],
        inner_radius_ratio: float = 0.60,
        step: Optional[float] = None,
    ) -> float:
        """
        Decomposes a single composite rotate CAPTCHA into inner disk and outer ring,
        and computes the alignment angle.
        """
        comp_np = self._to_cv2(composite_image)
        if comp_np is None:
            return 0.0

        h, w = comp_np.shape[:2]
        cx, cy = w // 2, h // 2
        inner_r = int(min(cx, cy) * inner_radius_ratio)

        # Create mask for inner circle
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.circle(mask, (cx, cy), inner_r, 255, -1)

        inner_part = cv2.bitwise_and(comp_np, comp_np, mask=mask)
        outer_part = cv2.bitwise_and(comp_np, comp_np, mask=cv2.bitwise_not(mask))

        return self.find_rotation_angle(inner_part, outer_part, sample_radius=inner_r, step=step)

    async def solve_playwright_rotate_captcha(
        self,
        page,
        slider_selector: str = ".geetest_slider_button, div[class*='slider-handle'], .rotate-slider",
        inner_selector: str = "img[class*='inner'], .geetest_slice_bg, img.round-inner",
        outer_selector: str = "img[class*='outer'], .geetest_bg, img.round-outer",
        slider_track_width: float = 260.0,
    ) -> bool:
        """
        End-to-end solver for interactive Playwright/Patchright rotate CAPTCHAs.
        """
        try:
            inner_el = await page.query_selector(inner_selector)
            outer_el = await page.query_selector(outer_selector)
            slider_el = await page.query_selector(slider_selector)

            if not slider_el:
                logger.debug("[RotateSolver] Slider button not found")
                return False

            if inner_el and outer_el:
                inner_bytes = await inner_el.screenshot()
                outer_bytes = await outer_el.screenshot()
                angle = self.find_rotation_angle(inner_bytes, outer_bytes)
            elif inner_el:
                comp_bytes = await inner_el.screenshot()
                angle = self.find_rotation_angle_composite(comp_bytes)
            else:
                logger.debug("[RotateSolver] Could not capture rotate challenge images")
                return False

            # Convert 0-360 angle to slider drag distance
            # Most rotate sliders map 0° -> 0px and 360° -> track_width px
            drag_x = (angle / 360.0) * slider_track_width
            logger.info(f"[RotateSolver] Dragging slider {drag_x:.1f}px for {angle:.1f}° rotation...")

            from .puzzle_solver import humanized_drag_and_drop
            return await humanized_drag_and_drop(page, slider_selector, int(drag_x))

        except Exception as e:
            logger.debug(f"[RotateSolver] Playwright solve error: {e}")
            return False

    def _to_cv2(self, img_input: Union[str, bytes, Image.Image, np.ndarray]) -> Optional[np.ndarray]:
        """Normalize various image representations to OpenCV BGR numpy array."""
        if not HAS_OPENCV:
            raise ImportError("opencv-python is required for RotateCaptchaSolver. Run: pip install opencv-python")

        if isinstance(img_input, np.ndarray):
            return img_input
        elif isinstance(img_input, Image.Image):
            rgb = img_input.convert("RGB")
            return cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)
        elif isinstance(img_input, bytes):
            nparr = np.frombuffer(img_input, np.uint8)
            return cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        elif isinstance(img_input, str):
            return cv2.imread(img_input)
        return None


# Global singleton instance
rotate_captcha_solver = RotateCaptchaSolver()
