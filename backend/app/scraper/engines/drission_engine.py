"""
DrissionPage Driverless Engine
Browser automation without WebDriver. Directly commands Chromium through
DevTools Protocol sockets to remain completely undetectable to WebDriver checks.
"""

from typing import Optional, Dict, Any
from pathlib import Path
import time
import warnings
warnings.filterwarnings("ignore")

try:
    from DrissionPage import ChromiumPage, ChromiumOptions
except ImportError:
    ChromiumPage = None
    ChromiumOptions = None


class DrissionEngine:
    def __init__(self, headless: bool = True):
        if ChromiumPage is None:
            raise ImportError("DrissionPage is not installed. Run: pip install DrissionPage")
        self.headless = headless

    def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        screenshot_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fetch a page using DrissionPage's driverless architecture."""
        co = ChromiumOptions()
        if self.headless:
            co.headless(True)
        co.set_argument("--no-sandbox")
        co.set_argument("--disable-gpu")

        page = ChromiumPage(addr_or_opts=co)
        try:
            page.get(url)

            if wait_seconds > 0:
                time.sleep(wait_seconds)

            title = page.title
            content = page.html
            final_url = page.url

            if screenshot_path:
                out_p = Path(screenshot_path)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                page.get_screenshot(path=str(out_p))

            return {
                "engine": "drissionpage",
                "title": title,
                "url": final_url,
                "content": content,
                "status": 200,
                "screenshot": screenshot_path,
            }
        finally:
            page.quit()


def scrape_with_drission(
    url: str,
    headless: bool = True,
    wait_seconds: float = 3.0,
    screenshot_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convenience functional interface for DrissionPage."""
    engine = DrissionEngine(headless=headless)
    return engine.fetch(
        url=url,
        wait_seconds=wait_seconds,
        screenshot_path=screenshot_path,
    )
