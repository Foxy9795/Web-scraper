"""
One browser identity for every outbound request: the TLS fingerprint curl_cffi impersonates, the User-Agent and the Client Hints
must all describe the same Chrome, or bot detection sees a contradiction (e.g. a Chrome/128 User-Agent on a Chrome/124 handshake).

CHROME_TARGET is the newest `chromeNNN` the installed curl_cffi can impersonate; everything else is derived from its major version.
"""
import re
from typing import List, Optional

FALLBACK_TARGET = "chrome124"
_GREASE_CHARS = [" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_"]
_GREASE_VERSIONS = ["8", "99", "24"]
_GREASE_ORDERS = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]


def _desktop_targets(prefix: str) -> List[str]:
    """Impersonation targets like 'chrome124' (no android/ios variants), oldest to newest."""
    try:
        from curl_cffi.requests import BrowserType
        found = []
        for browser in BrowserType:
            match = re.fullmatch(rf"{prefix}(\d+)", browser.value)
            if match:
                found.append((int(match.group(1)), browser.value))
        return [name for _, name in sorted(found)]
    except Exception:
        return []


def sec_ch_ua(major: int, brand: str = "Google Chrome") -> str:
    """The sec-ch-ua header Chromium generates for a major version (its GREASE brand/version/order are a fixed function of the version)."""
    grease_brand = f"Not{_GREASE_CHARS[major % 11]}A{_GREASE_CHARS[(major + 1) % 11]}Brand"
    entries = [None, None, None]
    order = _GREASE_ORDERS[major % 6]
    entries[order[0]] = (grease_brand, _GREASE_VERSIONS[major % 3])
    entries[order[1]] = ("Chromium", str(major))
    entries[order[2]] = (brand, str(major))
    return ", ".join(f'"{name}";v="{version}"' for name, version in entries)


_chrome_targets = _desktop_targets("chrome")
CHROME_TARGET: str = _chrome_targets[-1] if _chrome_targets else FALLBACK_TARGET
CHROME_PREV_TARGET: str = _chrome_targets[-2] if len(_chrome_targets) > 1 else CHROME_TARGET
CHROME_MAJOR: int = int(re.search(r"\d+", CHROME_TARGET).group())

CHROME_WIN_UA = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{CHROME_MAJOR}.0.0.0 Safari/537.36"
CHROME_MAC_UA = f"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{CHROME_MAJOR}.0.0.0 Safari/537.36"
EDGE_WIN_UA = f"{CHROME_WIN_UA} Edg/{CHROME_MAJOR}.0.0.0"
CHROME_SEC_CH_UA = sec_ch_ua(CHROME_MAJOR)
EDGE_SEC_CH_UA = sec_ch_ua(CHROME_MAJOR, "Microsoft Edge")


def newest_target(prefix: str, default: Optional[str] = None) -> Optional[str]:
    targets = _desktop_targets(prefix)
    return targets[-1] if targets else default
