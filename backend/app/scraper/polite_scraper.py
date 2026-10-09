import time
import json
import asyncio
import logging
from typing import Optional, Dict, Any
from dataclasses import asdict
from app.core.config import settings
from app.scraper.base_parser import ScrapedData, extract_domain
from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.polite_scraper")

try:
    import redis.asyncio as aioredis
except ImportError:
    aioredis = None


class DomainRateLimiter:
    """
    Per-domain asynchronous rate limiter and Scrapy-inspired AutoThrottle controller.
    Ensures outgoing requests respect baseline intervals and dynamically backs off
    when retailer servers exhibit latency spikes.
    """

    def __init__(self, delay_ms: Optional[int] = None):
        self.base_delay_seconds = (delay_ms or settings.DEFAULT_DOMAIN_DELAY_MS) / 1000.0
        self._domain_locks: Dict[str, asyncio.Lock] = {}
        self._last_request_time: Dict[str, float] = {}
        self._domain_latencies_ewma: Dict[str, float] = {}
        self._min_delay: Dict[str, float] = {}

    def set_min_delay(self, domain: str, seconds: float) -> None:
        """Raises the pacing floor for a domain (robots.txt Crawl-delay). Capped at 30 s so one odd file cannot stall a domain."""
        clean_d = domain.lower().removeprefix("www.").strip()
        if seconds and seconds > 0:
            self._min_delay[clean_d] = min(float(seconds), 30.0)

    def _get_lock(self, domain: str) -> asyncio.Lock:
        clean_d = domain.lower().removeprefix("www.").strip()
        if clean_d not in self._domain_locks:
            self._domain_locks[clean_d] = asyncio.Lock()
        return self._domain_locks[clean_d]

    def record_latency(self, domain: str, latency_seconds: float) -> None:
        """
        Updates the EWMA latency tracking for the domain (Scrapy AutoThrottle).
        """
        clean_d = domain.lower().removeprefix("www.").strip()
        prev = self._domain_latencies_ewma.get(clean_d, latency_seconds)
        # EWMA with alpha = 0.3
        self._domain_latencies_ewma[clean_d] = (prev * 0.7) + (latency_seconds * 0.3)

    def get_effective_delay(self, domain: str) -> float:
        """
        Calculates dynamic delay based on baseline delay and server response latency.
        """
        clean_d = domain.lower().removeprefix("www.").strip()
        ewma_lat = self._domain_latencies_ewma.get(clean_d, 0.5)
        # Dynamic multiplier if server takes > 1.5s to respond
        multiplier = 1.0 + max(0.0, (ewma_lat - 1.5) * 0.5)
        adaptive = min(self.base_delay_seconds * multiplier, 8.0)
        return max(adaptive, self._min_delay.get(clean_d, 0.0))

    async def acquire_slot(self, domain: str) -> None:
        clean_d = domain.lower().removeprefix("www.").strip()
        lock = self._get_lock(clean_d)
        async with lock:
            last = self._last_request_time.get(clean_d, 0.0)
            now = time.time()
            elapsed = now - last
            needed_delay = self.get_effective_delay(clean_d)
            if elapsed < needed_delay:
                sleep_dur = needed_delay - elapsed
                logger.debug(f"[AutoThrottle] Pacing {clean_d}: waiting {sleep_dur:.2f}s (EWMA latency: {self._domain_latencies_ewma.get(clean_d, 0):.2f}s)")
                await asyncio.sleep(sleep_dur)
            self._last_request_time[clean_d] = time.time()



class ScrapeCache:
    """
    Dual-layer Scrape Cache (Redis primary with in-memory TTL fallback).
    Prevents repeated scraping within CACHE_TTL_SECONDS.
    """

    def __init__(self):
        self.redis_client = None
        self._memory_cache: Dict[str, Dict[str, Any]] = {}
        self._init_redis()

    def _init_redis(self):
        if aioredis and settings.REDIS_URL:
            try:
                self.redis_client = aioredis.from_url(
                    settings.REDIS_URL,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_timeout=2.0
                )
            except Exception as e:
                logger.warning(f"Redis initialization deferred; using in-memory cache: {e}")
                self.redis_client = None

    async def get(self, url: str) -> Optional[ScrapedData]:
        # 1. Try Redis
        if self.redis_client:
            try:
                cached_json = await self.redis_client.get(f"scrape:{url}")
                if cached_json:
                    data_dict = json.loads(cached_json)
                    logger.debug(f"[Cache Hit - Redis] {url}")
                    return ScrapedData(**data_dict)
            except Exception:
                logger.debug("polite_scraper.get: ignored error", exc_info=True)

        # 2. Try In-Memory Fallback
        entry = self._memory_cache.get(url)
        if entry:
            if time.time() < entry["expires_at"]:
                logger.debug(f"[Cache Hit - Memory] {url}")
                return ScrapedData(**entry["data"])
            else:
                self._memory_cache.pop(url, None)

        return None

    async def set(self, url: str, data: ScrapedData, ttl_seconds: Optional[int] = None) -> None:
        ttl = ttl_seconds or settings.CACHE_TTL_SECONDS
        data_dict = asdict(data)

        # 1. Store in Redis
        if self.redis_client:
            try:
                await self.redis_client.setex(
                    f"scrape:{url}",
                    ttl,
                    json.dumps(data_dict)
                )
            except Exception:
                logger.debug("polite_scraper.set: ignored error", exc_info=True)

        # 2. Store in Memory Fallback
        self._memory_cache[url] = {
            "data": data_dict,
            "expires_at": time.time() + ttl
        }


# Singletons
rate_limiter = DomainRateLimiter()
scrape_cache = ScrapeCache()


# ─────────────────────────────────────────────────────────────────────────────
# Domain Circuit Breaker (Anti-Bot Failure Backoff)
# ─────────────────────────────────────────────────────────────────────────────

class CircuitState:
    CLOSED = "CLOSED"      # Normal operation
    OPEN = "OPEN"          # Failing repeatedly; requests rejected/cooled down
    HALF_OPEN = "HALF_OPEN"# Testing a single probe request after cooldown


class DomainCircuitBreaker:
    """
    Prevents hammering retailer stores when they repeatedly block or fail.
    Implements 3-state circuit breaker with exponential cooldown backoff.
    """

    def __init__(self, failure_threshold: int = 5, initial_cooldown_seconds: float = 300.0,
                 clock=time.time, probe_timeout: float = 120.0):
        self.failure_threshold = failure_threshold
        self.initial_cooldown_seconds = initial_cooldown_seconds
        self._clock = clock
        self.probe_timeout = probe_timeout
        self._probe_started: Dict[str, float] = {}
        self._success_counts: Dict[str, int] = {}
        self._states: Dict[str, str] = {}
        self._failure_counts: Dict[str, int] = {}
        self._cooldown_expiry: Dict[str, float] = {}
        self._cooldown_duration: Dict[str, float] = {}
        self._lock = asyncio.Lock()

    def get_state(self, domain: str) -> str:
        domain = domain.lower().removeprefix("www.").strip()
        state = self._states.get(domain, CircuitState.CLOSED)
        if state == CircuitState.OPEN:
            if self._clock() >= self._cooldown_expiry.get(domain, 0.0):
                self._states[domain] = CircuitState.HALF_OPEN
                return CircuitState.HALF_OPEN
        return state

    def can_request(self, domain: str) -> bool:
        """
        True if a request may go to this domain. CLOSED: yes. OPEN: no. HALF_OPEN: exactly ONE probe at a time (the old behaviour
        let every concurrent caller through after the cooldown, so a still-blocked domain was hit by a burst); a probe that never
        reports back is considered lost after `probe_timeout` seconds so the domain cannot stay half-open forever.
        """
        domain = domain.lower().removeprefix("www.").strip()
        state = self.get_state(domain)
        if state == CircuitState.CLOSED:
            return True
        if state == CircuitState.OPEN:
            return False
        started = self._probe_started.get(domain)
        if started is not None and self._clock() - started < self.probe_timeout:
            return False
        self._probe_started[domain] = self._clock()
        return True

    def record_success(self, domain: str) -> None:
        """Resets the circuit breaker upon a successful scrape."""
        domain = domain.lower().removeprefix("www.").strip()
        self._states[domain] = CircuitState.CLOSED
        self._failure_counts[domain] = 0
        self._cooldown_duration[domain] = self.initial_cooldown_seconds
        self._probe_started.pop(domain, None)
        self._success_counts[domain] = self._success_counts.get(domain, 0) + 1
        logger.debug(f"[Circuit Breaker] {domain} reset to CLOSED.")

    def record_failure(self, domain: str, reason: str = "blocked/error") -> None:
        """Records a failure. Trips circuit to OPEN if threshold exceeded."""
        domain = domain.lower().removeprefix("www.").strip()
        count = self._failure_counts.get(domain, 0) + 1
        self._failure_counts[domain] = count
        probe_failed = domain in self._probe_started
        self._probe_started.pop(domain, None)

        if count >= self.failure_threshold or probe_failed:
            # a failed half-open probe re-opens immediately (it does not get another `threshold` free failures)
            current_duration = self._cooldown_duration.get(domain, self.initial_cooldown_seconds)
            self._states[domain] = CircuitState.OPEN
            self._cooldown_expiry[domain] = self._clock() + current_duration
            # Exponential backoff for next trip (max 2 hours)
            self._cooldown_duration[domain] = min(current_duration * 2, 7200.0)
            logger.warning(
                f"[Circuit Breaker TRIPPED] Domain '{domain}' reached {count} consecutive failures ({reason}). "
                f"Cooling off for {current_duration:.0f}s until {time.strftime('%H:%M:%S', time.localtime(self._cooldown_expiry[domain]))}."
            )

    def get_status(self, domain: str) -> Dict[str, Any]:
        domain = domain.lower().removeprefix("www.").strip()
        return {
            "domain": domain,
            "state": self.get_state(domain),
            "failure_count": self._failure_counts.get(domain, 0),
            "success_count": self._success_counts.get(domain, 0),
            "cooldown_remaining_seconds": max(0.0, self._cooldown_expiry.get(domain, 0.0) - self._clock()) if self._states.get(domain) == CircuitState.OPEN else 0.0,
        }

    def get_metrics(self) -> Dict[str, Any]:
        """Returns live circuit breaker health telemetry for system observability."""
        open_domains = [d for d, s in self._states.items() if self.get_state(d) == CircuitState.OPEN]
        half_open_domains = [d for d, s in self._states.items() if self.get_state(d) == CircuitState.HALF_OPEN]
        return {
            "total_tracked_domains": len(self._states),
            "open_circuits_count": len(open_domains),
            "half_open_circuits_count": len(half_open_domains),
            "tripped_domains": open_domains,
            "failure_counts": dict(self._failure_counts)
        }


# ─────────────────────────────────────────────────────────────────────────────
# Robots.txt Politeness & Adherence Engine
# ─────────────────────────────────────────────────────────────────────────────

class RobotsPolicyManager:
    """
    Cached, asynchronous robots.txt evaluator.
    Ensures politeness adherence without adding synchronous latency.
    """

    def __init__(self, cache_ttl: float = 86400.0):
        self.cache_ttl = cache_ttl
        self._parsers: Dict[str, Any] = {}
        self._expiry: Dict[str, float] = {}
        self._lock = asyncio.Lock()

    def crawl_delay_for(self, url: str, user_agent: str = "*") -> Optional[float]:
        """Crawl-delay (seconds) from the cached robots.txt for this URL's domain, if one was fetched and states it."""
        import urllib.parse
        domain = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.").strip()
        rp = self._parsers.get(domain)
        if rp is None:
            return None
        try:
            delay = rp.crawl_delay(user_agent)
        except Exception:
            return None
        return float(delay) if delay else None

    async def is_allowed(self, url: str, user_agent: str = "*") -> bool:
        """Checks if the URL is allowed by the domain's robots.txt."""
        import urllib.robotparser
        import urllib.parse
        from curl_cffi.requests import AsyncSession

        parsed = urllib.parse.urlparse(url)
        domain = parsed.netloc.lower().removeprefix("www.").strip()
        if not domain:
            return True

        async with self._lock:
            # Check cached parser
            if domain in self._parsers and time.time() < self._expiry.get(domain, 0.0):
                rp = self._parsers[domain]
                return rp.can_fetch(user_agent, url)

        # Fetch and parse robots.txt asynchronously
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp = urllib.robotparser.RobotFileParser()
        try:
            async with AsyncSession(impersonate=CHROME_TARGET) as s:
                r = await s.get(robots_url, timeout=5)
                if r.status_code == 200 and r.text:
                    rp.parse(r.text.splitlines())
                else:
                    rp.allow_all = True
        except Exception:
            rp.allow_all = True

        async with self._lock:
            self._parsers[domain] = rp
            self._expiry[domain] = time.time() + self.cache_ttl

        allowed = rp.can_fetch(user_agent, url)
        if not allowed:
            logger.debug(f"[Robots.txt] Disallowed path: {url} for UA: {user_agent}")
        return allowed


# ─────────────────────────────────────────────────────────────────────────────
# Concurrency Scrape Locking (Anti-Race Engine)
# ─────────────────────────────────────────────────────────────────────────────

class ScrapeLockManager:
    """
    Prevents race conditions between concurrent UI triggers and background scheduler
    scraping the same product or URL at the exact same moment.
    """

    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = {}
        self._meta_lock = asyncio.Lock()

    async def get_lock(self, key: str) -> asyncio.Lock:
        async with self._meta_lock:
            if key not in self._locks:
                self._locks[key] = asyncio.Lock()
            return self._locks[key]


# Global Singletons
circuit_breaker = DomainCircuitBreaker()
robots_policy = RobotsPolicyManager()
scrape_lock_manager = ScrapeLockManager()

