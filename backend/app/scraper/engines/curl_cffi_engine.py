"""
curl_cffi TLS Impersonation Engine
Bypasses Cloudflare, Akamai, and CloudFront TLS/HTTP2 fingerprints with raw HTTP speed.
10x-50x faster than launching a browser.
"""

from app.scraper.browser_identity import CHROME_TARGET
from typing import Optional, Dict, Any
import warnings
warnings.filterwarnings("ignore")

try:
    from curl_cffi import requests
except ImportError:
    requests = None


class CurlCffiEngine:
    def __init__(self, impersonate: str = CHROME_TARGET, timeout: int = 20):
        if requests is None:
            raise ImportError("curl_cffi is not installed. Run: pip install curl_cffi")
        self.impersonate = impersonate
        self.timeout = timeout

    def fetch(self, url: str, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Fetch a page or JSON API with genuine browser TLS fingerprint."""
        default_headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }
        if headers:
            default_headers.update(headers)

        resp = requests.get(
            url,
            impersonate=self.impersonate,
            headers=default_headers,
            timeout=self.timeout,
        )

        return {
            "engine": "curl_cffi",
            "title": "",
            "url": str(resp.url),
            "content": resp.text,
            "status": resp.status_code,
            "headers": dict(resp.headers),
        }


def scrape_with_curl_cffi(url: str, impersonate: str = CHROME_TARGET) -> Dict[str, Any]:
    """Convenience functional interface for curl_cffi."""
    engine = CurlCffiEngine(impersonate=impersonate)
    return engine.fetch(url)
