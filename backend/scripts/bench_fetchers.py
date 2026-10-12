"""
Benchmark headless fetch tools against the same sample of walled stores, judged the way the pipeline judges: a page counts only when it is not a
challenge page AND the cascade's own extractor reads a price from it.

    python scripts/bench_fetchers.py <tool> [--stores-file stacks.json] [-n 16] [--out result.json]
    python scripts/bench_fetchers.py --list

Each tool is its own invocation, so several can run side by side. The sample file is a JSON list of {"domain", "url", "vendor"} objects.
Headless only. Requests are spaced and one store is fetched at a time per tool.
"""
import argparse
import asyncio
import collections
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scraper import browser_setup  # noqa: E402
from app.scraper.cascade import ScraperCascade, is_challenge_page  # noqa: E402

CHROME = browser_setup.real_chrome_executable() or ""
EDGE = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p)), "")
PROFILES = Path(os.environ.get("TEMP", ".")) / "bench_profiles"
WAIT = 7   # seconds the page keeps to settle / clear an automatic interstitial


async def _poll(get_html, url):
    """Read the page up to WAIT x 2.5 s, stopping early once it is neither a challenge nor empty."""
    html = ""
    for _ in range(WAIT):
        await asyncio.sleep(2.5)
        html = await get_html()
        if html and not is_challenge_page(html) and len(html) > 20000:
            break
    return html


# ---- tools -------------------------------------------------------------------------------------------------------------------------------
async def t_scout(url, browser_path):
    from app.scraper.scout_engine import scout_fetch
    html, _final, _cookies = await scout_fetch(url, browser_path, str(PROFILES / ("scout_" + Path(browser_path).stem)), None, is_challenge_page)
    return html


async def t_scout_chrome(url):
    return await t_scout(url, CHROME)


async def t_scout_edge(url):
    return await t_scout(url, EDGE)


async def t_zendriver(url):
    import zendriver as zd
    b = await zd.start(headless=True, browser_executable_path=CHROME, user_data_dir=str(PROFILES / "zendriver"), browser_args=["--window-size=1920,1080"])
    try:
        page = await b.get(url)
        return await _poll(page.get_content, url)
    finally:
        await b.stop()


async def t_nodriver(url):
    import nodriver as uc
    b = await uc.start(headless=True, browser_executable_path=CHROME, user_data_dir=str(PROFILES / "nodriver"), browser_args=["--window-size=1920,1080"])
    try:
        page = await b.get(url)
        return await _poll(page.get_content, url)
    finally:
        b.stop()


async def t_pydoll(url):
    from pydoll.browser.chromium import Chrome
    from pydoll.browser.options import ChromiumOptions
    opts = ChromiumOptions()
    opts.binary_location = CHROME
    for a in ("--headless=new", "--window-size=1920,1080", f"--user-data-dir={PROFILES / 'pydoll'}"):
        opts.add_argument(a)
    async with Chrome(options=opts) as browser:
        tab = await browser.start()
        await tab.go_to(url)

        async def html():
            return await tab.page_source()
        return await _poll(html, url)


async def t_selenium_driverless(url):
    from selenium_driverless import webdriver
    opts = webdriver.ChromeOptions()
    opts.binary_location = CHROME
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1920,1080")
    async with webdriver.Chrome(options=opts) as driver:
        await driver.get(url, wait_load=True)

        async def html():
            return await driver.page_source
        return await _poll(html, url)


def _drission_sync(url):
    from DrissionPage import ChromiumOptions, ChromiumPage
    co = ChromiumOptions().set_browser_path(CHROME).headless(True).set_argument("--window-size=1920,1080").auto_port()
    page = ChromiumPage(co)
    try:
        page.get(url)
        html = ""
        for _ in range(WAIT):
            time.sleep(2.5)
            html = page.html
            if html and not is_challenge_page(html) and len(html) > 20000:
                break
        return html
    finally:
        page.quit()


async def t_drissionpage(url):
    return await asyncio.to_thread(_drission_sync, url)


def _botasaurus_sync(url):
    from botasaurus_driver import Driver
    d = Driver(headless=True)
    try:
        d.get(url)
        html = ""
        for _ in range(WAIT):
            time.sleep(2.5)
            html = d.page_html
            if html and not is_challenge_page(html) and len(html) > 20000:
                break
        return html
    finally:
        d.close()


async def t_botasaurus(url):
    return await asyncio.to_thread(_botasaurus_sync, url)


async def _pw_family(url, module, name):
    mod = __import__(module + ".async_api", fromlist=["async_playwright"])
    pw = await mod.async_playwright().start()
    try:
        b = await pw.chromium.launch(channel="chrome", headless=True, args=["--window-size=1920,1080"])
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, locale="en-US")
        page = await ctx.new_page()
        cdp = await ctx.new_cdp_session(page)
        info = await cdp.send("Browser.getVersion")
        ua = info["userAgent"].replace("HeadlessChrome", "Chrome")
        m = re.search(r"Chrome/(\d+)\.(\d+)\.(\d+)\.(\d+)", ua)
        if m:
            major, full = m.group(1), ".".join(m.groups())
            meta = {"brands": [{"brand": "Chromium", "version": major}, {"brand": "Google Chrome", "version": major}, {"brand": "Not A(Brand", "version": "99"}],
                    "fullVersionList": [{"brand": "Chromium", "version": full}, {"brand": "Google Chrome", "version": full}, {"brand": "Not A(Brand", "version": "99.0.0.0"}],
                    "platform": "Windows", "platformVersion": "15.0.0", "architecture": "x86", "model": "", "mobile": False, "bitness": "64", "wow64": False}
            await cdp.send("Emulation.setUserAgentOverride", {"userAgent": ua, "acceptLanguage": "en-US,en;q=0.9", "platform": "Win32", "userAgentMetadata": meta})
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        return await _poll(page.content, url)
    finally:
        await pw.stop()


async def t_patchright(url):
    return await _pw_family(url, "patchright", "patchright")


async def t_rebrowser(url):
    os.environ.setdefault("REBROWSER_PATCHES_RUNTIME_FIX_MODE", "addBinding")
    return await _pw_family(url, "rebrowser_playwright", "rebrowser")


async def t_camoufox(url):
    from camoufox.async_api import AsyncCamoufox
    async with AsyncCamoufox(headless=True, humanize=True, os="windows") as b:
        page = await b.new_page()
        await page.goto(url, timeout=45000)
        return await _poll(page.content, url)


def _hrequests_sync(url):
    import hrequests
    r = hrequests.get(url, browser="chrome", timeout=30)
    return r.text


async def t_hrequests(url):
    return await asyncio.to_thread(_hrequests_sync, url)


def _oxide_sync(url):
    import browser_oxide as bo
    try:
        browser = bo.Browser(bo.Profile.chrome())
    except Exception:
        browser = bo.Browser()
    try:
        return browser.navigate(url).html
    finally:
        browser.close()


async def t_browser_oxide(url):
    return await asyncio.to_thread(_oxide_sync, url)


async def t_niquests(url):
    import niquests
    r = await niquests.aget(url, timeout=30, allow_redirects=True)
    return r.text


def _sidecar_tool(name):
    async def _run(url):
        from app.scraper import sidecar
        return (await sidecar.run(name, url, None, timeout=150)).html
    return _run


TOOLS = {
    "browser_oxide": t_browser_oxide, "niquests": t_niquests,
    "scout_chrome": t_scout_chrome, "scout_edge": t_scout_edge, "zendriver": t_zendriver, "nodriver": t_nodriver, "pydoll": t_pydoll,
    "selenium_driverless": t_selenium_driverless, "drissionpage": t_drissionpage, "botasaurus": t_botasaurus, "patchright": t_patchright,
    "rebrowser": t_rebrowser, "camoufox": t_camoufox, "hrequests": t_hrequests,
}


def _register_sidecars():
    from app.scraper import binary_tools, sidecar
    for name in sidecar.TOOLS:
        TOOLS[name] = _sidecar_tool(name)

    async def _moli(url):
        return (await binary_tools.moli_fetch(url, None)).html
    TOOLS["moli"] = _moli


_register_sidecars()


def judge(html: str, url: str) -> str:
    if not html or len(html) < 500:
        return "EMPTY"
    if is_challenge_page(html):
        return "CHALLENGE"
    data, _layer = ScraperCascade().extract_from_rendered_html(html, url)
    return "PRICED" if data and data.price else "PAGE_NO_PRICE"


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tool", nargs="?")
    ap.add_argument("--stores-file")
    ap.add_argument("-n", type=int, default=16)
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list or not args.tool:
        print("\n".join(TOOLS))
        return 0
    stores = json.load(open(args.stores_file, encoding="utf8"))[: args.n]
    PROFILES.mkdir(parents=True, exist_ok=True)
    fn = TOOLS[args.tool]
    results = []
    for s in stores:
        t0 = time.time()
        try:
            html = await asyncio.wait_for(fn(s["url"]), 90)
            verdict = judge(html or "", s["url"])
        except Exception as exc:
            verdict = "ERR:" + type(exc).__name__
        results.append({"domain": s["domain"], "vendor": s.get("vendor"), "result": verdict, "secs": round(time.time() - t0, 1)})
        print(f"{args.tool:<18}{s['domain']:<26}{str(s.get('vendor')):<12}{verdict:<16}{results[-1]['secs']}", flush=True)
        await asyncio.sleep(1.0)
    summary = dict(collections.Counter(r["result"] for r in results))
    print(args.tool, "SUMMARY", summary, flush=True)
    if args.out:
        json.dump({"tool": args.tool, "summary": summary, "results": results}, open(args.out, "w"), indent=0)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
