"""The identity helpers must reproduce what real Chrome sends, and the code base must not hardcode a stale one."""
import re
from pathlib import Path

from app.scraper import browser_identity as bi


def test_sec_ch_ua_matches_real_chrome_headers():
    # Headers copied from real Chrome releases (the GREASE brand, its version and the entry order all change with the major version).
    assert bi.sec_ch_ua(124) == '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"'
    assert bi.sec_ch_ua(128) == '"Chromium";v="128", "Not;A=Brand";v="24", "Google Chrome";v="128"'
    assert bi.sec_ch_ua(131) == '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"'


def test_identity_is_internally_consistent():
    assert bi.CHROME_TARGET == f"chrome{bi.CHROME_MAJOR}"
    assert f"Chrome/{bi.CHROME_MAJOR}.0.0.0" in bi.CHROME_WIN_UA and f"Chrome/{bi.CHROME_MAJOR}.0.0.0" in bi.CHROME_MAC_UA
    assert f'"Google Chrome";v="{bi.CHROME_MAJOR}"' in bi.CHROME_SEC_CH_UA
    assert f'"Microsoft Edge";v="{bi.CHROME_MAJOR}"' in bi.EDGE_SEC_CH_UA and bi.EDGE_WIN_UA.endswith(f"Edg/{bi.CHROME_MAJOR}.0.0.0")


def test_target_is_one_curl_cffi_can_impersonate():
    from curl_cffi.requests import BrowserType
    assert bi.CHROME_TARGET in {b.value for b in BrowserType} or bi.CHROME_TARGET == bi.FALLBACK_TARGET


def test_no_module_hardcodes_a_chrome_identity():
    """Hardcoded 'chrome124' / 'Chrome/128.0.0.0' strings drift out of sync with the TLS fingerprint: use browser_identity."""
    app_dir = Path(__file__).resolve().parents[1] / "app"
    offenders = []
    for path in app_dir.rglob("*.py"):
        if path.name == "browser_identity.py" or "tools" in path.relative_to(app_dir).parts:  # tools/ is vendored third-party code
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"[\"']chrome1\d\d[\"']", text) or re.search(r"Chrome/1\d\d\.0\.0\.0", text):
            offenders.append(str(path.relative_to(app_dir)))
    assert not offenders, f"hardcoded Chrome identity in: {offenders}"
