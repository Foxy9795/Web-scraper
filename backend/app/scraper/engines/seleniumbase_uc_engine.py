"""
SeleniumBase UC (Undetected ChromeDriver) Engine
Industry-standard bypass for Cloudflare Turnstile, Cloudflare 5-Second Challenges,
and perimeter anti-bot defenses using UC Mode.
"""

from typing import Optional, Dict, Any
from pathlib import Path
import time
import warnings
warnings.filterwarnings("ignore")

try:
    from seleniumbase import Driver
except ImportError:
    Driver = None


class SeleniumBaseUCEngine:
    def __init__(self, headless: bool = False, incognito: bool = True):
        if Driver is None:
            raise ImportError("SeleniumBase is not installed. Run: pip install seleniumbase")
        self.headless = headless
        self.incognito = incognito

    def fetch(
        self,
        url: str,
        reconnect_time: float = 4.0,
        wait_seconds: float = 3.0,
        screenshot_path: Optional[str] = None,
        solve_turnstile: bool = True,
    ) -> Dict[str, Any]:
        """
        Open a URL using Undetected ChromeDriver (UC Mode).
        Automatically handles Turnstile / Cloudflare challenges.
        """
        # UC Mode works best with headless=False or headless2=True
        driver = Driver(uc=True, headless=self.headless, incognito=self.incognito)
        try:
            # Reconnect mode bypasses Cloudflare challenge screens during initial TLS handshake
            driver.uc_open_with_reconnect(url, reconnect_time=reconnect_time)

            if solve_turnstile:
                try:
                    driver.uc_gui_click_captcha()
                except Exception:
                    pass

            if wait_seconds > 0:
                time.sleep(wait_seconds)

            title = driver.title
            content = driver.page_source
            final_url = driver.current_url

            if screenshot_path:
                out_p = Path(screenshot_path)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                driver.save_screenshot(str(out_p))

            return {
                "engine": "seleniumbase_uc",
                "title": title,
                "url": final_url,
                "content": content,
                "status": 200,
                "screenshot": screenshot_path,
            }
        finally:
            driver.quit()


def scrape_with_seleniumbase(
    url: str,
    headless: bool = False,
    reconnect_time: float = 4.0,
    wait_seconds: float = 3.0,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience functional interface for SeleniumBase UC Mode."""
    engine = SeleniumBaseUCEngine(headless=headless)
    return engine.fetch(
        url=url,
        reconnect_time=reconnect_time,
        wait_seconds=wait_seconds,
        screenshot_path=screenshot_path,
    )
