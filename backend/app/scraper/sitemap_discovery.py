"""
Sitemap discovery with Ultimate Sitemap Parser (usp) over a Chrome-impersonating HTTP client.

usp finds a site's sitemaps (robots.txt, common names, nested indexes, gzip, RSS/Atom/plain-text/news formats) more completely than the hand-written reader,
but its default client is plain `requests`, which walled stores refuse. This module plugs our own client in: curl_cffi with the newest Chrome profile, every
URL checked against the SSRF guard first. It only DISCOVERS addresses; whether one is a product page is still decided by the callers' URL rules and by the
page-type and trust gates after the page is read.
"""
import logging
from typing import Dict, List, Optional

from curl_cffi import requests as curl_requests

from app.scraper.browser_identity import CHROME_TARGET
from app.services.image_resolver import is_safe_url_host

logger = logging.getLogger("pricehound.sitemap_discovery")

try:
    from usp.tree import sitemap_tree_for_homepage
    from usp.web_client.abstract_client import (
        AbstractWebClient, AbstractWebClientResponse, AbstractWebClientSuccessResponse, WebClientErrorResponse,
    )
    AVAILABLE = True
except Exception:   # usp is optional at runtime
    AVAILABLE = False
    AbstractWebClient = object   # type: ignore[assignment,misc]
    AbstractWebClientSuccessResponse = object   # type: ignore[assignment,misc]


class _Response(AbstractWebClientSuccessResponse):   # type: ignore[misc,valid-type]
    def __init__(self, resp, data: bytes):
        self._resp = resp
        self._data = data

    def status_code(self) -> int:
        return int(self._resp.status_code)

    def status_message(self) -> str:
        return str(getattr(self._resp, "reason", "") or "")

    def header(self, case_insensitive_name: str) -> Optional[str]:
        return self._resp.headers.get(case_insensitive_name)

    def raw_data(self) -> bytes:
        return self._data

    def url(self) -> str:
        return str(self._resp.url)


class ImpersonatingWebClient(AbstractWebClient):   # type: ignore[misc,valid-type]
    def __init__(self, timeout: float = 20.0):
        self._timeout = timeout
        self._max: Optional[int] = None
        self._session = curl_requests.Session(impersonate=CHROME_TARGET)

    def set_max_response_data_length(self, max_response_data_length: Optional[int]) -> None:
        self._max = max_response_data_length

    def get(self, url: str) -> "AbstractWebClientResponse":
        if not is_safe_url_host(url):
            return WebClientErrorResponse(message=f"refused: {url} does not resolve to a public host", retryable=False)
        try:
            from urllib.parse import urljoin
            target, resp = url, None
            for _hop in range(6):   # redirects by hand: a public sitemap address that 302s to a private one must not be fetched
                resp = self._session.get(target, timeout=self._timeout, allow_redirects=False)
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    target = urljoin(target, resp.headers["location"])
                    if not is_safe_url_host(target):
                        return WebClientErrorResponse(message=f"refused: redirect to {target} does not resolve to a public host", retryable=False)
                    continue
                break
            else:
                return WebClientErrorResponse(message="too many redirects", retryable=False)
        except Exception as exc:
            return WebClientErrorResponse(message=f"{type(exc).__name__}: {exc}", retryable=True)
        if resp.status_code >= 400:
            return WebClientErrorResponse(message=f"HTTP {resp.status_code}", retryable=resp.status_code in (429, 500, 502, 503, 504))
        data = resp.content
        if self._max is not None and len(data) > self._max:
            data = data[: self._max]
        return _Response(resp, data)


def sitemap_page_urls(homepage: str, limit: int = 2000) -> List[str]:
    """Every page address usp finds in the site's sitemaps (blocking: run it in a thread from async code). Empty when usp is missing or nothing was found."""
    if not AVAILABLE or not is_safe_url_host(homepage):
        return []
    try:
        tree = sitemap_tree_for_homepage(homepage, web_client=ImpersonatingWebClient())
    except Exception as exc:
        logger.debug("usp could not read the sitemaps of %s: %s", homepage, exc)
        return []
    urls: List[str] = []
    seen: Dict[str, bool] = {}
    for page in tree.all_pages():
        if page.url not in seen:
            seen[page.url] = True
            urls.append(page.url)
            if len(urls) >= limit:
                break
    return urls
