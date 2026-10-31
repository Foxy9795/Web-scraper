"""
backend/app/scraper/modules/free_proxy_pool.py — Automated Free Public Proxy Harvester & Health Gateway.

Harvests, health-checks, latency-benchmarks, and country-tags free public HTTP/SOCKS5 proxies
from reputable live public sources. Automatically persists verified proxies with TTL caching
and country-aware routing (e.g. US proxies for Walmart/Target/BestBuy).

Zero subscription cost.
"""

import asyncio
import json
import logging
import os
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx

logger = logging.getLogger("pricehound.scraper.free_proxy")

FREE_SOURCES_GENERAL = [
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=8000&country=all&ssl=all&anonymity=elite,anonymous",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/http.txt",
    "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
]

FREE_SOURCES_US = [
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=8000&country=US&ssl=all&anonymity=elite,anonymous",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
]

TEST_ENDPOINTS = [
    "https://api.ipify.org?format=json",
    "https://httpbin.org/ip",
    "https://icanhazip.com",
]


class FreeProxyPool:
    """
    Automated harvester and manager of verified public proxies with country routing and TTL cache.
    """

    @classmethod
    def _resolve_cache_path(cls) -> Path:
        cur = Path(__file__).resolve()
        for p in cur.parents:
            c1 = p / "data" / "free_proxies_cache.json"
            if c1.exists():
                return c1
            c2 = p / "backend" / "data" / "free_proxies_cache.json"
            if c2.exists():
                return c2
        # Default fallback
        for p in cur.parents:
            if (p / "backend").exists() or (p / "data").exists():
                target = (p / "backend" / "data" / "free_proxies_cache.json") if (p / "backend").exists() else (p / "data" / "free_proxies_cache.json")
                target.parent.mkdir(parents=True, exist_ok=True)
                return target
        return cur.parent / "free_proxies_cache.json"

    CACHE_FILE = None

    def __init__(self, max_pool_size: int = 40, cache_ttl_seconds: int = 1800):
        self.max_pool_size = max_pool_size
        self.cache_ttl = cache_ttl_seconds
        self._working_proxies: List[Dict[str, Any]] = []
        self._quarantined: Dict[str, float] = {}
        self._last_refresh: float = 0.0
        self._is_refreshing: bool = False
        self._load_cache()

    def _load_cache(self) -> None:
        try:
            cache_path = self._resolve_cache_path()
            if cache_path and cache_path.exists():
                with open(cache_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    now = time.time()
                    valid = [
                        p for p in data.get("proxies", [])
                        if now - p.get("verified_at", 0) < self.cache_ttl
                    ]
                    self._working_proxies = valid[:self.max_pool_size] if valid else data.get("proxies", [])[:10]
                    self._last_refresh = data.get("refreshed_at", 0.0)
                    if self._working_proxies:
                        logger.info(f"[FreeProxyPool] Loaded {len(self._working_proxies)} cached working proxies.")
        except Exception as e:
            logger.debug(f"[FreeProxyPool] Cache load error: {e}")

    def _save_cache(self) -> None:
        try:
            cache_path = self._resolve_cache_path()
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "refreshed_at": self._last_refresh,
                        "proxies": self._working_proxies,
                    },
                    f,
                    indent=2,
                )
        except Exception as e:
            logger.debug(f"[FreeProxyPool] Cache save error: {e}")

    @property
    def has_proxies(self) -> bool:
        now = time.time()
        return any(
            p["proxy"] not in self._quarantined or self._quarantined[p["proxy"]] < now
            for p in self._working_proxies
        )

    @property
    def pool_size(self) -> int:
        return len(self._working_proxies)

    async def fetch_raw_candidates(self, us_only: bool = False) -> Set[Tuple[str, str]]:
        """Harvests proxy strings from public endpoints, tagging with default country."""
        sources = FREE_SOURCES_US if us_only else (FREE_SOURCES_US + FREE_SOURCES_GENERAL)
        candidates: Set[Tuple[str, str]] = set()

        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            for src in sources:
                try:
                    default_country = "US" if "country=US" in src or "/US/" in src else "ANY"
                    resp = await client.get(src)
                    if resp.status_code == 200:
                        for line in resp.text.splitlines():
                            p = line.strip()
                            if ":" in p and not p.startswith("#"):
                                candidates.add((p, default_country))
                except Exception as e:
                    logger.debug(f"[FreeProxyPool] Source {src} fetch error: {e}")

        logger.info(f"[FreeProxyPool] Harvested {len(candidates)} raw proxy candidates")
        return candidates

    async def test_proxy(
        self, proxy_str: str, default_country: str = "US", timeout: float = 3.5
    ) -> Optional[Dict[str, Any]]:
        """Tests a proxy candidate for connectivity, latency, and perceived country."""
        proxy_url = f"http://{proxy_str}" if not proxy_str.startswith("http") and not proxy_str.startswith("socks5") else proxy_str
        t0 = time.time()

        for test_endpoint in TEST_ENDPOINTS:
            try:
                async with httpx.AsyncClient(proxy=proxy_url, timeout=timeout) as client:
                    resp = await client.get(test_endpoint)
                    if resp.status_code == 200:
                        latency_ms = int((time.time() - t0) * 1000)
                        return {
                            "proxy": proxy_url,
                            "latency_ms": latency_ms,
                            "country": default_country,
                            "verified_at": time.time(),
                        }
            except Exception:
                continue

        return None

    async def refresh_pool(
        self, sample_size: int = 35, concurrency: int = 15, us_priority: bool = True
    ) -> int:
        """Tests a sample of harvested candidates concurrently and retains the fastest."""
        if self._is_refreshing:
            return len(self._working_proxies)

        self._is_refreshing = True
        try:
            raw_candidates = list(await self.fetch_raw_candidates(us_only=us_priority))
            if not raw_candidates:
                return 0

            # Prioritize US-tagged candidates
            us_candidates = [c for c in raw_candidates if c[1] == "US"]
            other_candidates = [c for c in raw_candidates if c[1] != "US"]

            sampled = []
            if us_candidates:
                sampled.extend(random.sample(us_candidates, min(len(us_candidates), int(sample_size * 0.7))))
            remaining = sample_size - len(sampled)
            if remaining > 0 and other_candidates:
                sampled.extend(random.sample(other_candidates, min(len(other_candidates), remaining)))

            semaphore = asyncio.Semaphore(concurrency)

            async def _bounded_test(item):
                p_str, country = item
                async with semaphore:
                    return await self.test_proxy(p_str, default_country=country)

            results = await asyncio.gather(*[_bounded_test(item) for item in sampled])
            valid = [r for r in results if r is not None]

            # Merge with existing non-expired working proxies
            now = time.time()
            existing_valid = [
                p for p in self._working_proxies
                if now - p.get("verified_at", 0) < self.cache_ttl
                and not any(v["proxy"] == p["proxy"] for v in valid)
            ]
            all_valid = valid + existing_valid
            all_valid.sort(key=lambda x: x["latency_ms"])

            self._working_proxies = all_valid[:self.max_pool_size]
            self._last_refresh = time.time()
            self._save_cache()

            count = len(self._working_proxies)
            fastest = self._working_proxies[0]["latency_ms"] if count > 0 else 0
            logger.info(f"[FreeProxyPool] Refreshed: {count} active proxies (fastest: {fastest}ms)")
            return count

        finally:
            self._is_refreshing = False

    def get_proxy(self, target_country: Optional[str] = None) -> Optional[str]:
        """
        Returns a verified, non-quarantined proxy matching target_country if possible,
        or fastest available.
        """
        now = time.time()
        active = [
            p for p in self._working_proxies
            if p["proxy"] not in self._quarantined or self._quarantined[p["proxy"]] < now
        ]

        if not active:
            try:
                loop = asyncio.get_running_loop()
                if not self._is_refreshing:
                    loop.create_task(self.refresh_pool(sample_size=35, concurrency=15, us_priority=(target_country == "US")))
            except RuntimeError:
                pass
            return None

        if target_country:
            country_clean = target_country.upper().strip()
            matched = [p for p in active if p.get("country", "").upper() == country_clean]
            if matched:
                return random.choice(matched)["proxy"]

        # Default: weighted towards lower latency
        top_candidates = active[:max(3, len(active) // 2)]
        return random.choice(top_candidates)["proxy"]

    def report_failure(self, proxy_url: str, quarantine_seconds: float = 300.0) -> None:
        """Quarantines a failing proxy."""
        self._quarantined[proxy_url] = time.time() + quarantine_seconds
        logger.info(f"[FreeProxyPool] Quarantined {proxy_url} for {quarantine_seconds}s")

    def report_success(self, proxy_url: str) -> None:
        """Clears quarantine on success."""
        self._quarantined.pop(proxy_url, None)


# Global singleton instance
free_proxy_pool = FreeProxyPool()
