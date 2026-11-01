"""Phase 2 close-out: robots.txt, the dedupe cache, the circuit breaker, proxy health, AutoThrottle latency and strategy demotion are
now actually connected to the scrape path (they were implemented but unused)."""
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.scraper import cascade as cascade_module
from app.scraper import polite_scraper
from app.scraper.base_parser import ScrapedData
from app.scraper.cascade import FORCE_FRESH, ScraperCascade
from app.scraper.polite_scraper import CircuitState, DomainCircuitBreaker, DomainRateLimiter, RobotsPolicyManager, ScrapeCache
from app.scraper.session_manager import SessionManager

URL = "https://www.example-shop.com/p/linen-shirt-navy"
DOMAIN = "example-shop.com"


def _product(price=59.0, layer="L1_HTTPX"):
    d = ScrapedData(title="Linen Shirt Navy", price=price, currency="USD", resolution_layer=layer)
    return d


# ── circuit breaker ───────────────────────────────────────────────────────────────────────────────
def _breaker(**kw):
    now = [1000.0]
    return DomainCircuitBreaker(clock=lambda: now[0], **kw), now


def test_half_open_lets_exactly_one_probe_through():
    cb, now = _breaker(failure_threshold=2, initial_cooldown_seconds=10.0)
    cb.record_failure(DOMAIN); cb.record_failure(DOMAIN)
    assert cb.can_request(DOMAIN) is False
    now[0] += 11
    assert cb.can_request(DOMAIN) is True            # the probe
    assert cb.can_request(DOMAIN) is False           # concurrent callers wait (they used to burst through)
    cb.record_success(DOMAIN)
    assert cb.can_request(DOMAIN) is True and cb.get_state(DOMAIN) == CircuitState.CLOSED


def test_a_failed_probe_reopens_immediately_with_a_longer_cooldown():
    cb, now = _breaker(failure_threshold=3, initial_cooldown_seconds=10.0)
    for _ in range(3):
        cb.record_failure(DOMAIN)
    now[0] += 11
    assert cb.can_request(DOMAIN) is True
    cb.record_failure(DOMAIN)                         # probe failed: no new "threshold" free failures
    assert cb.get_state(DOMAIN) == CircuitState.OPEN
    now[0] += 11
    assert cb.can_request(DOMAIN) is False            # cooldown doubled to 20 s
    now[0] += 10
    assert cb.can_request(DOMAIN) is True


def test_a_lost_probe_does_not_wedge_the_domain():
    cb, now = _breaker(failure_threshold=1, initial_cooldown_seconds=10.0, probe_timeout=30.0)
    cb.record_failure(DOMAIN)
    now[0] += 11
    assert cb.can_request(DOMAIN) is True and cb.can_request(DOMAIN) is False
    now[0] += 31                                      # the probe never reported back
    assert cb.can_request(DOMAIN) is True


# ── robots.txt ────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_robots_disallow_stops_the_scrape_and_crawl_delay_becomes_the_pacing_floor(monkeypatch):
    c = ScraperCascade()
    execute = AsyncMock(return_value=(_product(), "L1_HTTPX"))
    monkeypatch.setattr(c, "_execute_cascade", execute)
    monkeypatch.setattr(settings, "ENFORCE_ROBOTS_TXT", True)
    monkeypatch.setattr(polite_scraper.robots_policy, "is_allowed", AsyncMock(return_value=False))
    data, layer = await c.scrape(URL)
    assert data is None and layer == "FAILED:ROBOTS_DISALLOWED" and execute.await_count == 0

    monkeypatch.setattr(polite_scraper.robots_policy, "is_allowed", AsyncMock(return_value=True))
    monkeypatch.setattr(polite_scraper.robots_policy, "crawl_delay_for", lambda url, ua="*": 7.0)
    data, _ = await c.scrape(URL)
    assert data is not None
    assert polite_scraper.rate_limiter.get_effective_delay(DOMAIN) >= 7.0


@pytest.mark.asyncio
async def test_robots_is_not_consulted_unless_enforced(monkeypatch):
    c = ScraperCascade()
    monkeypatch.setattr(c, "_execute_cascade", AsyncMock(return_value=(_product(), "L1_HTTPX")))
    guard = AsyncMock(return_value=False)
    monkeypatch.setattr(polite_scraper.robots_policy, "is_allowed", guard)
    assert settings.ENFORCE_ROBOTS_TXT is False
    data, _ = await c.scrape(URL)
    assert data is not None and guard.await_count == 0


@pytest.mark.asyncio
async def test_robots_fetch_problem_fails_open(monkeypatch):
    c = ScraperCascade()
    monkeypatch.setattr(c, "_execute_cascade", AsyncMock(return_value=(_product(), "L1_HTTPX")))
    monkeypatch.setattr(settings, "ENFORCE_ROBOTS_TXT", True)
    monkeypatch.setattr(polite_scraper.robots_policy, "is_allowed", AsyncMock(side_effect=RuntimeError("robots.txt unreachable")))
    data, _ = await c.scrape(URL)
    assert data is not None


def test_crawl_delay_is_read_from_the_cached_parser():
    import urllib.robotparser
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(["User-agent: *", "Crawl-delay: 4", "Disallow: /cart"])
    mgr = RobotsPolicyManager()
    mgr._parsers[DOMAIN] = rp
    assert mgr.crawl_delay_for(URL) == 4.0 and mgr.crawl_delay_for("https://unseen.example/x") is None
    assert rp.can_fetch("*", "https://www.example-shop.com/p/x") and not rp.can_fetch("*", "https://www.example-shop.com/cart")


def test_pacing_floor_is_capped_and_never_lowers_the_adaptive_delay():
    rl = DomainRateLimiter(delay_ms=1500)
    rl.set_min_delay("www.slow.example", 600)
    assert rl.get_effective_delay("slow.example") == 30.0
    rl.set_min_delay("fast.example", 0.1)
    assert rl.get_effective_delay("fast.example") == 1.5


# ── dedupe cache ──────────────────────────────────────────────────────────────────────────────────
def test_cache_ttl_setting_exists():
    """polite_scraper.ScrapeCache.set read settings.CACHE_TTL_SECONDS, which did not exist, so the cache could never store anything."""
    assert isinstance(settings.CACHE_TTL_SECONDS, int) and settings.CACHE_TTL_SECONDS > 0


@pytest.mark.asyncio
async def test_cache_roundtrips_a_scraped_result_including_new_fields():
    cache = ScrapeCache()
    cache.redis_client = None
    d = _product()
    d.in_stock_known = True
    d.price_corroboration = "agree"
    await cache.set(URL, d)
    got = await cache.get(URL)
    assert got.price == 59.0 and got.in_stock_known is True and got.price_corroboration == "agree" and got.stock_status == "in_stock"


@pytest.mark.asyncio
async def test_second_scrape_within_the_ttl_is_served_from_cache_and_fresh_bypasses_it(monkeypatch):
    c = ScraperCascade()
    execute = AsyncMock(side_effect=lambda url, domain: (_product(price=59.0 if execute.await_count == 1 else 49.0), "L1_HTTPX"))
    monkeypatch.setattr(c, "_execute_cascade", execute)
    polite_scraper.scrape_cache.redis_client = None

    first, _ = await c.scrape(URL)
    second, _ = await c.scrape(URL)
    assert first.price == second.price == 59.0 and execute.await_count == 1          # deduped

    token = FORCE_FRESH.set(True)                                                    # what the scheduler / rescrape button do
    try:
        fresh, _ = await c.scrape(URL)
    finally:
        FORCE_FRESH.reset(token)
    assert fresh.price == 49.0 and execute.await_count == 2


@pytest.mark.asyncio
async def test_cache_can_be_disabled_and_failures_are_never_cached(monkeypatch):
    c = ScraperCascade()
    execute = AsyncMock(return_value=(None, "FAILED"))
    monkeypatch.setattr(c, "_execute_cascade", execute)
    await c.scrape(URL); await c.scrape(URL)
    assert execute.await_count == 2                                                  # a failure is retried, not remembered
    monkeypatch.setattr(settings, "CACHE_TTL_SECONDS", 0)
    execute.return_value = (_product(), "L1_HTTPX")
    await c.scrape(URL); await c.scrape(URL)
    assert execute.await_count == 4                                                  # ttl 0 = no caching


def test_the_scheduler_and_rescrape_endpoint_bypass_the_cache():
    import inspect
    from app.api import products
    from app.services import scheduler
    assert "FORCE_FRESH.set(True)" in inspect.getsource(scheduler._check_single_product_unlocked)
    from app.services import rescrape
    assert "FORCE_FRESH.set(True)" in inspect.getsource(rescrape)


# ── breaker only counts blocks ────────────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_a_non_product_page_does_not_trip_the_breaker_but_a_block_does(monkeypatch):
    c = ScraperCascade()
    cb = polite_scraper.circuit_breaker
    monkeypatch.setattr(settings, "CACHE_TTL_SECONDS", 0)

    monkeypatch.setattr(c, "_execute_cascade", AsyncMock(return_value=(None, "FAILED")))             # reachable, just not a product
    for _ in range(8):
        await c.scrape(URL)
    assert cb.can_request(DOMAIN) is True and cb.get_status(DOMAIN)["failure_count"] == 0

    monkeypatch.setattr(c, "_execute_cascade", AsyncMock(return_value=(None, "FAILED:WAF_CHALLENGE_BLOCKED:403:cloudflare")))
    for _ in range(5):
        await c.scrape(URL)
    assert cb.get_state(DOMAIN) == CircuitState.OPEN


# ── proxy health, latency, strategy memory ────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_proxy_outcome_is_reported_and_l1_l2_use_the_geo_proxy(monkeypatch):
    c = ScraperCascade()
    reports = []
    monkeypatch.setattr(cascade_module.proxy_manager, "requires_us_proxy", lambda d: True)
    monkeypatch.setattr(cascade_module.proxy_manager, "get_working_proxy", AsyncMock(return_value="http://proxy.example:8080"))
    monkeypatch.setattr(cascade_module.proxy_manager, "report_success", lambda p: reports.append(("ok", p)))
    monkeypatch.setattr(cascade_module.proxy_manager, "report_failure", lambda p, d="": reports.append(("fail", p)))
    seen = {}

    async def l1(url, proxy):
        seen["l1_proxy"] = proxy
        return ("<html><body><h1>Linen Shirt Navy</h1><script type='application/ld+json'>" + json.dumps(
            {"@context": "https://schema.org", "@type": "Product", "name": "Linen Shirt Navy",
             "offers": {"@type": "Offer", "price": "59.00", "priceCurrency": "USD"}}) + "</script><p>" + "Soft breathable linen shirt. " * 250 + "</p></body></html>"), 200

    monkeypatch.setattr(c, "_layer_1_httpx", l1)
    monkeypatch.setattr(cascade_module, "HARD_ANTI_BOT_DOMAINS", set())
    from app.scraper.enterprise_api_resolvers import enterprise_api_resolvers
    monkeypatch.setattr(enterprise_api_resolvers, "try_resolve", AsyncMock(return_value=(None, "")))
    data, _ = await c._execute_cascade(URL, DOMAIN)
    assert data is not None and seen["l1_proxy"] == "http://proxy.example:8080" and reports == [("ok", "http://proxy.example:8080")]

    reports.clear()
    monkeypatch.setattr(c, "_layer_1_httpx", AsyncMock(return_value=(None, 403)))
    monkeypatch.setattr(c, "_layer_2_curl_cffi", AsyncMock(return_value=("", 403)))
    monkeypatch.setattr(cascade_module.settings, "ENABLE_BROWSER_FALLBACK", False)
    monkeypatch.setattr(cascade_module.settings, "MANAGED_SCRAPER_API_KEY", "")
    monkeypatch.setattr(cascade_module, "captcha_sidecar", SimpleNamespace(is_enabled=False))
    data, _ = await c._execute_cascade(URL, DOMAIN)
    assert data is None and reports == [("fail", "http://proxy.example:8080")]


def test_no_geo_proxy_means_no_proxy_reporting():
    assert cascade_module._PROXY_USED.get() is None


def test_latency_feeds_the_autothrottle():
    rl = DomainRateLimiter(delay_ms=1000)
    base = rl.get_effective_delay("slow.example")
    for _ in range(12):
        rl.record_latency("slow.example", 6.0)
    assert rl.get_effective_delay("slow.example") > base


@pytest.mark.asyncio
async def test_layer1_records_response_latency(monkeypatch):
    c = ScraperCascade()
    recorded = []
    monkeypatch.setattr(cascade_module.rate_limiter, "record_latency", lambda d, s: recorded.append((d, s)))

    class Resp:
        status_code, url, text, headers = 200, URL, "<html>" + "x" * 300 + "</html>", {}

    class Client:
        def __init__(self, *a, **k): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): return Resp()

    monkeypatch.setattr(cascade_module.httpx, "AsyncClient", Client)
    html, status = await c._layer_1_httpx_once(URL, None)
    assert status == 200 and html and recorded and recorded[0][0] == DOMAIN and recorded[0][1] >= 0


def test_a_repeatedly_failing_preferred_layer_is_forgotten_not_replaced_by_a_disabled_layer(tmp_path, monkeypatch):
    sm = SessionManager.__new__(SessionManager)
    sm._domain_strategies = {}
    sm._cookie_jars = {}
    sm._save_strategies = lambda: None
    sm.record_strategy_success(DOMAIN, "L2_CURL_CFFI", 400)
    assert sm.get_preferred_layer(DOMAIN) == "L2_CURL_CFFI"
    for _ in range(4):
        sm.record_strategy_failure(DOMAIN, "L2_CURL_CFFI")
    assert sm.get_preferred_layer(DOMAIN) is None                                     # was "L4_CAMOUFOX" (disabled by default)
    sm.record_strategy_success(DOMAIN, "L1_HTTPX", 300)
    assert sm._domain_strategies[DOMAIN]["failure_count"] == 0


@pytest.mark.asyncio
async def test_a_winning_non_preferred_layer_counts_as_a_failure_of_the_remembered_one(monkeypatch):
    c = ScraperCascade()
    failures = []
    monkeypatch.setattr(cascade_module.session_manager, "get_preferred_layer", lambda d: "L2_CURL_CFFI")
    monkeypatch.setattr(cascade_module.session_manager, "record_strategy_failure", lambda d, l: failures.append((d, l)))
    monkeypatch.setattr(c, "_execute_cascade_inner", AsyncMock(return_value=(_product(layer="L3_SEARCH_RESOLVER"), "L3_SEARCH_RESOLVER")))
    await c._execute_cascade(URL, DOMAIN)
    assert failures == [(DOMAIN, "L2_CURL_CFFI")]
    failures.clear()
    monkeypatch.setattr(c, "_execute_cascade_inner", AsyncMock(return_value=(_product(layer="L2_CURL_CFFI"), "L2_CURL_CFFI")))
    await c._execute_cascade(URL, DOMAIN)
    assert failures == []                                                              # the remembered layer won: no demotion


def test_duplicate_circuit_breaker_module_is_gone():
    import importlib
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.scraper.domain_circuit_breaker")
