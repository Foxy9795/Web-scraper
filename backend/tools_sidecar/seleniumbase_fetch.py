"""SeleniumBase UC + CDP mode (headless): Chrome driven over CDP without a webdriver attached to the page; waits out an automatic interstitial and asks the
library's own CDP-level captcha helper to click a Turnstile/reCAPTCHA checkbox when one is shown. Runs in its own virtualenv (phtools_sb)."""
import os
import re
import tempfile
import time

from _emit import arg, emit

os.chdir(tempfile.mkdtemp(prefix="seleniumbase_"))   # SeleniumBase writes ./latest_logs and ./downloaded_files in the working directory: one folder per run, no clashes

url, proxy, chrome = arg("--url"), arg("--proxy"), arg("--chrome")
MARKERS = ("just a moment", "challenge-platform", "cf-challenge", "attention required", "access denied", "verify you are human", "px-captcha", "datadome")


def challenged(source: str) -> bool:
    low = source[:60000].lower()
    return len(source) < 20000 and any(m in low for m in MARKERS)


try:
    from seleniumbase import SB
    kw = dict(uc=True, headless=True, test=True, locale="en-US")
    if proxy:
        kw["proxy"] = proxy.replace("http://", "").replace("https://", "")
    if chrome:
        kw["binary_location"] = chrome
    # One browser profile per store, kept between runs: the clearance cookie a wall issues once (Cloudflare's cf_clearance) is then reused instead of
    # earning it again with a new fingerprint on every visit.
    host = re.sub(r"[^a-z0-9.-]", "_", (re.sub(r"^https?://(www\.)?", "", url).split("/", 1)[0]).lower())[:60]
    profile = os.path.join(tempfile.gettempdir(), "pricehound_profiles", "seleniumbase", host)
    os.makedirs(profile, exist_ok=True)
    kw["user_data_dir"] = profile
    with SB(**kw) as sb:
        sb.activate_cdp_mode(url)
        source, tried_click = "", False
        for _ in range(7):
            time.sleep(2.5)
            source = sb.cdp.get_page_source() or ""
            if source and not challenged(source) and len(source) > 8000:
                break
            if not tried_click and source:
                tried_click = True
                try:
                    sb.cdp.solve_captcha()
                except Exception:
                    pass
        final = ""
        try:
            final = sb.cdp.get_current_url()
        except Exception:
            final = url
        cookies = {}
        try:
            cookies = {c.name: c.value for c in sb.cdp.get_all_cookies()}
        except Exception:
            pass
        emit(source, final or url, 200 if source else 0, cookies)
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
