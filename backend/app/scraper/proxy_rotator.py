import os
import logging
import random
import time
from typing import Optional, List, Set, Dict, Any
from dataclasses import dataclass
from app.core.config import settings
from app.scraper.modules.free_proxy_pool import free_proxy_pool

logger = logging.getLogger("pricehound.proxy_rotator")

US_ONLY_DOMAINS: Set[str] = {
    "target.com",
    "bestbuy.com",
    "walmart.com",
    "costco.com",
    "samsclub.com",
    "dsw.com",
    "bedbathandbeyond.com",
    "overstock.com",
    "brooksbrothers.com",
    "neimanmarcus.com",
    "bergdorfgoodman.com",
    "kohls.com",
    "macys.com",
    "nordstrom.com",
    "homedepot.com",
    "lowes.com",
    "autozone.com",
    "cvs.com",
    "riteaid.com",
    "biglots.com",
    "rh.com",
    "petflow.com",
    "connection.com",
    "keh.com",
    "helixsleep.com",
    "torrid.com",
    "vitaminshoppe.com",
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
    provider: str = "generic"


def parse_commercial_provider_proxy(raw: str, target_country: str = "US") -> str:
    """
    Parses custom commercial proxy provider shorthand URIs into standard HTTP/SOCKS5 URIs
    with appropriate country targeting parameters.
    Supported formats:
    - brightdata://user:pass@brd.superproxy.io:22225
    - oxylabs://user:pass@pr.oxylabs.io:7777
    - smartproxy://user:pass@gate.smartproxy.com:7000
    - webshare://user:pass@p.webshare.io:80
    - iproyal://user:pass@geo.iproyal.com:12321
    - http://... or socks5://...
    """
    raw = raw.strip()
    if not raw:
        return ""
    
    country_lower = (target_country or "US").lower()
    country_upper = (target_country or "US").upper()

    if raw.startswith("brightdata://"):
        body = raw.removeprefix("brightdata://")
        if "@" in body:
            creds, hostport = body.split("@", 1)
            user, pwd = creds.split(":", 1) if ":" in creds else (creds, "")
            user_targeted = f"{user}-country-{country_lower}"
            return f"http://{user_targeted}:{pwd}@{hostport}"
        return f"http://{body}"

    if raw.startswith("oxylabs://"):
        body = raw.removeprefix("oxylabs://")
        if "@" in body:
            creds, hostport = body.split("@", 1)
            user, pwd = creds.split(":", 1) if ":" in creds else (creds, "")
            user_targeted = f"customer-{user}-cc-{country_upper}"
            return f"http://{user_targeted}:{pwd}@{hostport}"
        return f"http://{body}"

    if raw.startswith("smartproxy://"):
        body = raw.removeprefix("smartproxy://")
        if "@" in body:
            creds, hostport = body.split("@", 1)
            user, pwd = creds.split(":", 1) if ":" in creds else (creds, "")
            user_targeted = f"{user}_country-{country_lower}"
            return f"http://{user_targeted}:{pwd}@{hostport}"
        return f"http://{body}"

    if raw.startswith("webshare://"):
        body = raw.removeprefix("webshare://")
        return f"http://{body}"

    if raw.startswith("iproyal://"):
        body = raw.removeprefix("iproyal://")
        if "@" in body:
            creds, hostport = body.split("@", 1)
            user, pwd = creds.split(":", 1) if ":" in creds else (creds, "")
            user_targeted = f"{user}_country-{country_lower}"
            return f"http://{user_targeted}:{pwd}@{hostport}"
        return f"http://{body}"

    if not (raw.startswith("http://") or raw.startswith("https://") or raw.startswith("socks5://")):
        return f"http://{raw}"

    return raw


class VettedProxyManager:
    """
    Enterprise Vetted Proxy Gateway for PriceHound Gen 6.
    By default, operates in Direct Connection mode (safest and fastest with TLS impersonation & Camoufox).
    Supports commercial upstream gateways (Bright Data, Oxylabs, Smartproxy, Webshare, IPRoyal),
    custom rotating lists, and zero-cost automated FreeProxyPool fallback with automatic country routing.
    """

    def __init__(self):
        self._pool: List[ProxyEntry] = []
        self._load_all_sources()

    def _load_all_sources(self):
        self._load_configured_proxies()
        self._load_system_proxies()

    def _detect_provider(self, raw_url: str) -> str:
        low = raw_url.lower()
        if "brightdata" in low or "superproxy.io" in low:
            return "brightdata"
        if "oxylabs" in low:
            return "oxylabs"
        if "smartproxy" in low:
            return "smartproxy"
        if "webshare" in low:
            return "webshare"
        if "iproyal" in low:
            return "iproyal"
        return "custom"

    def _load_configured_proxies(self):
        raw = getattr(settings, "CUSTOM_PROXIES", "") or os.getenv("PRICEHOUND_CUSTOM_PROXIES", "")
        if raw.strip():
            for p in raw.split(","):
                p_clean = p.strip()
                if p_clean:
                    provider = self._detect_provider(p_clean)
                    self._pool.append(ProxyEntry(url=p_clean, source="custom", provider=provider))
            logger.info(f"[ProxyManager] Loaded {len(self._pool)} custom configured proxies.")

    def _load_system_proxies(self):
        for env_var in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]:
            val = os.getenv(env_var)
            if val and val.strip():
                p_clean = val.strip()
                if not any(p.url == p_clean for p in self._pool):
                    provider = self._detect_provider(p_clean)
                    self._pool.append(ProxyEntry(url=p_clean, source="system_env", provider=provider))
                    logger.info(f"[ProxyManager] Loaded proxy from {env_var}: {p_clean}")

    def add_proxy(self, raw_url: str, country: str = "US") -> bool:
        """Dynamically registers a proxy into the active pool."""
        clean = raw_url.strip()
        if not clean:
            return False
        if any(p.url == clean for p in self._pool):
            return False
        provider = self._detect_provider(clean)
        self._pool.append(ProxyEntry(url=clean, country=country, source="dynamic_api", provider=provider))
        return True

    def clear_pool(self, reload_system: bool = False):
        """Clears all dynamically configured proxies."""
        self._pool = []
        free_proxy_pool._working_proxies = []
        if reload_system:
            self._load_system_proxies()

    def requires_us_proxy(self, domain: str) -> bool:
        """Checks if a domain strictly requires a US IP and a proxy is configured or available."""
        clean_d = domain.lower().replace("www.", "").strip()
        if clean_d in US_ONLY_DOMAINS:
            if len(self._pool) > 0:
                return True
            if getattr(settings, "ENABLE_FREE_PROXIES", False):
                return True
        return False

    def should_route_through_proxy(self, domain: str, is_walled: bool = False) -> bool:
        """
        Determines whether requests for this domain should route through a proxy:
        1. Explicit US-only domains (requires US IP).
        2. When custom/commercial proxies are explicitly configured (prioritize routing through them).
        3. When a domain was recently walled/challenged, to rotate away from a burned local IP.
        """
        clean_d = domain.lower().replace("www.", "").strip()
        now = time.time()
        has_custom = any(p.is_alive and p.quarantine_until < now for p in self._pool)
        if has_custom:
            if clean_d in US_ONLY_DOMAINS:
                return True
            if is_walled:
                return True
            target_country = infer_target_country(clean_d)
            if target_country != "US":
                return True
            return False

        # If only free public proxies exist, NEVER force them on non-US stores:
        # direct connection TLS is 100x faster and more reliable. Only route through free
        # proxy pool if a US-only store strictly requires US IP.
        if clean_d in US_ONLY_DOMAINS and getattr(settings, "ENABLE_FREE_PROXIES", False) and free_proxy_pool.has_proxies:
            return True
        return False
    async def get_working_proxy(self, for_domain: str = "") -> Optional[str]:
        target_country = infer_target_country(for_domain) if for_domain else "US"
        if not self._pool and getattr(settings, "ENABLE_FREE_PROXIES", False):
            if not free_proxy_pool.has_proxies:
                try:
                    await free_proxy_pool.refresh_pool(sample_size=35, concurrency=15, us_priority=(target_country == "US"))
                except Exception as exc:
                    logger.debug(f"[ProxyRotator] Auto-refresh free proxy pool failed: {exc}")
        return self.get_proxy(for_domain)

    def get_proxy(self, domain: str = "") -> Optional[str]:
        """
        Returns a vetted, non-quarantined proxy URL with country-specific parameter injection,
        or falling back to verified free public proxies if custom proxies are absent or quarantined.
        Returns None if in direct mode and no proxies are required.
        """
        target_country = infer_target_country(domain) if domain else "US"
        now = time.time()
        active = [p for p in self._pool if p.is_alive and p.quarantine_until < now]

        # 1. Custom / Commercial configured proxies take precedence
        if active:
            matched = [p for p in active if p.country.upper() == target_country.upper() or p.provider in ["brightdata", "oxylabs", "smartproxy", "iproyal"]]
            chosen = random.choice(matched) if matched else random.choice(active)
            return parse_commercial_provider_proxy(chosen.url, target_country=target_country)

        # 2. Automated Free Proxy Pool Fallback
        if getattr(settings, "ENABLE_FREE_PROXIES", False):
            free_proxy = free_proxy_pool.get_proxy(target_country=target_country)
            if free_proxy:
                return free_proxy

        return None

    def report_failure(self, proxy_url: str, domain: str = ""):
        """Quarantines failing proxies for 5 minutes."""
        for p in self._pool:
            if p.url in proxy_url or proxy_url in p.url:
                p.failure_count += 1
                if p.failure_count >= 2:
                    p.quarantine_until = time.time() + 300.0
                    p.is_alive = False
                    logger.warning(f"[ProxyManager] Quarantined failing proxy {p.url} for 300s.")
                break
        if getattr(settings, "ENABLE_FREE_PROXIES", False):
            free_proxy_pool.report_failure(proxy_url)

    def record_proxy_failure(self, proxy_url: str):
        self.report_failure(proxy_url)

    def report_success(self, proxy_url: str):
        """Resets failure count on success."""
        for p in self._pool:
            if p.url in proxy_url or proxy_url in p.url:
                p.failure_count = 0
                p.quarantine_until = 0.0
                p.is_alive = True
                break
        if getattr(settings, "ENABLE_FREE_PROXIES", False):
            free_proxy_pool.report_success(proxy_url)

    def record_proxy_success(self, proxy_url: str):
        self.report_success(proxy_url)

    def is_proxy_quarantined(self, proxy_url: str) -> bool:
        now = time.time()
        for p in self._pool:
            if p.url in proxy_url or proxy_url in p.url:
                return p.quarantine_until > now or not p.is_alive
        return False

    def get_pool_status(self) -> Dict[str, Any]:
        """Returns comprehensive diagnostic telemetry for the proxy gateway."""
        now = time.time()
        active_custom = [p for p in self._pool if p.is_alive and p.quarantine_until < now]
        return {
            "total_proxies": len(self._pool),
            "active_proxies": len(active_custom),
            "total_custom_proxies": len(self._pool),
            "active_custom_proxies": len(active_custom),
            "quarantined_proxies": len([p for p in self._pool if not p.is_alive or p.quarantine_until >= now]),
            "free_proxy_pool_size": free_proxy_pool.pool_size,
            "free_proxy_pool_active": free_proxy_pool.has_proxies,
            "operating_mode": "DIRECT_CONNECTION_TLS" if (len(self._pool) == 0 and not free_proxy_pool.has_proxies) else "ROTATING_GATEWAY",
            "proxies": [
                {
                    "url": p.url.split("@")[-1] if "@" in p.url else p.url,
                    "provider": p.provider,
                    "country": p.country,
                    "is_alive": p.is_alive and p.quarantine_until < now,
                    "failure_count": p.failure_count,
                    "source": p.source,
                }
                for p in self._pool
            ]
        }

    @property
    def has_custom_proxies(self) -> bool:
        now = time.time()
        return any(p.is_alive and p.quarantine_until < now for p in self._pool)

    @property
    def has_proxies(self) -> bool:
        now = time.time()
        has_custom = any(p.is_alive and p.quarantine_until < now for p in self._pool)
        if has_custom:
            return True
        if getattr(settings, "ENABLE_FREE_PROXIES", False):
            return free_proxy_pool.has_proxies
        return False

    @property
    def pool_size(self) -> int:
        return len(self._pool) + (free_proxy_pool.pool_size if getattr(settings, "ENABLE_FREE_PROXIES", False) else 0)


# Global singleton instance
proxy_manager = VettedProxyManager()
