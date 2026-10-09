"""
PriceHound Gen 6 — Smart Header & Client Hints Generator.
Generates fully consistent HTTP/2 headers, Client Hints (Sec-CH-UA), and Accept-Language matrices
tailored to the specific User-Agent and target domain.
"""

import random
from typing import Dict, Optional
import logging
from app.scraper.browser_identity import CHROME_WIN_UA, CHROME_MAC_UA, CHROME_SEC_CH_UA
logger = logging.getLogger(__name__)

try:
    from browserforge.headers import HeaderGenerator
    _hg = HeaderGenerator()
except Exception:
    _hg = None


CHROME_CLIENT_HINTS = {
    "windows": {
        "sec-ch-ua": CHROME_SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-ch-ua-platform-version": '"15.0.0"',
        "sec-ch-ua-arch": '"x86"',
        "sec-ch-ua-bitness": '"64"',
    },
    "macos": {
        "sec-ch-ua": CHROME_SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "sec-ch-ua-platform-version": '"14.4.1"',
        "sec-ch-ua-arch": '"arm"',
        "sec-ch-ua-bitness": '"64"',
    }
}


class SmartHeaderGenerator:
    """
    Constructs high-reputation HTTP headers matching browser profiles.
    """

    @staticmethod
    def get_browser_headers(
        domain: str = "",
        user_agent: Optional[str] = None,
        is_mobile: bool = False,
        platform: str = "windows"
    ) -> Dict[str, str]:
        """
        Builds a comprehensive dictionary of modern browser headers.
        Uses BrowserForge statistical distributions if available, falling back to static profiles.
        """
        if _hg and not user_agent:
            try:
                b_type = "chrome"
                os_type = "windows" if platform == "windows" else ("android" if is_mobile else "macos")
                generated = _hg.generate(browser=b_type, os=os_type)
                if generated:
                    headers = dict(generated)
                    if "amazon" in domain:
                        headers["rtt"] = str(random.choice([50, 100, 150]))
                        headers["downlink"] = "10"
                        headers["ect"] = "4g"
                    return headers
            except Exception:
                logger.debug("smart_header_generator.get_browser_headers: ignored error", exc_info=True)

        ua = user_agent or (
            CHROME_WIN_UA
            if platform == "windows" else
            CHROME_MAC_UA
        )


        hints = CHROME_CLIENT_HINTS.get(platform, CHROME_CLIENT_HINTS["windows"])

        headers = {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Priority": "u=0, i",
            "DNT": "1",
            "sec-ch-ua": hints["sec-ch-ua"],
            "sec-ch-ua-mobile": "?1" if is_mobile else hints["sec-ch-ua-mobile"],
            "sec-ch-ua-platform": hints["sec-ch-ua-platform"],
        }

        # Store-specific optimizations
        if "amazon" in domain:
            headers["rtt"] = str(random.choice([50, 100, 150]))
            headers["downlink"] = "10"
            headers["ect"] = "4g"

        return headers
