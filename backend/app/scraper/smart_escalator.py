import asyncio
import logging
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urlparse

from app.scraper.base_parser import ScrapedData, BaseStoreParser
from app.scraper.stores import get_parser_for_url
from app.scraper.response_classifier import ResponseClassifier, ResponseCategory, ClassificationResult
from app.scraper.browser_profiles import get_random_profile
from app.scraper.session_manager import session_manager
from app.scraper.api_replay import api_replay_engine
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
from app.scraper.camoufox_engine import CamoufoxScraperEngine

logger = logging.getLogger("pricehound.smart_escalator")


class SmartEscalationEngine:
    """
    Intelligent conditional escalation engine that dynamically routes requests
    based on response classification, avoiding brute-force fallback overhead.
    """

    @staticmethod
    async def execute_smart_scrape(url: str, parser: Optional[BaseStoreParser] = None) -> Tuple[Optional[ScrapedData], str, ClassificationResult]:
        if not url:
            dummy_res = ResponseClassifier.classify(404, "Invalid URL")
            return None, "FAILED", dummy_res

        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().removeprefix("www.").strip()
        active_parser = parser or get_parser_for_url(url)

        # 1. Step 1: Direct API Replay (Shopify .js, cached GraphQL/REST endpoints)
        try:
            api_data = await api_replay_engine.try_replay(url, domain)
            if api_data and api_data.price and api_data.price > 0:
                logger.info(f"[SmartEscalator: Direct API Replay SUCCESS] {domain} -> {api_data.title[:40]} (${api_data.price})")
                class_res = ResponseClassifier.classify(200, json_ld=True if hasattr(api_data, 'title') else False, url=url)
                return api_data, "L3_DIRECT_API_REPLAY", class_res
        except Exception as e:
            logger.debug(f"API replay attempt error: {e}")

        # 2. Step 2: Preferred Layer Memory Check
        preferred = session_manager.get_preferred_layer(domain)
        if preferred == "L5_CAMOUFOX":
            logger.info(f"[SmartEscalator] Domain {domain} requires browser rendering per history. Skipping directly to Camoufox...")
            data, layer, res = await SmartEscalationEngine._execute_browser_layer(url, domain, active_parser)
            if data:
                return data, layer, res

        # 3. Step 3: Fast TLS / HTTP Transport (`curl_cffi`)
        profile = get_random_profile()
        headers = profile.get_headers(referer=f"https://www.{domain}/")
        cookies = session_manager.get_cookies(domain)

        try:
            from curl_cffi.requests import AsyncSession
            async with AsyncSession(impersonate=profile.impersonate_target, cookies=cookies) as session:
                resp = await session.get(url, headers=headers, timeout=12)
                html = resp.text or ""
                classification = ResponseClassifier.classify(resp.status_code, html, dict(resp.headers), len(html), url)

                # Save any set cookies
                if resp.cookies:
                    session_manager.store_cookies(domain, dict(resp.cookies))

                # Decision Matrix based on Classification:
                if classification.category == ResponseCategory.VALID_PRODUCT_PAGE:
                    # Check Embedded Framework State Trees First
                    state_data = EmbeddedStateExtractor.extract(html, url, domain)
                    if state_data and state_data.price and state_data.price > 0:
                        session_manager.record_strategy_success(domain, "L2_CURL_CFFI")
                        return state_data, "L2_CURL_CFFI_STATE", classification

                    # Standard parser extraction
                    data = active_parser.parse(html, url)
                    if data and data.price and data.price > 0:
                        session_manager.record_strategy_success(domain, "L2_CURL_CFFI")
                        return data, "L2_CURL_CFFI", classification

                elif classification.category == ResponseCategory.PRODUCT_REMOVED:
                    logger.info(f"[SmartEscalator] Product {url} was removed / discontinued by retailer.")
                    return None, "PRODUCT_REMOVED", classification

                elif classification.category in (ResponseCategory.COOKIE_REQUIRED, ResponseCategory.GEO_BLOCK):
                    logger.info(f"[SmartEscalator] Cookie / Geo block detected for {domain}. Bootstrapping session...")
                    await session_manager.bootstrap_session(domain, profile)

                elif classification.category in (ResponseCategory.JS_SHELL, ResponseCategory.EMPTY_SHELL, ResponseCategory.CAPTCHA_CHALLENGE):
                    logger.info(f"[SmartEscalator] {classification.reason}. Escalating immediately to Camoufox Stealth...")
                    return await SmartEscalationEngine._execute_browser_layer(url, domain, active_parser)

        except Exception as e:
            logger.debug(f"[SmartEscalator TLS Fetch Error] {domain}: {e}")

        # 4. Step 4: Fallback to Browser Engine
        return await SmartEscalationEngine._execute_browser_layer(url, domain, active_parser)

    @staticmethod
    async def _execute_browser_layer(url: str, domain: str, active_parser: BaseStoreParser) -> Tuple[Optional[ScrapedData], str, ClassificationResult]:
        try:
            html, intercepted_data, net_calls = await CamoufoxScraperEngine.render_and_extract(url)

            # If network request interception captured product API data directly
            if intercepted_data and intercepted_data.price and intercepted_data.price > 0:
                session_manager.record_strategy_success(domain, "L5_CAMOUFOX")
                class_res = ResponseClassifier.classify(200, html or "", url=url)
                return intercepted_data, "L5_CAMOUFOX_INTERCEPTED_API", class_res

            # Otherwise parse hydrated HTML
            if html:
                classification = ResponseClassifier.classify(200, html, url=url)
                # Try state tree extractor on post-hydrated HTML
                state_data = EmbeddedStateExtractor.extract(html, url, domain)
                if state_data and state_data.price and state_data.price > 0:
                    session_manager.record_strategy_success(domain, "L5_CAMOUFOX")
                    return state_data, "L5_CAMOUFOX_HYDRATED_STATE", classification

                data = active_parser.parse(html, url)
                if data and data.price and data.price > 0:
                    session_manager.record_strategy_success(domain, "L5_CAMOUFOX")
                    return data, "L5_CAMOUFOX_HYDRATED_DOM", classification

        except Exception as e:
            logger.debug(f"[SmartEscalator Browser Layer Error] {domain}: {e}")

        dummy_fail = ResponseClassifier.classify(500, "All smart escalation layers exhausted")
        return None, "FAILED", dummy_fail


smart_escalator = SmartEscalationEngine()
