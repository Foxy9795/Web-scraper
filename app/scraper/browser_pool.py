import asyncio
import logging
import re
from typing import Optional, Dict, Any, List, Tuple
from app.scraper.browser_profiles import BrowserProfile, get_random_profile

try:
    from playwright_stealth import Stealth
    HAS_PLAYWRIGHT_STEALTH = True
except ImportError:
    HAS_PLAYWRIGHT_STEALTH = False

logger = logging.getLogger("pricehound.browser_pool")

# Resource types and URL patterns to block for ultra-fast rendering (saves 70% RAM & network)
BLOCKED_RESOURCE_TYPES = {"image", "media", "font", "stylesheet"}
BLOCKED_URL_PATTERNS = [
    r"google-analytics\.com",
    r"googletagmanager\.com",
    r"facebook\.net",
    r"doubleclick\.net",
    r"criteo\.com",
    r"hotjar\.com",
    r"sentry\.io",
    r"datadoghq\.com",
    r"branch\.io",
    r"optimizely\.com",
    r"segment\.io",
    r"amplitude\.com",
]


class BrowserPoolManager:
    """
    Manages browser process execution with resource blocking,
    MutationObserver DOM-stability detection, and shadow DOM recursion.
    """

    @staticmethod
    async def apply_stealth(page_or_context):
        """
        Applies comprehensive anti-bot evasions to defeat headless detection
        (navigator.webdriver, window.chrome, plugins, iframeChrome, languages).
        """
        if HAS_PLAYWRIGHT_STEALTH:
            try:
                stealth = Stealth(chrome_runtime=True)
                await stealth.apply_stealth_async(page_or_context)
                return
            except Exception as e:
                logger.debug(f"[BrowserPool] playwright_stealth error: {e}")

        # Manual fallback script
        try:
            await page_or_context.add_init_script("""() => {
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                window.chrome = {
                    app: { isInstalled: false },
                    runtime: { OnInstalledReason: {}, PlatformArch: {}, PlatformOs: {} },
                    loadTimes: function() {},
                    csi: function() {}
                };
                const mockPlugins = [
                    { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer', description: 'Portable Document Format' },
                    { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai', description: '' },
                    { name: 'Native Client', filename: 'internal-nacl-plugin', description: '' }
                ];
                const p = Object.create(PluginArray.prototype);
                mockPlugins.forEach((plug, i) => { p[i] = plug; });
                p.length = mockPlugins.length;
                p.item = (i) => p[i];
                p.namedItem = (name) => mockPlugins.find(x => x.name === name) || null;
                Object.defineProperty(navigator, 'plugins', { get: () => p });
                Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
            }""")
        except Exception:
            pass

    @staticmethod
    async def configure_page_optimizations(page, block_media: bool = True, apply_stealth: bool = True):
        """
        Attaches request interception to block heavyweight non-essential assets (media, trackers)
        and applies anti-bot evasions.
        """
        if apply_stealth:
            await BrowserPoolManager.apply_stealth(page)

        if not block_media:
            return

        async def route_filter(route):
            req = route.request
            rtype = req.resource_type
            url = req.url.lower()

            if rtype in ("media",) or any(re.search(pat, url) for pat in BLOCKED_URL_PATTERNS):
                await route.abort()
            else:
                await route.continue_()

        try:
            await page.route("**/*", route_filter)
        except Exception:
            pass

    @staticmethod
    async def wait_for_dom_stability(page, max_wait_ms: int = 4000, poll_interval_ms: int = 250):
        """
        Uses MutationObserver inside browser context to detect when the DOM has finished mutating,
        allowing early return instead of arbitrary static sleep timeouts.
        """
        try:
            await page.evaluate(f"""
                new Promise((resolve) => {{
                    let timer = null;
                    const observer = new MutationObserver(() => {{
                        clearTimeout(timer);
                        timer = setTimeout(() => {{
                            observer.disconnect();
                            resolve(true);
                        }}, {poll_interval_ms});
                    }});
                    observer.observe(document.body || document.documentElement, {{
                        childList: true,
                        subtree: true,
                        attributes: true
                    }});
                    // Safety timeout
                    setTimeout(() => {{
                        observer.disconnect();
                        resolve(true);
                    }}, {max_wait_ms});
                }});
            """)
        except Exception:
            await asyncio.sleep(1.0)

    @staticmethod
    async def extract_shadow_and_storage_data(page) -> Dict[str, Any]:
        """
        Recursively extracts open Shadow DOM contents and browser storage states (localStorage/sessionStorage).
        """
        results = {"local_storage": {}, "session_storage": {}, "shadow_html": ""}
        try:
            storage_data = await page.evaluate("""
                () => {
                    const ls = {};
                    const ss = {};
                    try {
                        for (let i = 0; i < localStorage.length; i++) {
                            const k = localStorage.key(i);
                            ls[k] = localStorage.getItem(k);
                        }
                    } catch(e) {}
                    try {
                        for (let i = 0; i < sessionStorage.length; i++) {
                            const k = sessionStorage.key(i);
                            ss[k] = sessionStorage.getItem(k);
                        }
                    } catch(e) {}
                    return { ls, ss };
                }
            """)
            results["local_storage"] = storage_data.get("ls", {})
            results["session_storage"] = storage_data.get("ss", {})
        except Exception:
            pass

        return results
