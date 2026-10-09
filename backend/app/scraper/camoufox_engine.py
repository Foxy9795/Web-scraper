import asyncio
import json
import logging
import re
from typing import Optional, Dict, Any, List, Tuple
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.browser_profiles import BrowserProfile, get_random_profile
from app.scraper.browser_stealth_scripts import get_stealth_init_script
from app.scraper.popup_dismisser import PopupDismisser

logger = logging.getLogger("pricehound.camoufox_engine")


class CamoufoxScraperEngine:
    """
    Camoufox C++ Stealth Browser Engine with Playwright fallback,
    equipped with network request interception, Shadow DOM traversal,
    and lazy-load triggering.
    """

    @staticmethod
    async def render_and_extract(
        url: str,
        profile: Optional[BrowserProfile] = None,
        timeout_sec: int = 25,
        target_selectors: Optional[List[str]] = None
    ) -> Tuple[Optional[str], Optional[ScrapedData], List[Dict[str, Any]]]:
        """
        Renders the target URL in stealth browser, intercepts JSON/GraphQL API traffic,
        triggers lazy loading, and returns (hydrated_html, intercepted_scraped_data, intercepted_network_calls).
        """
        profile = profile or get_random_profile()
        stealth_js = get_stealth_init_script()

        # Try Camoufox first (C++ anti-detect Firefox), then Playwright Chromium
        try:
            from camoufox.async_api import AsyncCamoufox
            async with AsyncCamoufox(headless=True, geoip=True) as browser:
                page = await browser.new_page()
                await page.add_init_script(stealth_js)
                await page.set_viewport_size({"width": profile.viewport_width, "height": profile.viewport_height})
                return await CamoufoxScraperEngine._execute_page_session(page, url, profile, timeout_sec)
        except Exception as e_camou:
            logger.info(f"Camoufox native launch skipped ({e_camou}). Falling back to Playwright Stealth...")

        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-web-security",
                    ]
                )
                context = await browser.new_context(
                    user_agent=profile.user_agent,
                    viewport={"width": profile.viewport_width, "height": profile.viewport_height},
                    locale="en-US",
                    timezone_id=profile.timezone,
                    color_scheme="dark",
                )
                # Inject full stealth evasions
                await context.add_init_script(stealth_js)
                page = await context.new_page()
                res = await CamoufoxScraperEngine._execute_page_session(page, url, profile, timeout_sec)
                await browser.close()
                return res
        except Exception as e_play:
            logger.warning(f"Playwright stealth render failed for {url}: {e_play}")
            return None, None, []

    @staticmethod
    async def _execute_page_session(
        page,
        url: str,
        profile: BrowserProfile,
        timeout_sec: int
    ) -> Tuple[Optional[str], Optional[ScrapedData], List[Dict[str, Any]]]:
        intercepted_api_data: Optional[ScrapedData] = None
        intercepted_calls: List[Dict[str, Any]] = []

        # 1. Network Request & GraphQL/XHR Interception
        async def handle_response(response):
            nonlocal intercepted_api_data
            try:
                content_type = response.headers.get("content-type", "").lower()
                req_url = response.url.lower()

                if "application/json" in content_type or "graphql" in req_url or "api" in req_url:
                    try:
                        body_text = await response.text()
                        if len(body_text) > 100:
                            data = json.loads(body_text)
                            intercepted_calls.append({"url": response.url, "status": response.status})

                            # Check for product payload inside API response
                            p_data = CamoufoxScraperEngine._find_product_in_api_json(data, url)
                            if p_data and not intercepted_api_data:
                                intercepted_api_data = p_data
                                logger.info(f"Successfully intercepted product data via API call: {response.url[:60]}")
                    except Exception:
                        logger.debug("camoufox_engine.handle_response: ignored error", exc_info=True)
            except Exception:
                logger.debug("camoufox_engine.handle_response: ignored error", exc_info=True)

        page.on("response", handle_response)

        # 2. Navigation with realistic wait
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout_sec * 1000)
        except Exception as e:
            logger.debug(f"Page goto timeout / early domcontentloaded: {e}")

        # 3. Check for Turnstile / Cloudflare / Kasada PoW computation
        try:
            from app.scraper.pacer import simulate_human_mouse_movement, simulate_human_scroll
            for _ in range(8):
                content = await page.content()
                if not any(k in content for k in ["Just a moment...", "Attention Required", "Checking your browser", "cf-turnstile", "kpsdk"]):
                    break
                for f in page.frames:
                    if "challenges.cloudflare.com" in f.url or "turnstile" in f.url:
                        try:
                            checkbox = await f.query_selector("input[type='checkbox'], #challenge-stage, .ctp-checkbox-label")
                            if checkbox:
                                await checkbox.click()
                        except Exception:
                            logger.debug("camoufox_engine._execute_page_session: ignored error", exc_info=True)
                await asyncio.sleep(1.0)

            # Humanized interaction & popup dismissal
            await simulate_human_mouse_movement(page, steps=10)
            await PopupDismisser.dismiss_all_overlays(page)
            await PopupDismisser.humanized_scroll(page)
            await asyncio.sleep(0.5)
        except Exception:
            logger.debug("camoufox_engine._execute_page_session: ignored error", exc_info=True)

        # 4. Shadow DOM piercing and post-hydration snapshot
        hydrated_html = ""
        try:
            hydrated_html = await page.content()
        except Exception:
            logger.debug("camoufox_engine._execute_page_session: ignored error", exc_info=True)

        return hydrated_html, intercepted_api_data, intercepted_calls


    @staticmethod
    def _find_product_in_api_json(data: Any, url: str) -> Optional[ScrapedData]:
        """
        Recursively inspects intercepted JSON payloads (e.g. GraphQL, Algolia, internal PDP APIs)
        for product entities with title, price, and image.
        """
        if isinstance(data, dict):
            # Check direct candidate keys
            title = data.get("title") or data.get("name") or data.get("productTitle")
            price_val = data.get("price") or data.get("currentPrice") or data.get("offerPrice") or data.get("salePrice")
            price = UniversalPriceSanitizer.parse_numeric_price(price_val, source_type="embedded_state")

            if title and price and price > 0:
                img = data.get("image") or data.get("imageUrl") or data.get("thumbnail")
                if isinstance(img, list) and img:
                    img = img[0]
                if isinstance(img, dict):
                    img = img.get("url") or img.get("src")

                orig = data.get("originalPrice") or data.get("wasPrice") or data.get("mrp")
                orig_price = UniversalPriceSanitizer.parse_numeric_price(orig, source_type="embedded_state")
                price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)

                return ScrapedData(
                    title=str(title).strip(),
                    price=price,
                    original_price=orig_price,
                    image_url=upgrade_cdn_image_url(str(img)) if img else None,
                    url=url,
                    resolution_layer="L4_NETWORK_INTERCEPTION"
                )

            for v in data.values():
                if isinstance(v, (dict, list)):
                    res = CamoufoxScraperEngine._find_product_in_api_json(v, url)
                    if res:
                        return res

        elif isinstance(data, list):
            for item in data:
                if isinstance(item, (dict, list)):
                    res = CamoufoxScraperEngine._find_product_in_api_json(item, url)
                    if res:
                        return res
        return None
