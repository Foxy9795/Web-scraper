import os
import logging
import random
import time
from typing import Optional, List, Set, Dict
from dataclasses import dataclass
from app.core.config import settings

logger = logging.getLogger("pricehound.proxy_rotator")

US_ONLY_DOMAINS: Set[str] = {
    "target.com",
    "bestbuy.com",
    "walmart.com",
    "costco.com",
    "samsclub.com"
}

KNOWN_DOMAIN_COUNTRIES: Dict[str, str] = {
    "fnac.com": "FR",
    "croma.com": "IN",
    "reliancedigital.in": "IN",
    "flipkart.com": "IN",
    "tatacliq.com": "IN",
    "myntra.com": "IN",
    "currys.co.uk": "UK",
    "argos.co.uk": "UK",
    "mediamarkt.de": "DE",
}


def infer_target_country(domain: str) -> str:
    """Infers 2-letter country code from domain TLD or known store registry."""
    d = (domain or "").lower().removeprefix("www.").strip()
    if d in KNOWN_DOMAIN_COUNTRIES:
        return KNOWN_DOMAIN_COUNTRIES[d]
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["in", "co.in"]):
        return "IN"
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["uk", "co.uk"]):
        return "UK"
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["de"]):
        return "DE"
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["fr"]):
        return "FR"
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["ca"]):
        return "CA"
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["jp", "co.jp"]):
        return "JP"
    if any(d.endswith(tld) or f".{tld}." in d for tld in ["au", "com.au"]):
        return "AU"
    return "US"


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
    Vetted Proxy Manager for PriceHound Gen 6.
    By default, operates in Direct Connection mode (safest and fastest with TLS impersonation & Camoufox).
    If custom residential proxies or system proxy env vars are provided, manages rotation and quarantine.
    """

    def __init__(self):
        self._pool: List[ProxyEntry] = []
        self._load_all_sources()

    def _load_all_sources(self):
        self._load_configured_proxies()
        self._load_system_proxies()

    def _load_configured_proxies(self):
        raw = getattr(settings, "CUSTOM_PROXIES", "") or os.getenv("PRICEHOUND_CUSTOM_PROXIES", "")
        if raw.strip():
            for p in raw.split(","):
                p_clean = p.strip()
                if p_clean:
                    if not p_clean.startswith("http"):
                        p_clean = f"http://{p_clean}"
                    self._pool.append(ProxyEntry(url=p_clean, source="custom"))
            logger.info(f"[ProxyManager] Loaded {len(self._pool)} custom configured proxies.")

    def _load_system_proxies(self):
        for env_var in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]:
            val = os.getenv(env_var)
            if val and val.strip():
                p_clean = val.strip()
                if not any(p.url == p_clean for p in self._pool):
                    self._pool.append(ProxyEntry(url=p_clean, source="system_env"))
                    logger.info(f"[ProxyManager] Loaded proxy from {env_var}: {p_clean}")

    def requires_us_proxy(self, domain: str) -> bool:
        """Checks if a domain strictly requires a US IP and a proxy is configured."""
        clean_d = domain.lower().replace("www.", "").strip()
        return clean_d in US_ONLY_DOMAINS and len(self._pool) > 0

    async def get_working_proxy(self, for_domain: str = "") -> Optional[str]:
        return self.get_proxy(for_domain)

    def get_proxy(self, domain: str = "") -> Optional[str]:
        """
        Returns a vetted, non-quarantined proxy URL, or None if in direct mode.
        """
        now = time.time()
        active = [p for p in self._pool if p.is_alive and p.quarantine_until < now]
        if not active:
            return None

        chosen = random.choice(active)
        return chosen.url

    def report_failure(self, proxy_url: str, domain: str = ""):
        """Quarantines failing proxies for 5 minutes."""
        for p in self._pool:
            if p.url == proxy_url:
                p.failure_count += 1
                if p.failure_count >= 2:
                    p.quarantine_until = time.time() + 300.0
                    p.is_alive = False
                    logger.warning(f"[ProxyManager] Quarantined failing proxy {proxy_url} for 300s.")
                break

    def record_proxy_failure(self, proxy_url: str):
        self.report_failure(proxy_url)

    def report_success(self, proxy_url: str):
        """Resets failure count on success."""
        for p in self._pool:
            if p.url == proxy_url:
                p.failure_count = 0
                p.quarantine_until = 0.0
                p.is_alive = True
                break

    def record_proxy_success(self, proxy_url: str):
        self.report_success(proxy_url)

    def is_proxy_quarantined(self, proxy_url: str) -> bool:
        now = time.time()
        for p in self._pool:
            if p.url == proxy_url:
                return p.quarantine_until > now or not p.is_alive
        return False

    @property
    def pool_size(self) -> int:
        return len(self._pool)


# Global singleton instance
proxy_manager = VettedProxyManager()
