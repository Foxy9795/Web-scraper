"""
solvers/datadome_solver.py — DataDome Challenge Detection & Solver.

Handles DataDome device verification gates and interactive slider challenges
(hosted on geo.captcha-delivery.com). Supports both local computer-vision puzzle
solving and commercial API token dispatch (CapSolver / 2Captcha).
"""

import logging
import asyncio
import re
from typing import Optional, Dict, Any

logger = logging.getLogger("scraper.solvers.datadome")

DATADOME_IFRAME_REGEX = re.compile(r"geo\.captcha-delivery\.com/captcha/", re.IGNORECASE)


class DataDomeSolver:
    """
    Solver for DataDome device verification and slider challenges.
    """

    def is_datadome_html(self, html: str) -> bool:
        """Detects DataDome challenge in raw HTML."""
        if not html:
            return False
        return bool(
            "datadome" in html.lower()
            or "geo.captcha-delivery.com" in html
            or "dd.js" in html
            or "datadome=" in html.lower()
        )

    async def detect_datadome_frame(self, page) -> Optional[Any]:
        """Finds DataDome challenge frame on an active browser page."""
        try:
            for frame in page.frames:
                if DATADOME_IFRAME_REGEX.search(frame.url):
                    return frame
            # Check main frame element
            iframe_el = await page.query_selector("iframe[src*='captcha-delivery.com']")
            if iframe_el:
                return await iframe_el.content_frame()
        except Exception as e:
            logger.debug(f"[DataDomeSolver] Frame detect error: {e}")
        return None

    async def solve_playwright_page(
        self,
        page,
        capsolver_client=None,
        timeout_seconds: float = 35.0,
    ) -> bool:
        """
        Attempts to solve DataDome challenge on active Playwright page.
        """
        frame = await self.detect_datadome_frame(page)
        if not frame:
            content = await page.content()
            if not self.is_datadome_html(content):
                return True
            logger.warning("[DataDomeSolver] DataDome markers in HTML but iframe not accessible.")
            return False

        logger.info(f"[DataDomeSolver] Found DataDome challenge frame: {frame.url}")

        # 1. Check if slider element exists inside the frame
        try:
            slider_btn = await frame.query_selector(".slider, div[class*='slider-button'], div[role='slider']")
            bg_img = await frame.query_selector("img[class*='bg'], img.background, canvas")
            piece_img = await frame.query_selector("img[class*='piece'], img.fragment")

            if slider_btn and bg_img and piece_img:
                logger.info("[DataDomeSolver] Found DataDome slider elements. Attempting CV puzzle match...")
                bg_bytes = await bg_img.screenshot()
                piece_bytes = await piece_img.screenshot()

                from .opencv_puzzle_solver import find_puzzle_piece_offset
                offset = find_puzzle_piece_offset(bg_bytes, piece_bytes)

                if offset > 0:
                    from .puzzle_solver import humanized_drag_and_drop
                    box = await slider_btn.bounding_box()
                    if box:
                        await humanized_drag_and_drop(page, slider_btn, int(offset))
                        await asyncio.sleep(3.0)
                        return not await self.detect_datadome_frame(page)

        except Exception as e:
            logger.debug(f"[DataDomeSolver] Local puzzle error: {e}")

        # 2. Commercial CapSolver Token Dispatch
        if capsolver_client and hasattr(capsolver_client, "is_configured") and capsolver_client.is_configured:
            logger.info("[DataDomeSolver] Dispatching to CapSolver DataDome API...")
            try:
                task_res = await capsolver_client.create_task({
                    "type": "DataDomeSliderTask",
                    "websiteURL": page.url,
                    "captchaUrl": frame.url,
                })
                cookie_token = task_res.get("solution", {}).get("cookie")
                if cookie_token:
                    # Inject datadome cookie into context
                    domain = re.search(r"https?://([^/]+)", page.url).group(1)
                    await page.context.add_cookies([{
                        "name": "datadome",
                        "value": cookie_token,
                        "domain": domain,
                        "path": "/",
                    }])
                    await page.reload()
                    return True
            except Exception as ce:
                logger.debug(f"[DataDomeSolver] CapSolver DataDome error: {ce}")

        return False


datadome_solver = DataDomeSolver()
