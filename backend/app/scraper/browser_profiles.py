import random
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional


@dataclass
class BrowserProfile:
    id: str
    name: str
    impersonate_target: str
    user_agent: str
    sec_ch_ua: str
    sec_ch_ua_platform: str
    sec_ch_ua_mobile: str
    sec_ch_ua_model: str = '""'
    platform: str = "Win32"
    locale: str = "en-US,en;q=0.9"
    timezone: str = "America/New_York"
    viewport_width: int = 1920
    viewport_height: int = 1080
    device_scale_factor: float = 1.0
    color_depth: int = 24
    hardware_concurrency: int = 8
    device_memory: int = 8
    is_mobile: bool = False

    def get_headers(self, referer: Optional[str] = None, origin: Optional[str] = None) -> Dict[str, str]:
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": self.locale,
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Sec-Ch-Ua": self.sec_ch_ua,
            "Sec-Ch-Ua-Mobile": self.sec_ch_ua_mobile,
            "Sec-Ch-Ua-Platform": self.sec_ch_ua_platform,
            "Sec-Ch-Ua-Model": self.sec_ch_ua_model,
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin" if referer else "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
            "Cache-Control": "max-age=0",
        }
        if referer:
            headers["Referer"] = referer
        if origin:
            headers["Origin"] = origin
        return headers


PROFILES: List[BrowserProfile] = [
    # 1. Chrome 128 on Windows 11
    BrowserProfile(
        id="chrome_win11",
        name="Chrome 128 / Windows 11",
        impersonate_target="chrome124",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        sec_ch_ua='"Chromium";v="128", "Not;A=Brand";v="24", "Google Chrome";v="128"',
        sec_ch_ua_platform='"Windows"',
        sec_ch_ua_mobile="?0",
        platform="Win32",
        locale="en-US,en;q=0.9",
        timezone="America/New_York",
        viewport_width=1920,
        viewport_height=1080,
        hardware_concurrency=12,
        device_memory=16,
    ),
    # 2. Chrome on macOS Sonoma
    BrowserProfile(
        id="chrome_macos",
        name="Chrome 128 / macOS Sonoma",
        impersonate_target="chrome124",
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        sec_ch_ua='"Chromium";v="128", "Not;A=Brand";v="24", "Google Chrome";v="128"',
        sec_ch_ua_platform='"macOS"',
        sec_ch_ua_mobile="?0",
        platform="MacIntel",
        locale="en-US,en;q=0.9",
        timezone="America/Los_Angeles",
        viewport_width=1440,
        viewport_height=900,
        device_scale_factor=2.0,
        hardware_concurrency=8,
        device_memory=16,
    ),
    # 3. Safari on macOS Sonoma
    BrowserProfile(
        id="safari_macos",
        name="Safari 17.5 / macOS Sonoma",
        impersonate_target="safari17_0",
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
        sec_ch_ua="",
        sec_ch_ua_platform='"macOS"',
        sec_ch_ua_mobile="?0",
        platform="MacIntel",
        locale="en-US,en;q=0.9",
        timezone="America/New_York",
        viewport_width=1728,
        viewport_height=1117,
        device_scale_factor=2.0,
        hardware_concurrency=10,
        device_memory=16,
    ),
    # 4. Edge on Windows 11
    BrowserProfile(
        id="edge_win11",
        name="Edge 128 / Windows 11",
        impersonate_target="edge120",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0",
        sec_ch_ua='"Chromium";v="128", "Not;A=Brand";v="24", "Microsoft Edge";v="128"',
        sec_ch_ua_platform='"Windows"',
        sec_ch_ua_mobile="?0",
        platform="Win32",
        locale="en-US,en;q=0.9",
        timezone="America/Chicago",
        viewport_width=1920,
        viewport_height=1080,
        hardware_concurrency=16,
        device_memory=32,
    ),
    # 5. Mobile Safari on iOS 17.5
    BrowserProfile(
        id="safari_ios",
        name="Mobile Safari / iOS 17.5",
        impersonate_target="safari17_0",
        user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
        sec_ch_ua="",
        sec_ch_ua_platform='"iOS"',
        sec_ch_ua_mobile="?1",
        sec_ch_ua_model='"iPhone"',
        platform="iPhone",
        locale="en-US,en;q=0.9",
        timezone="America/New_York",
        viewport_width=393,
        viewport_height=852,
        device_scale_factor=3.0,
        hardware_concurrency=6,
        device_memory=6,
        is_mobile=True,
    ),
]


def get_random_profile(mobile: bool = False) -> BrowserProfile:
    candidates = [p for p in PROFILES if p.is_mobile == mobile]
    return random.choice(candidates if candidates else PROFILES)


def get_profile_by_id(profile_id: str) -> BrowserProfile:
    for p in PROFILES:
        if p.id == profile_id:
            return p
    return PROFILES[0]
