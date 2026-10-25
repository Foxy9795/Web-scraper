"""
engines/jina_reader_engine.py — Zero-Overhead HTTP Markdown Reader via Jina AI.
Prepend https://r.jina.ai/ to any URL to retrieve clean, formatted LLM Markdown
in 1-2 seconds with zero browser overhead or memory footprint.
"""

from app.scraper.browser_identity import CHROME_TARGET
import logging
from typing import Optional, Dict, Any
import httpx

try:
    from curl_cffi import requests as cffi_requests
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False

logger = logging.getLogger("scraper.engines.jina_reader")


class JinaReaderEngine:
    """
    High-speed web-to-markdown reader using Jina Reader API (r.jina.ai).
    """

    BASE_URL = "https://r.jina.ai"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    def fetch(
        self,
        url: str,
        timeout: float = 20.0,
        with_images_summary: bool = False,
        target_selector: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fetch clean Markdown for any URL via Jina Reader."""
        target_endpoint = f"{self.BASE_URL}/{url}"

        headers = {
            "Accept": "text/markdown",
            "X-Return-Format": "markdown",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
            if with_images_summary:
                headers["X-With-Generated-Alt"] = "true"
        if target_selector:
            headers["X-Target-Selector"] = target_selector

        try:
            if HAS_CURL_CFFI:
                resp = cffi_requests.get(target_endpoint, headers=headers, impersonate=CHROME_TARGET, timeout=timeout)
                content = resp.text
                status = resp.status_code
            else:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.get(target_endpoint, headers=headers)
                    content = resp.text
                    status = resp.status_code

            # Extract title if present in Jina's header preamble
            title = ""
            for line in content.splitlines()[:5]:
                if line.startswith("Title:"):
                    title = line.replace("Title:", "").strip()
                    break

            return {
                "engine": "jina_reader",
                "title": title,
                "url": url,
                "content": content,
                "markdown": content,
                "status": status,
                "screenshot": None,
            }
        except Exception as e:
            logger.error(f"[JinaReader] Fetch failed for {url}: {e}")
            raise


def scrape_with_jina(url: str, timeout: float = 20.0) -> Dict[str, Any]:
    """Convenience helper for Jina Reader."""
    engine = JinaReaderEngine()
    return engine.fetch(url, timeout=timeout)
