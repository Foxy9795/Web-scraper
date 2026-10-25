"""
PriceHound Gen 6 — Amazon Captcha Solver & Session Unlocker
Detects Amazon's "Enter the characters you see below" image challenge,
extracts captcha parameters, and provides session bypass logic.
"""

import re
import io
import logging
import urllib.parse
from typing import Optional, Tuple, Dict
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession
import httpx

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

logger = logging.getLogger("pricehound.amazon_captcha")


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


amazon_captcha_solver = AmazonCaptchaSolver()
