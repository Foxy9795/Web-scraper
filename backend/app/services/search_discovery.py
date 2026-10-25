"""Search-engine discovery helper (optional, OFF by default): given a product title or GTIN, ask a public search results page for candidate store URLs.

What it does and does not do:
  * Disabled unless `ENABLE_SEARCH_DISCOVERY=true`. Nothing is requested while it is off.
  * Ordinary HTTP client (httpx) with an honest User-Agent that names PriceHound. No browser, no TLS/browser impersonation, no proxies, no challenge handling:
    if the engine answers with anything but a results page, the helper returns nothing.
  * robots.txt of the search host is fetched and obeyed for the exact results URL. If robots.txt cannot be read (anything but 200/404), nothing is fetched.
    Major engines disallow their results pages for generic crawlers: then this helper correctly returns nothing, and a different, permitted results
    page can be set with `SEARCH_DISCOVERY_URL_TEMPLATE` (a URL containing `{q}`).
  * Rate limited: at least `SEARCH_DISCOVERY_MIN_INTERVAL_SECONDS` between two requests to the engine, process-wide, and at most 3 queries per call.
  * Results are only CANDIDATES. They carry no price and no stock. `cross_store_discovery` reads each candidate's own product page and runs the entity
    check (`is_exact_entity_match` + the disambiguator) before anything is stored; a candidate that fails is recorded as a rejected archive 'discovery' event
    with its reason. Candidates are tagged `discovered_via: "search_engine"`, which the event carries as `source`.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
from urllib import robotparser
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from bs4 import BeautifulSoup

logger = logging.getLogger("pricehound.search_discovery")

USER_AGENT = "PriceHound/1.0 (personal price tracker; https://localhost; polite, robots.txt obeyed)"
MAX_BYTES = 1_500_000
MAX_QUERIES = 3
MAX_CANDIDATES = 15
ROBOTS_TTL_SECONDS = 24 * 3600

# fetch(url) -> (status, text); replaceable in tests so no request is ever made there
Fetch = Callable[[str], Awaitable[Tuple[int, str]]]

_rate_lock = asyncio.Lock()
_last_request_at = 0.0
_robots_cache: Dict[str, Tuple[float, Optional[robotparser.RobotFileParser], bool]] = {}      # host -> (fetched at, parser, readable)


async def _http_fetch(url: str) -> Tuple[int, str]:
    import httpx
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}, timeout=10.0, follow_redirects=True) as client:
        async with client.stream("GET", url) as resp:
            body = b""
            async for chunk in resp.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    break
            return resp.status_code, body.decode(resp.encoding or "utf-8", errors="replace")


async def robots_allows(url: str, fetch: Fetch = _http_fetch, now: Optional[float] = None) -> bool:
    """True only when the host's robots.txt could be read (or is absent: 404/410) and does not disallow `url` for our user agent."""
    p = urlparse(url)
    host = f"{p.scheme}://{p.netloc}"
    t = time.monotonic() if now is None else now
    cached = _robots_cache.get(host)
    if cached is None or t - cached[0] > ROBOTS_TTL_SECONDS:
        parser: Optional[robotparser.RobotFileParser] = None
        readable = False
        try:
            status, text = await fetch(f"{host}/robots.txt")
            if status == 200:
                parser = robotparser.RobotFileParser()
                parser.parse(text.splitlines())
                readable = True
            elif status in (404, 410):
                readable = True            # no robots.txt: nothing is disallowed
        except Exception as exc:
            logger.debug("robots.txt for %s unreadable: %s", host, type(exc).__name__)
        cached = (t, parser, readable)
        _robots_cache[host] = cached
    _, parser, readable = cached
    if not readable:
        return False
    return True if parser is None else parser.can_fetch(USER_AGENT, url)


async def _paced_fetch(url: str, fetch: Fetch, min_interval: float, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> Tuple[int, str]:
    global _last_request_at
    async with _rate_lock:
        wait = _last_request_at + min_interval - time.monotonic()
        if wait > 0:
            await sleep(wait)
        try:
            return await fetch(url)
        finally:
            _last_request_at = time.monotonic()


def parse_results(html: str) -> List[Dict[str, str]]:
    """(title, url) pairs from a results page. Understands DuckDuckGo-style redirect links (`?uddg=<url>`) and plain absolute links inside result blocks."""
    soup = BeautifulSoup(html or "", "lxml")
    out: List[Dict[str, str]] = []
    anchors = soup.select("a.result__a, .result__title a, .result a[href], li.b_algo h2 a, div.g a[href]") or soup.select("a[href^='http']")
    for a in anchors:
        href = (a.get("href") or "").strip()
        if "uddg=" in href:
            vals = parse_qs(urlparse(href).query).get("uddg")
            href = unquote(vals[0]) if vals else href
        if href.startswith("//"):
            href = "https:" + href
        if not href.startswith(("http://", "https://")):
            continue
        out.append({"title": a.get_text(" ", strip=True), "url": href})
    return out


def build_queries(title: str, gtin: Optional[str] = None, brand: Optional[str] = None) -> List[str]:
    queries: List[str] = []
    digits = re.sub(r"\D", "", gtin or "")
    if len(digits) in (8, 12, 13, 14):
        queries.append(digits)
    t = re.sub(r"\s+", " ", title or "").strip()
    if t:
        queries.append(f"{t} buy")
    return queries[:MAX_QUERIES]


async def find_candidates(
    title: str, gtin: Optional[str] = None, brand: Optional[str] = None, *, fetch: Optional[Fetch] = None, enabled: Optional[bool] = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> List[Dict[str, Any]]:
    """Candidate store product pages for the product, in the shape `discover_cross_store_listings` absorbs (no price, no stock)."""
    from app.core.config import settings
    from app.services.store_registry import clean_canonical_product_url, extract_domain_from_url, find_store_by_domain, is_genuine_product_pdp_url
    if not (settings.ENABLE_SEARCH_DISCOVERY if enabled is None else enabled):
        return []
    template = settings.SEARCH_DISCOVERY_URL_TEMPLATE
    if "{q}" not in template:
        logger.warning("SEARCH_DISCOVERY_URL_TEMPLATE has no {q}: search discovery skipped")
        return []
    fetch = fetch or _http_fetch
    engine_host = urlparse(template).netloc.lower()
    candidates: Dict[str, Dict[str, Any]] = {}
    for q in build_queries(title, gtin, brand):
        url = template.replace("{q}", quote_plus(q))
        try:
            if not await robots_allows(url, fetch):
                logger.info("search discovery: robots.txt of %s does not allow %s (or could not be read); nothing fetched", engine_host, url)
                break
            status, html = await _paced_fetch(url, fetch, float(settings.SEARCH_DISCOVERY_MIN_INTERVAL_SECONDS), sleep)
        except Exception as exc:
            logger.info("search discovery: request failed (%s)", type(exc).__name__)
            break
        if status != 200 or not html:
            logger.info("search discovery: %s answered %s; stopping (no retry, no workaround)", engine_host, status)
            break
        for row in parse_results(html):
            raw = row["url"]
            dom = extract_domain_from_url(raw)
            if not dom or dom.endswith(engine_host) or engine_host.endswith(dom):
                continue
            store = find_store_by_domain(dom)
            if not store:
                continue
            clean = clean_canonical_product_url(raw)
            if not is_genuine_product_pdp_url(clean) or dom in {c["domain"] for c in candidates.values()}:
                continue
            candidates[clean] = {"title": row["title"], "url": clean, "domain": dom.lower(), "store_name": store.get("name") or dom, "price": None,
                                 "sku": "", "discovered_via": "search_engine", "search_query": q}
            if len(candidates) >= MAX_CANDIDATES:
                break
        if len(candidates) >= MAX_CANDIDATES:
            break
    return list(candidates.values())
