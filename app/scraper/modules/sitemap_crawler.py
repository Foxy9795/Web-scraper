"""
modules/sitemap_crawler.py — Deep Sitemap & Feed Discovery Engine.
Recursively inspects robots.txt, XML sitemaps, .xml.gz compressed archives,
and sitemap indexes to discover all product and content URLs on any domain.
"""

import gzip
import io
import re
import logging
import xml.etree.ElementTree as ET
from typing import List, Dict, Optional, Set, Generator
from urllib.parse import urljoin, urlparse
import httpx

try:
    from curl_cffi import requests as cffi_requests
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False

logger = logging.getLogger("scraper.modules.sitemap")


class SitemapCrawler:
    """
    High-speed recursive XML sitemap and feed extractor.
    """

    COMMON_PATHS = [
        "/sitemap.xml",
        "/sitemap_index.xml",
        "/sitemapindex.xml",
        "/sitemaps/sitemap.xml",
        "/sitemap-products.xml",
        "/sitemap_products_1.xml",
        "/sitemap-items.xml",
    ]

    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    def _fetch_bytes(self, url: str) -> Optional[bytes]:
        """Fetch raw bytes handling TLS and User-Agent."""
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/xml,application/xml,application/xhtml+xml,text/html;q=0.9,*/*;q=0.8",
        }
        try:
            if HAS_CURL_CFFI:
                resp = cffi_requests.get(url, headers=headers, impersonate="chrome124", timeout=self.timeout)
                if resp.status_code == 200:
                    return resp.content
            else:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.get(url, headers=headers)
                    if resp.status_code == 200:
                        return resp.content
        except Exception as e:
            logger.debug(f"[SitemapCrawler] Failed to fetch {url}: {e}")
        return None

    def discover_sitemap_urls_from_robots(self, base_url: str) -> List[str]:
        """Parses robots.txt for Sitemap: directives."""
        domain = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
        robots_url = urljoin(domain, "/robots.txt")
        raw = self._fetch_bytes(robots_url)
        sitemaps = []
        if raw:
            text = raw.decode("utf-8", errors="ignore")
            for line in text.splitlines():
                if line.strip().lower().startswith("sitemap:"):
                    sm = line.split(":", 1)[1].strip()
                    sitemaps.append(sm)
        return sitemaps

    def parse_sitemap(self, url_or_bytes, is_url: bool = True, max_depth: int = 3) -> Generator[Dict[str, str], None, None]:
        """
        Recursively yields URL entries from an XML sitemap or sitemap index.
        """
        if is_url:
            raw = self._fetch_bytes(url_or_bytes)
            if not raw:
                return
        else:
            raw = url_or_bytes

        # Check for gzip compression
        if raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.decompress(raw)
            except Exception as e:
                logger.debug(f"[SitemapCrawler] Gzip decompression failed: {e}")
                return

        try:
            # Strip XML namespaces for simplified XPath
            xml_text = raw.decode("utf-8", errors="ignore")
            xml_text = re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1)
            root = ET.fromstring(xml_text)
        except Exception as e:
            logger.debug(f"[SitemapCrawler] XML parse error: {e}")
            return

        tag = root.tag.lower()

        # Case 1: Sitemap Index (contains other sitemaps)
        if "sitemapindex" in tag and max_depth > 0:
            for sm in root.findall("sitemap"):
                loc_el = sm.find("loc")
                if loc_el is not None and loc_el.text:
                    child_url = loc_el.text.strip()
                    logger.info(f"[SitemapCrawler] Recursing into child sitemap: {child_url}")
                    yield from self.parse_sitemap(child_url, is_url=True, max_depth=max_depth - 1)

        # Case 2: URL Set (contains target web pages)
        elif "urlset" in tag:
            for url_el in root.findall("url"):
                loc_el = url_el.find("loc")
                if loc_el is not None and loc_el.text:
                    entry = {"loc": loc_el.text.strip()}
                    lastmod = url_el.find("lastmod")
                    if lastmod is not None and lastmod.text:
                        entry["lastmod"] = lastmod.text.strip()
                    changefreq = url_el.find("changefreq")
                    if changefreq is not None and changefreq.text:
                        entry["changefreq"] = changefreq.text.strip()
                    priority = url_el.find("priority")
                    if priority is not None and priority.text:
                        entry["priority"] = priority.text.strip()
                    yield entry

    def crawl_domain_urls(self, base_url: str, filter_regex: Optional[str] = None, limit: int = 1000) -> List[Dict[str, str]]:
        """
        Full automated domain discovery: finds sitemaps and collects all matching URLs.
        """
        domain = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
        sitemaps = self.discover_sitemap_urls_from_robots(domain)
        if not sitemaps:
            for p in self.COMMON_PATHS:
                test_sm = urljoin(domain, p)
                raw = self._fetch_bytes(test_sm)
                if raw and (b"<urlset" in raw or b"<sitemapindex" in raw):
                    sitemaps.append(test_sm)
                    break

        results = []
        seen = set()
        pattern = re.compile(filter_regex, re.I) if filter_regex else None

        for sm in sitemaps:
            for entry in self.parse_sitemap(sm):
                loc = entry["loc"]
                if loc not in seen:
                    seen.add(loc)
                    if pattern is None or pattern.search(loc):
                        results.append(entry)
                        if len(results) >= limit:
                            return results

        return results


sitemap_crawler = SitemapCrawler()
