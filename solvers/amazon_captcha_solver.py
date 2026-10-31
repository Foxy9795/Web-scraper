"""
solvers/amazon_captcha_solver.py — Amazon Robot Check & Captcha Solver.
Detects Amazon's "Enter the characters you see below" challenge,
extracts captcha parameters, solves with high-precision OCR (amazoncaptcha),
and submits form solutions via HTTP or Playwright page.
"""

import re
import io
import asyncio
import logging
import urllib.parse
from typing import Optional, Tuple, Dict, Any
from bs4 import BeautifulSoup
import httpx

try:
    from amazoncaptcha import AmazonCaptcha
    HAS_AMAZONCAPTCHA = True
except ImportError:
    HAS_AMAZONCAPTCHA = False

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

logger = logging.getLogger("scraper.solvers.amazon_captcha")


class AmazonCaptchaSolver:
    """
    Automated detector and resolver for Amazon WAF image captchas.
    """

    def is_captcha_page(self, html: str) -> bool:
        """Check if HTML content is an Amazon robot challenge."""
        if not html:
            return False
        return (
            "images-na.ssl-images-amazon.com/images/G/01/captcha/" in html
            or "validateCaptcha" in html
            or ("Enter the characters you see below" in html and "amazon" in html.lower())
        )

    def extract_captcha_form_data(self, html: str) -> Optional[Dict[str, str]]:
        """Extract captcha image URL and hidden form tokens from Amazon HTML."""
        soup = BeautifulSoup(html, "lxml")
        form = soup.select_one("form[action*='validateCaptcha']")
        if not form:
            return None

        img = form.select_one("img[src*='captcha']") or soup.select_one("img[src*='captcha']")
        if not img or not img.get("src"):
            return None

        img_url = img["src"]
        amzn = ""
        amzn_r = ""

        amzn_inp = form.select_one("input[name='amzn']")
        if amzn_inp and amzn_inp.get("value"):
            amzn = amzn_inp["value"]

        amzn_r_inp = form.select_one("input[name='amzn-r']")
        if amzn_r_inp and amzn_r_inp.get("value"):
            amzn_r = amzn_r_inp["value"]

        action = form.get("action", "/errors/validateCaptcha")

        return {
            "img_url": img_url,
            "amzn": amzn,
            "amzn_r": amzn_r,
            "action": action
        }

    def solve_image_url(self, img_url: str) -> Optional[str]:
        """Solves Amazon 6-character captcha from image URL."""
        if HAS_AMAZONCAPTCHA:
            try:
                captcha = AmazonCaptcha.fromlink(img_url)
                solution = captcha.solve()
                if solution and len(solution) == 6:
                    logger.info(f"[AmazonCaptcha] Solved via AmazonCaptcha: {solution}")
                    return solution
            except Exception as e:
                logger.debug(f"[AmazonCaptcha] AmazonCaptcha.fromlink error: {e}")

        # Fallback via direct image download + PIL
        try:
            resp = httpx.get(img_url, timeout=10.0)
            if resp.status_code == 200:
                if HAS_AMAZONCAPTCHA:
                    captcha = AmazonCaptcha(io.BytesIO(resp.content))
                    solution = captcha.solve()
                    if solution and len(solution) == 6:
                        return solution
        except Exception as e:
            logger.debug(f"[AmazonCaptcha] Fallback download error: {e}")

        return None

    async def solve_playwright_page(self, page, timeout_seconds: float = 15.0) -> bool:
        """
        Inspects an active Playwright / Patchright page for Amazon captcha,
        extracts the image, solves the characters, fills the form, and submits.
        """
        try:
            content = await page.content()
            if not self.is_captcha_page(content):
                return False

            logger.info("[AmazonCaptcha] Amazon CAPTCHA page detected on active page!")

            # 1. Check for 1-click "Continue shopping" interstitial
            has_captcha_img = await page.query_selector("img[src*='captcha']")
            continue_btn = await page.query_selector("button:has-text('Continue shopping'), form[action*='validateCaptcha'] button[type='submit']")
            if continue_btn and not has_captcha_img:
                logger.info("[AmazonCaptcha] Detected Amazon 1-click 'Continue shopping' interstitial. Clicking...")
                await continue_btn.click()
                await page.wait_for_load_state("networkidle", timeout=10000)
                await page.wait_for_timeout(1500)
                new_content = await page.content()
                if not self.is_captcha_page(new_content):
                    logger.info("[AmazonCaptcha] Successfully bypassed Amazon 1-click barrier!")
                    return True

            form_data = self.extract_captcha_form_data(content)
            if not form_data:
                # Try locating input directly in DOM
                img_el = await page.query_selector("img[src*='captcha']")
                if not img_el:
                    return False
                img_url = await img_el.get_attribute("src")
            else:
                img_url = form_data["img_url"]

            if not img_url:
                return False

            logger.info(f"[AmazonCaptcha] Solving captcha from {img_url}...")
            solution = self.solve_image_url(img_url)
            if not solution or solution == "Not solved":
                logger.warning("[AmazonCaptcha] Failed to solve Amazon image captcha")
                return False

            logger.info(f"[AmazonCaptcha] Solved: {solution}. Submitting form...")
            input_box = await page.query_selector("#captchacharacters, input[name='field-keywords']")
            if input_box:
                await input_box.fill(solution)
                await asyncio.sleep(0.3)
                submit_btn = await page.query_selector("button[type='submit'], input[type='submit']")
                if submit_btn:
                    await submit_btn.click()
                else:
                    await page.keyboard.press("Enter")

                await page.wait_for_load_state("networkidle", timeout=10000)
                await page.wait_for_timeout(1500)

                new_content = await page.content()
                if not self.is_captcha_page(new_content):
                    logger.info("[AmazonCaptcha] Successfully bypassed Amazon robot check!")
                    return True
                else:
                    logger.warning("[AmazonCaptcha] Challenge remained after submission.")

        except Exception as e:
            logger.debug(f"[AmazonCaptcha] solve_playwright_page exception: {e}")

        return False


amazon_captcha_solver = AmazonCaptchaSolver()
