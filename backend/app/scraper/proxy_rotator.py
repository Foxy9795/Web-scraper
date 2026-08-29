import asyncio
import logging
import os
import random
import time
import urllib.request
from typing import Optional, List, Set
from dataclasses import dataclass
import httpx
from app.core.config import settings

logger = logging.getLogger("pricehound.proxy_rotator")

US_ONLY_DOMAINS: Set[str] = {
    "target.com",
}

PUBLIC_PROXY_SOURCES = [
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=3000&country=US&ssl=yes&anonymity=elite",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
    "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/http.txt"
]


@dataclass
class ProxyEntry:
    url: str
    country: str = "US"
    last_validated: float = 0.0
    is_alive: bool = True
    latency_ms: float = 0.0
    source: str = "custom"
    failure_count: int = 0
    quarantine_until: float = 0.0



class VettedProxyManager:
    """
    Intelligent Auto-Detecting Proxy Pool Manager for PriceHound Gen 5.
    1. Checks user-configured custom proxies in settings (PRICEHOUND_CUSTOM_PROXIES).
    2. Auto-detects system / OS network proxies (via urllib.request.getproxies() and env vars).
    3. Auto-discovers & validates fresh working proxies in background with zero configuration.
    """

    def __init__(self):
        self._pool: List[ProxyEntry] = []
        self._is_discovering: bool = False
        self._last_discovery_time: float = 0.0
        self._load_all_sources()

    def _load_all_sources(self):
        # 1. Custom settings
        self._load_configured_proxies()
        # 2. System / OS Environment proxies
        self._load_system_proxies()

    def _load_configured_proxies(self):
        raw = settings.CUSTOM_PROXIES.strip()
        if raw:
            for p in raw.split(","):
                p_clean = p.strip()
                if p_clean:
                    if not p_clean.startswith("http"):
                        p_clean = f"http://{p_clean}"
                    self._pool.append(ProxyEntry(url=p_clean, source="custom"))
            logger.info(f"[ProxyManager] Loaded {len(self._pool)} custom configured proxies.")

    def _load_system_proxies(self):
        try:
            sys_proxies = urllib.request.getproxies()
            for proto in ["https", "http"]:
                if proto in sys_proxies:
                    p_url = sys_proxies[proto]
                    if not p_url.startswith("http"):
                        p_url = f"http://{p_url}"
                    if not any(p.url == p_url for p in self._pool):
                        self._pool.append(ProxyEntry(url=p_url, source="system"))
                        logger.info(f"[ProxyManager] Auto-detected system proxy for {proto}: {p_url}")
        except Exception as e:
            logger.debug(f"[ProxyManager] System proxy detection error: {e}")

GEO_DOMAINS_MAP = {
    "UK": {"currys.co.uk", "argos.co.uk", "asda.com", "sainsburys.co.uk", "johnlewis.com", "boots.com", "very.co.uk", "amazon.co.uk"},
    "DE": {"mediamarkt.de", "otto.de", "saturn.de", "zalando.de", "cyberport.de", "alternate.de", "amazon.de"},
    "FR": {"fnac.com", "darty.com", "cdiscount.com", "boulanger.com", "amazon.fr"},
    "IN": {"croma.com", "reliancedigital.in", "tatacliq.com", "vijaysales.com", "flipkart.com", "myntra.com", "amazon.in"},
    "US": {"target.com", "walmart.com", "bestbuy.com", "homedepot.com", "lowes.com", "sephora.com", "ulta.com", "newegg.com", "microcenter.com", "bhphotovideo.com", "adorama.com", "gamestop.com", "costco.com", "samsclub.com", "direct.playstation.com", "footlocker.com", "amazon.com"}
}


def infer_target_country(domain: str) -> str:
    """Infers required proxy country from the domain."""
    clean_d = (domain or "").lower().removeprefix("www.").strip()
    if clean_d.endswith(".co.uk") or clean_d.endswith(".uk"):
        return "UK"
    if clean_d.endswith(".de"):
        return "DE"
    if clean_d.endswith(".fr"):
        return "FR"
    if clean_d.endswith(".in"):
        return "IN"
    if clean_d.endswith(".ca"):
        return "CA"
    if clean_d.endswith(".au"):
        return "AU"
    if clean_d.endswith(".jp"):
        return "JP"

    for c_code, domains in GEO_DOMAINS_MAP.items():
        if clean_d in domains:
            return c_code
    return "US"


class VettedProxyManager:
    """
    Intelligent Auto-Detecting & Geo-Aware Proxy Pool Manager for PriceHound Gen 5.
    1. Checks user-configured custom proxies in settings (PRICEHOUND_CUSTOM_PROXIES).
    2. Auto-detects system / OS network proxies (via urllib.request.getproxies() and env vars).
    3. Geo-routes requests to regional proxy pools matching the target country (UK, DE, US, IN).
    4. Auto-discovers & validates fresh working proxies in background with zero configuration.
    """

    def __init__(self):
        self._pool: List[ProxyEntry] = []
        self._is_discovering: bool = False
        self._last_discovery_time: float = 0.0
        self._load_all_sources()

    def _load_all_sources(self):
        # 1. Custom settings
        self._load_configured_proxies()
        # 2. System / OS Environment proxies
        self._load_system_proxies()

    def _load_configured_proxies(self):
        raw = settings.CUSTOM_PROXIES.strip()
        if raw:
            for p in raw.split(","):
                p_clean = p.strip()
                if p_clean:
                    country = "US"
                    if "-uk" in p_clean.lower() or "country-gb" in p_clean.lower():
                        country = "UK"
                    elif "-de" in p_clean.lower() or "country-de" in p_clean.lower():
                        country = "DE"
                    elif "-in" in p_clean.lower() or "country-in" in p_clean.lower():
                        country = "IN"
                    if not p_clean.startswith("http"):
                        p_clean = f"http://{p_clean}"
                    self._pool.append(ProxyEntry(url=p_clean, country=country, source="custom"))
            logger.info(f"[ProxyManager] Loaded {len(self._pool)} custom configured proxies.")

    def _load_system_proxies(self):
        try:
            sys_proxies = urllib.request.getproxies()
            for proto in ["https", "http"]:
                if proto in sys_proxies:
                    p_url = sys_proxies[proto]
                    if not p_url.startswith("http"):
                        p_url = f"http://{p_url}"
                    if not any(p.url == p_url for p in self._pool):
                        self._pool.append(ProxyEntry(url=p_url, country="US", source="system"))
                        logger.info(f"[ProxyManager] Auto-detected system proxy for {proto}: {p_url}")
        except Exception as e:
            logger.debug(f"[ProxyManager] System proxy detection error: {e}")

        # Also check standard env vars
        for ev in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy"]:
            val = os.getenv(ev, "").strip()
            if val and not any(p.url == val for p in self._pool):
                if not val.startswith("http"):
                    val = f"http://{val}"
                self._pool.append(ProxyEntry(url=val, country="US", source="env"))
                logger.info(f"[ProxyManager] Auto-detected env proxy from ${ev}: {val}")

    def requires_us_proxy(self, domain: str) -> bool:
        dom = (domain or "").lower().removeprefix("www.")
        return dom in US_ONLY_DOMAINS

    async def validate_proxy(self, proxy: ProxyEntry) -> bool:
        start = time.time()
        try:
            async with httpx.AsyncClient(proxy=proxy.url, timeout=4.0) as client:
                resp = await client.get("https://httpbin.org/ip")
                if resp.status_code == 200:
                    proxy.is_alive = True
                    proxy.latency_ms = (time.time() - start) * 1000
                    proxy.last_validated = time.time()
                    return True
        except Exception:
            pass

        proxy.is_alive = False
        return False

    async def discover_public_proxies(self):
        """Discovers and tests free public proxies asynchronously."""
        if self._is_discovering or (time.time() - self._last_discovery_time < 600):
            return

        self._is_discovering = True
        self._last_discovery_time = time.time()
        logger.info("[ProxyManager] Auto-discovering public proxy pool...")

        candidates: List[str] = []
        async with httpx.AsyncClient(timeout=6.0) as client:
            for src in PUBLIC_PROXY_SOURCES:
                try:
                    r = await client.get(src)
                    if r.status_code == 200:
                        lines = [line.strip() for line in r.text.splitlines() if line.strip() and ":" in line]
                        candidates.extend(lines[:30])
                except Exception:
                    pass

        if not candidates:
            self._is_discovering = False
            return

        random.shuffle(candidates)
        test_slice = candidates[:25]

        tasks = []
        for c in test_slice:
            p_url = f"http://{c}" if not c.startswith("http") else c
            if not any(p.url == p_url for p in self._pool):
                entry = ProxyEntry(url=p_url, country="US", source="auto_discovered")
                tasks.append(self._test_and_add(entry))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        alive_count = len([p for p in self._pool if p.is_alive])
        logger.info(f"[ProxyManager] Auto-discovery complete. Active pool: {alive_count} proxies.")
        self._is_discovering = False

    async def _test_and_add(self, entry: ProxyEntry):
        is_alive = await self.validate_proxy(entry)
        if is_alive:
            self._pool.append(entry)

    def record_proxy_failure(self, proxy_url: str) -> None:
        """
        Increments failure count and auto-quarantines proxy if failures exceed threshold.
        """
        for p in self._pool:
            if p.url == proxy_url:
                p.failure_count += 1
                if p.failure_count >= 3:
                    p.quarantine_until = time.time() + 900.0  # 15 min quarantine
                    logger.warning(f"[ProxyManager] Proxy {p.url} quarantined for 15m after {p.failure_count} failures.")
                break

    def record_proxy_success(self, proxy_url: str) -> None:
        """
        Resets failure count on successful scrape.
        """
        for p in self._pool:
            if p.url == proxy_url:
                p.failure_count = 0
                p.quarantine_until = 0.0
                break

    async def get_working_proxy(self, for_domain: Optional[str] = None) -> Optional[str]:
        """
        Returns a vetted, active proxy URL matched to the destination country (excluding quarantined nodes),
        or None if direct connection is preferred.
        """
        now = time.time()
        alive_proxies = [p for p in self._pool if p.is_alive and now >= p.quarantine_until]

        # If pool is empty, trigger background auto-discovery
        if not alive_proxies and not self._is_discovering:
            asyncio.create_task(self.discover_public_proxies())

        if not alive_proxies:
            return None

        target_country = infer_target_country(for_domain) if for_domain else "US"

        # 1. Match destination country
        matched = [p for p in alive_proxies if p.country == target_country]
        candidates = matched if matched else alive_proxies

        # 2. Prioritize custom / system / env proxies
        custom_alive = [p for p in candidates if p.source in ("custom", "system", "env")]
        final_pool = custom_alive if custom_alive else candidates

        chosen = random.choice(final_pool)

        # Re-validate if older than 5 minutes
        if time.time() - chosen.last_validated > 300:
            is_valid = await self.validate_proxy(chosen)
            if not is_valid:
                return await self.get_working_proxy(for_domain)

        return chosen.url


proxy_manager = VettedProxyManager()



