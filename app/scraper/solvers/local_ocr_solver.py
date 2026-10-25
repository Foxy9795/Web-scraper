"""
solvers/local_ocr_solver.py — 100% Local / Free Alphanumeric & Math CAPTCHA Solver.
Zero external APIs. Uses OpenCV morphological filtering, contour segmentation,
arithmetic expression evaluation, and neural OCR models to resolve traditional
text and math verification challenges.
"""

import io
import re
import math
import random
import asyncio
import logging
from typing import Optional, List, Tuple, Dict, Any
import numpy as np

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    from amazoncaptcha import AmazonCaptcha
    HAS_AMAZONCAPTCHA = True
except ImportError:
    HAS_AMAZONCAPTCHA = False

try:
    import pytesseract
    HAS_PYTESSERACT = True
except ImportError:
    HAS_PYTESSERACT = False

logger = logging.getLogger("scraper.solvers.local_ocr")


class LocalOCRSolver:
    """
    Completely offline, zero-API universal CAPTCHA OCR and math solver.
    """

    @staticmethod
    def solve_math_text(text: str) -> Optional[int]:
        """
        Parses and evaluates arithmetic CAPTCHA questions.
        Examples:
          '12 + 5 = ?' -> 17
          'What is 8 minus 3?' -> 5
          '4 * 6 =' -> 24
          '15 / 3' -> 5
        """
        if not text:
            return None

        clean = text.lower().replace("×", "*").replace("÷", "/").replace("plus", "+").replace("minus", "-").replace("times", "*")
        
        # Match standard binary arithmetic: num op num
        m = re.search(r"(\d+)\s*([\+\-\*\/])\s*(\d+)", clean)
        if m:
            n1 = int(m.group(1))
            op = m.group(2)
            n2 = int(m.group(3))
            if op == "+":
                return n1 + n2
            elif op == "-":
                return n1 - n2
            elif op == "*":
                return n1 * n2
            elif op == "/" and n2 != 0:
                return n1 // n2

        return None

    @staticmethod
    def preprocess_image_bytes(image_bytes: bytes) -> Optional[bytes]:
        """
        Denoises, enhances contrast, and removes interference lines from a CAPTCHA image using OpenCV.
        """
        if not HAS_CV2 or not image_bytes or len(image_bytes) < 32:
            return image_bytes

        try:
            arr = np.frombuffer(image_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is None:
                return image_bytes

            # 1. Grayscale
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # 2. Resize to enhance feature resolution
            h, w = gray.shape[:2]
            scaled = cv2.resize(gray, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)

            # 3. Bilateral filter to smooth background noise while keeping character edges sharp
            filtered = cv2.bilateralFilter(scaled, 9, 75, 75)

            # 4. Otsu adaptive threshold
            _, binary = cv2.threshold(filtered, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

            # 5. Morphological opening (removes thin interference lines and salt-and-pepper noise)
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
            opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

            # Invert back to black text on white background
            clean = cv2.bitwise_not(opened)

            _, encoded = cv2.imencode(".png", clean)
            return encoded.tobytes()
        except Exception as e:
            logger.debug(f"[LocalOCRSolver] Preprocess error: {e}")
            return image_bytes

    def solve_image(self, image_bytes: bytes) -> Optional[str]:
        """
        Resolves an image CAPTCHA locally using neural models, morphology, and Tesseract if available.
        """
        if not image_bytes or len(image_bytes) < 32:
            return None

        # 1. Primary: AmazonCaptcha neural network
        if HAS_AMAZONCAPTCHA:
            try:
                captcha = AmazonCaptcha(io.BytesIO(image_bytes))
                sol = captcha.solve()
                if sol and sol != "Not solved" and len(sol) >= 4:
                    logger.info(f"[LocalOCRSolver] Solved via AmazonCaptcha neural model: {sol}")
                    return sol.upper()
            except Exception:
                pass

        # 2. Preprocess image with OpenCV noise stripping
        cleaned_bytes = self.preprocess_image_bytes(image_bytes)

        # 3. Try AmazonCaptcha on cleaned image
        if HAS_AMAZONCAPTCHA and cleaned_bytes:
            try:
                captcha = AmazonCaptcha(io.BytesIO(cleaned_bytes))
                sol = captcha.solve()
                if sol and sol != "Not solved" and len(sol) >= 4:
                    logger.info(f"[LocalOCRSolver] Solved via cleaned AmazonCaptcha: {sol}")
                    return sol.upper()
            except Exception:
                pass

        # 4. Fallback to pytesseract if installed and binary available
        if HAS_PYTESSERACT and HAS_PIL:
            try:
                img = Image.open(io.BytesIO(cleaned_bytes or image_bytes))
                text = pytesseract.image_to_string(img, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-*/=")
                cleaned_text = re.sub(r"[^A-Za-z0-9\+\-\*\/=]", "", text).strip()
                
                # Check if it's a math expression
                math_val = self.solve_math_text(cleaned_text)
                if math_val is not None:
                    return str(math_val)

                if len(cleaned_text) >= 3:
                    return cleaned_text
            except Exception:
                pass

        return None

    async def solve_playwright_image_captcha(self, page, timeout_seconds: float = 15.0) -> bool:
        """
        Locates candidate image CAPTCHA elements on an active Playwright page,
        screenshots the image bytes, runs offline neural / morphological OCR,
        locates the corresponding input box, types the solution, and submits.
        """
        try:
            # 1. Candidate image selectors
            img_selectors = [
                "img[src*='captcha']",
                "img[id*='captcha']",
                "img[class*='captcha']",
                "img[alt*='captcha']",
                "img[src*='validate']",
                "img[src*='robot']",
                "img[src*='check']",
                "img[src*='secur']",
                "canvas[class*='captcha']",
                ".captcha-image img",
                "#captcha-img",
                "#captcha_image",
            ]

            img_element = None
            for sel in img_selectors:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    img_element = el
                    break

            if not img_element:
                return False

            logger.info("[LocalOCRSolver] Found visible image CAPTCHA element. Capturing screenshot bytes...")
            img_bytes = await img_element.screenshot()
            if not img_bytes or len(img_bytes) < 32:
                return False

            # 2. Solve image bytes
            sol = self.solve_image(img_bytes)
            if not sol:
                logger.info("[LocalOCRSolver] Unable to transcribe image CAPTCHA locally.")
                return False

            logger.info(f"[LocalOCRSolver] Solved image CAPTCHA text: '{sol}'. Finding input field...")

            # 3. Candidate input field selectors
            input_selectors = [
                "input[name*='captcha']",
                "input[id*='captcha']",
                "input[name*='code']",
                "input[id*='code']",
                "input[name*='verify']",
                "input[name*='answer']",
                "input[placeholder*='code']",
                "input[placeholder*='captcha']",
                "input[placeholder*='characters']",
                "input[placeholder*='letters']",
                "input[type='text']:not([name*='user']):not([name*='email']):not([name*='search']):not([name*='login']):not([name*='phone'])",
                "input[type='text']",
            ]

            input_element = None
            for sel in input_selectors:
                el = await page.query_selector(sel)
                if el and await el.is_visible():
                    input_element = el
                    break

            if not input_element:
                return False

            # 4. Humanized typing
            await input_element.click()
            await asyncio.sleep(0.1)
            await input_element.fill("")
            for char in str(sol):
                await input_element.type(char, delay=random.randint(50, 130))
            await asyncio.sleep(0.3)

            # 5. Submit
            submit_selectors = [
                "button[type='submit']",
                "input[type='submit']",
                "button:has-text('Submit')",
                "button:has-text('Verify')",
                "button:has-text('Continue')",
                "button[id*='submit']",
                "button[id*='verify']",
            ]

            submitted = False
            for sel in submit_selectors:
                btn = await page.query_selector(sel)
                if btn and await btn.is_visible():
                    await btn.click()
                    submitted = True
                    break

            if not submitted:
                # Press Enter key in the input box
                await input_element.press("Enter")

            await page.wait_for_timeout(2000)
            logger.info("[LocalOCRSolver] Submitted image CAPTCHA solution.")
            return True

        except Exception as e:
            logger.debug(f"[LocalOCRSolver] solve_playwright_image_captcha error: {e}")
            return False


local_ocr_solver = LocalOCRSolver()
