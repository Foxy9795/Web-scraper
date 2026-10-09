"""
managed_scraper_bridge.py — Enterprise Commercial Scraping Cloud Adapter.
Supports plug-and-play connections to ZenRows, Scrapfly, Bright Data, Oxylabs,
and ScraperAPI for optional enterprise-scale fallback when API keys are configured.
"""

import logging
import urllib.parse
from typing import Optional, Dict, Any, Tuple
import httpx


from app.core.config import settings

logger = logging.getLogger("pricehound.managed_scraper_bridge")


class ManagedScraperBridge:
    """
    Pluggable client for commercial anti-bot bypass APIs.
    """

    def __init__(self):
        self.api_key = settings.MANAGED_SCRAPER_API_KEY.strip()
        self.provider = (settings.MANAGED_SCRAPER_PROVIDER or "auto").lower().strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _build_request(self, target_url: str, render_js: bool = True) -> Tuple[str, str, Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
        """
        Builds the request (method, endpoint_url, json_data, headers) for the configured provider.
        """
        prov = self.provider
        key = self.api_key
        enc_url = urllib.parse.quote_plus(target_url)

        if prov in ["zenrows", "auto"]:
            endpoint = f"https://api.zenrows.com/v1/?apikey={key}&url={enc_url}&js_render={'true' if render_js else 'false'}&premium_proxy=true&antibot=true"
            return "GET", endpoint, None, None

        elif prov == "scrapfly":
            endpoint = f"https://api.scrapfly.io/scrape?key={key}&url={enc_url}&render_js={'true' if render_js else 'false'}&asp=true"
            return "GET", endpoint, None, None

        elif prov == "scraperapi":
            endpoint = f"http://api.scraperapi.com?api_key={key}&url={enc_url}&render={'true' if render_js else 'false'}"
            return "GET", endpoint, None, None

        elif prov == "oxylabs":
            endpoint = "https://realtime.oxylabs.io/v1/queries"
            payload = {
                "source": "universal",
                "url": target_url,
                "render": "html" if render_js else "none"
            }
            auth_header = {"Authorization": f"Basic {key}"} if ":" in key else {"X-Oxylabs-Key": key}
            return "POST", endpoint, payload, auth_header

        elif prov == "brightdata":
            # Bright Data Web Unlocker proxy or API
            endpoint = f"https://api.brightdata.com/zone/unlocker?url={enc_url}"
            headers = {"Authorization": f"Bearer {key}"}
            return "GET", endpoint, None, headers

        # Default fallback to ZenRows format
        endpoint = f"https://api.zenrows.com/v1/?apikey={key}&url={enc_url}&js_render=true&premium_proxy=true"
        return "GET", endpoint, None, None

    async def fetch_page(self, target_url: str, render_js: bool = True, timeout_seconds: float = 30.0) -> Optional[str]:
        """
        Executes request through the configured commercial scraping cloud API.
        """
        if not self.is_configured:
            return None

        method, endpoint, json_payload, headers = self._build_request(target_url, render_js)
        logger.info(f"[ManagedScraperBridge] Routing {target_url} via {self.provider.upper()} API...")

        try:
            async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True) as client:
                if method == "GET":
                    resp = await client.get(endpoint, headers=headers)
                else:
                    resp = await client.post(endpoint, json=json_payload, headers=headers)

                if resp.status_code == 200 and resp.text:
                    logger.info(f"[ManagedScraperBridge] Success via {self.provider.upper()} ({len(resp.text)} bytes)")
                    return resp.text
                else:
                    logger.warning(f"[ManagedScraperBridge] {self.provider.upper()} returned status {resp.status_code}")
                    return None
        except Exception as e:
            logger.warning(f"[ManagedScraperBridge] Error connecting to {self.provider.upper()}: {e}")
            return None


from typing import Tuple
managed_scraper = ManagedScraperBridge()
