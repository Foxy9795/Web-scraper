"""
Registry of headless fetch tools for walled stores.

Different walls beat different tools, and the tools that work change over time, so the cascade does not hard-code one: it asks this registry for an ORDER
(the operator's ``BROWSER_TOOL_ORDER``, with the tool that last worked for the domain first) and tries each tool until one returns a real page. Every adapter
is headless, imports its library lazily (a missing package just makes that tool unavailable), and returns the same ``ToolResult``. The cascade still runs the
page-type gates, the extractor and the trust gate on whatever comes back: a tool only supplies HTML.

Measured on 16 walled stores, priced by the real extractor (scripts/bench_fetchers.py, saved in docs/coverage/tool_bench.json): selenium-driverless 4,
Camoufox 2, VoidCrawl 2, then 1 each for Scout, Botasaurus, Crawlee, Patchright, Crawl4AI, Scrapling (dynamic) and Moli, and 0 for zendriver, Brimp,
Scrapling (HTTP/stealth), BrowserOxide, hrequests, rebrowser, wreq, niquests, DrissionPage, pydoll and nodriver. That is the default order (priced first, then
how many walls the page got through). Re-run the benchmark after any change; do not trust this docstring over the numbers.

Licences: selenium-driverless is CC BY-NC-SA 4.0 (non-commercial use); nodriver and its forks are AGPL-3.0. Fine for a personal tracker, check before redistributing.
"""
import asyncio
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, List, Optional

from app.core.config import settings
from app.scraper import browser_setup

logger = logging.getLogger("pricehound.browser_tools")

DEFAULT_ORDER = ("selenium_driverless,edge,camoufox,seleniumbase,voidcrawl,scout,botasaurus,crawlee,patchright,crawl4ai,scrapling_dynamic,moli,zendriver,botright,antigravity_stealth,"
                 "brimp,scrapling_http,rebrowser,scrapling_stealth,wreq,drissionpage,pydoll,nodriver,playwright")
_WAIT_ROUNDS = 7

# Tools that did best against a vendor in docs/coverage/tool_bench.json (16 walled stores; wall-passed counts). Only entries the data supports belong here:
# DataDome pages loaded for Camoufox (2) and Scout (2) but for selenium-driverless only once.
VENDOR_FIRST: Dict[str, List[str]] = {"datadome": ["scout"]}


@dataclass
class ToolResult:
    html: Optional[str]
    final_url: str = ""
    cookies: Dict[str, str] = field(default_factory=dict)
    network_json: List[str] = field(default_factory=list)   # the page's own same-site JSON responses (corroboration material only)
    network: List[tuple] = field(default_factory=list)       # the same responses as (url, body) pairs, for the API Miner
    status: int = 200                                        # the HTTP status when the tool knows it (HTTP-only tools return a 403 body as a 'page')


def _chrome() -> str:
    path = browser_setup.real_chrome_executable() or browser_setup.chromium_executable()
    if not path:
        raise RuntimeError("no Chrome/Chromium binary available")
    return path


def _profile(name: str) -> str:
    return settings.data_path("browser_tools", name, "profile")


async def _poll(get_html: Callable[[], Awaitable[str]], is_challenge) -> str:
    """Read the page up to _WAIT_ROUNDS x 2.5 s, stopping once it is neither a challenge nor a stub (an interstitial usually clears on its own)."""
    html = ""
    for _ in range(_WAIT_ROUNDS):
        await asyncio.sleep(2.5)
        html = await get_html()
        if html and not is_challenge(html) and len(html) > 20000:
            break
    return html


# ---- adapters ---------------------------------------------------------------------------------------------------------------------------------
async def _selenium_driverless(url, proxy, is_challenge) -> ToolResult:
    from selenium_driverless import webdriver
    opts = webdriver.ChromeOptions()
    opts.binary_location = _chrome()
    if browser_setup.headed_ready(settings.BROWSER_HEADED):
        opts.add_argument("--window-position=-32000,-32000")   # a real windowed Chrome (it passes walls that refuse headless ones), placed off-screen
    else:
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1920,1080")
    if proxy:
        opts.add_argument(f"--proxy-server={proxy}")
    async with webdriver.Chrome(options=opts) as driver:
        await driver.get(url, wait_load=True)
        html = await _poll(lambda: driver.page_source, is_challenge)
        cookies = {c["name"]: c["value"] for c in (await driver.get_cookies()) if "name" in c and "value" in c}
        return ToolResult(html, await driver.current_url, cookies)


async def _scout(url, proxy, is_challenge) -> ToolResult:
    from urllib.parse import urlparse
    from app.scraper.scout_engine import Scout
    from app.scraper.trust import registrable_site
    # A fresh profile per run (deleted on close): a shared one is locked by a second concurrent scrape and carries other sites' cookies.
    async with Scout(_chrome(), None, proxy, endpoint=settings.REMOTE_CDP_URL or None) as scout:
        html, final_url = await scout.fetch(url, is_challenge)
        site = registrable_site(urlparse(url).hostname or "")
        pairs = await scout.captured_responses(site)
        return ToolResult(html, final_url, await scout.cookies(site), [b for _u, b in pairs], pairs)


def _botasaurus_sync(url, proxy, is_challenge) -> ToolResult:
    import time
    from botasaurus_driver import Driver
    driver = Driver(headless=True, **({"proxy": proxy} if proxy else {}))
    try:
        driver.get(url)
        html = ""
        for _ in range(_WAIT_ROUNDS):
            time.sleep(2.5)
            html = driver.page_html
            if html and not is_challenge(html) and len(html) > 20000:
                break
        return ToolResult(html, driver.current_url)
    finally:
        driver.close()


async def _botasaurus(url, proxy, is_challenge) -> ToolResult:
    return await asyncio.to_thread(_botasaurus_sync, url, proxy, is_challenge)


async def _patchright_family(module: str, url, proxy, is_challenge) -> ToolResult:
    mod = __import__(module + ".async_api", fromlist=["async_playwright"])
    pw = await mod.async_playwright().start()
    try:
        launch = {"channel": "chrome", "headless": True, "args": ["--window-size=1920,1080"]}
        if proxy:
            launch["proxy"] = {"server": proxy}
        browser = await pw.chromium.launch(**launch)
        ctx = await browser.new_context(viewport={"width": 1920, "height": 1080}, locale="en-US")
        page = await ctx.new_page()
        cdp = await ctx.new_cdp_session(page)
        info = await cdp.send("Browser.getVersion")   # headless sends no client hints: give it the real browser's, like a normal Chrome
        ua = info["userAgent"].replace("HeadlessChrome", "Chrome")
        m = re.search(r"Chrome/(\d+)\.(\d+)\.(\d+)\.(\d+)", ua)
        if m:
            major, full = m.group(1), ".".join(m.groups())
            meta = {"brands": [{"brand": "Chromium", "version": major}, {"brand": "Google Chrome", "version": major}, {"brand": "Not A(Brand", "version": "99"}],
                    "fullVersionList": [{"brand": "Chromium", "version": full}, {"brand": "Google Chrome", "version": full}, {"brand": "Not A(Brand", "version": "99.0.0.0"}],
                    "platform": "Windows", "platformVersion": "15.0.0", "architecture": "x86", "model": "", "mobile": False, "bitness": "64", "wow64": False}
            await cdp.send("Emulation.setUserAgentOverride", {"userAgent": ua, "platform": "Win32", "userAgentMetadata": meta})
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        if settings.ENABLE_CAPTCHA_SOLVING:
            try:
                from app.scraper.solvers.captcha_manager import captcha_manager
                await captcha_manager.solve_page(page, timeout_seconds=15.0)
            except Exception as e:
                logger.debug(f"[browser_tools: {module}] CAPTCHA solving attempt error: {e}")
        html = await _poll(page.content, is_challenge)
        cookies = {c["name"]: c["value"] for c in await ctx.cookies()}
        return ToolResult(html, page.url, cookies)
    finally:
        await pw.stop()


async def _edge(url, proxy, is_challenge) -> ToolResult:
    """The user's own Microsoft Edge, headless, exactly as it ships: stock Playwright driving the installed browser, no patched driver, no injected scripts, no header or
    client-hint overrides, no solver. Some stores (mindfactory.de: Cloudflare's non-interactive check) serve a normal page to this and an interstitial to patched drivers."""
    from playwright.async_api import async_playwright
    pw = await async_playwright().start()
    try:
        launch = {"channel": "msedge", "headless": True}
        if proxy:
            launch["proxy"] = {"server": proxy}
        browser = await pw.chromium.launch(**launch)
        ctx = await browser.new_context(viewport={"width": 1366, "height": 800}, locale="en-US")
        page = await ctx.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        html = await _poll(page.content, is_challenge)
        cookies = {c["name"]: c["value"] for c in await ctx.cookies()}
        return ToolResult(html, page.url, cookies)
    finally:
        await pw.stop()


async def _patchright(url, proxy, is_challenge) -> ToolResult:
    return await _patchright_family("patchright", url, proxy, is_challenge)


async def _rebrowser(url, proxy, is_challenge) -> ToolResult:
    os.environ.setdefault("REBROWSER_PATCHES_RUNTIME_FIX_MODE", "addBinding")
    return await _patchright_family("rebrowser_playwright", url, proxy, is_challenge)


def _drission_sync(url, proxy, is_challenge) -> ToolResult:
    import time
    from DrissionPage import ChromiumOptions, ChromiumPage
    co = ChromiumOptions().set_browser_path(_chrome()).headless(True).set_argument("--window-size=1920,1080").auto_port()
    if proxy:
        co.set_proxy(proxy)
    page = ChromiumPage(co)
    try:
        page.get(url)
        html = ""
        for _ in range(_WAIT_ROUNDS):
            time.sleep(2.5)
            html = page.html
            if html and not is_challenge(html) and len(html) > 20000:
                break
        return ToolResult(html, page.url)
    finally:
        page.quit()


async def _drissionpage(url, proxy, is_challenge) -> ToolResult:
    return await asyncio.to_thread(_drission_sync, url, proxy, is_challenge)


async def _pydoll(url, proxy, is_challenge) -> ToolResult:
    from pydoll.browser.chromium import Chrome
    from pydoll.browser.options import ChromiumOptions
    opts = ChromiumOptions()
    opts.binary_location = _chrome()
    for arg in ("--headless=new", "--window-size=1920,1080", f"--user-data-dir={_profile('pydoll')}") + ((f"--proxy-server={proxy}",) if proxy else ()):
        opts.add_argument(arg)
    async with Chrome(options=opts) as browser:
        tab = await browser.start()
        await tab.go_to(url)
        return ToolResult(await _poll(tab.page_source, is_challenge), await tab.current_url)


async def _nodriver(url, proxy, is_challenge) -> ToolResult:
    import nodriver as uc
    args = ["--window-size=1920,1080"] + ([f"--proxy-server={proxy}"] if proxy else [])
    browser = await uc.start(headless=True, browser_executable_path=_chrome(), user_data_dir=_profile("nodriver"), browser_args=args)
    try:
        page = await browser.get(url)
        return ToolResult(await _poll(page.get_content, is_challenge), str(getattr(page, "url", "") or ""))
    finally:
        browser.stop()



async def _seleniumbase(url, proxy, is_challenge) -> ToolResult:
    from app.scraper.engines.seleniumbase_uc_engine import SeleniumBaseUCEngine
    engine = SeleniumBaseUCEngine(headless=True, proxy=proxy)
    res = await asyncio.to_thread(engine.fetch, url)
    return ToolResult(
        html=res.get("html", "") if isinstance(res, dict) else getattr(res, "html", ""),
        final_url=res.get("url", url) if isinstance(res, dict) else getattr(res, "url", url),
        cookies=res.get("cookies", {}) if isinstance(res, dict) else getattr(res, "cookies", {})
    )


async def _botright(url, proxy, is_challenge) -> ToolResult:
    from app.scraper.engines.botright_engine import BotrightEngine
    engine = BotrightEngine(headless=True, proxy=proxy)
    res = await engine.fetch(url)
    return ToolResult(
        html=res.get("html", "") if isinstance(res, dict) else getattr(res, "html", ""),
        final_url=res.get("url", url) if isinstance(res, dict) else getattr(res, "url", url),
        cookies=res.get("cookies", {}) if isinstance(res, dict) else getattr(res, "cookies", {})
    )


async def _antigravity_stealth(url, proxy, is_challenge) -> ToolResult:
    from app.scraper.unified_scraper import UnifiedScraper
    scraper = UnifiedScraper()
    page = await asyncio.to_thread(scraper.fetch, url, engine="auto", headless=True)
    return ToolResult(
        html=getattr(page, "content", "") or "",
        final_url=getattr(page, "url", url) or url,
        cookies={},
        status=getattr(page, "status", 200) or 200
    )


# ---- registry ---------------------------------------------------------------------------------------------------------------------------------
_REQUIRES = {
    "selenium_driverless": "selenium_driverless", "scout": "websockets", "botasaurus": "botasaurus_driver", "patchright": "patchright",
    "rebrowser": "rebrowser_playwright", "drissionpage": "DrissionPage", "pydoll": "pydoll", "nodriver": "nodriver", "edge": "playwright", "seleniumbase": "seleniumbase", "botright": "botright", "antigravity_stealth": "seleniumbase",
}
ADAPTERS: Dict[str, Callable[..., Awaitable[ToolResult]]] = {
    "selenium_driverless": _selenium_driverless, "scout": _scout, "botasaurus": _botasaurus, "patchright": _patchright,
    "rebrowser": _rebrowser, "drissionpage": _drissionpage, "pydoll": _pydoll, "nodriver": _nodriver, "edge": _edge, "seleniumbase": _seleniumbase, "botright": _botright, "antigravity_stealth": _antigravity_stealth,
}
from app.scraper import sidecar  # noqa: E402  (after ADAPTERS exists)

sidecar.register(ADAPTERS, _REQUIRES)

from app.scraper import binary_tools  # noqa: E402

ADAPTERS["moli"] = binary_tools.moli_fetch
_REQUIRES["moli"] = "binary"

# Engines the cascade already runs itself (their own layers); they appear in the ORDER so the operator can place them among the tools.
BUILTIN = frozenset({"camoufox", "zendriver", "playwright"})

_available_cache: Dict[str, bool] = {}


def is_available(name: str) -> bool:
    if name in BUILTIN:
        return True
    if name not in ADAPTERS:
        return False
    if name not in _available_cache:
        if _REQUIRES[name] == "sidecar":
            _available_cache[name] = sidecar.available(name)
            return _available_cache[name]
        if _REQUIRES[name] == "binary":
            _available_cache[name] = binary_tools.available(name)
            return _available_cache[name]
        try:
            __import__(_REQUIRES[name])
            ok = True
        except Exception:
            ok = False
        if ok and name != "scout" and name != "botasaurus" and not (browser_setup.real_chrome_executable() or browser_setup.chromium_executable()):
            ok = False   # every Chrome-driving tool needs a browser binary
        if name == "edge":
            ok = ok and browser_setup.edge_executable() is not None   # this tool drives Edge itself, whatever other browser is installed
        _available_cache[name] = ok
    return _available_cache[name]


def configured_order() -> List[str]:
    names = [n.strip() for n in (settings.BROWSER_TOOL_ORDER or DEFAULT_ORDER).split(",") if n.strip()]
    return [n for n in names if n in ADAPTERS or n in BUILTIN]


def ordered(domain: str, preferred: Optional[str] = None, vendor: Optional[str] = None) -> List[str]:
    """Tool names to try for ``domain``: the one that last worked there first, then the best known against the wall's vendor, then the configured order;
    unavailable tools are left out."""
    order = configured_order()
    for name in reversed(VENDOR_FIRST.get(vendor or "", [])):
        if name in order:
            order = [name] + [n for n in order if n != name]
    if preferred and preferred in order:
        order = [preferred] + [n for n in order if n != preferred]
    return [n for n in order if is_available(n)]


async def fetch(name: str, url: str, proxy: Optional[str], is_challenge, timeout: float = 100.0) -> ToolResult:
    """Run one registered tool. Raises on failure/timeout: the cascade logs it and moves to the next tool."""
    return await asyncio.wait_for(ADAPTERS[name](url, proxy, is_challenge), timeout)
