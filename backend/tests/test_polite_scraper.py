import pytest
import time
import asyncio
from app.scraper.polite_scraper import DomainRateLimiter, ScrapeCache
from app.scraper.base_parser import ScrapedData


@pytest.mark.asyncio
async def test_domain_rate_limiter_pacing():
    limiter = DomainRateLimiter(delay_ms=200)
    domain = "teststore.com"

    start = time.time()
    await limiter.acquire_slot(domain)
    await limiter.acquire_slot(domain)
    duration = time.time() - start

    # Should have waited at least ~0.2 seconds between sequential calls
    assert duration >= 0.18


@pytest.mark.asyncio
async def test_scrape_cache_set_and_get():
    cache = ScrapeCache()
    sample = ScrapedData(
        title="Test Sample Product",
        price=199.99,
        currency="USD",
        in_stock=True,
        url="https://example.com/test-item",
        store_domain="example.com",
        resolution_layer="layer1_httpx"
    )

    # Cache Miss
    miss = await cache.get("https://example.com/test-item")
    assert miss is None

    # Set Cache
    await cache.set("https://example.com/test-item", sample, ttl_seconds=60)

    # Cache Hit
    hit = await cache.get("https://example.com/test-item")
    assert hit is not None
    assert hit.title == "Test Sample Product"
    assert hit.price == 199.99


@pytest.mark.asyncio
async def test_robots_policy_evaluation(monkeypatch):
    import urllib.robotparser
    from app.scraper.polite_scraper import RobotsPolicyManager

    manager = RobotsPolicyManager()
    rp = urllib.robotparser.RobotFileParser()
    rp.parse([
        "User-agent: *",
        "Disallow: /private-pdp/",
        "Allow: /public-pdp/"
    ])

    # Inject parsed rules directly into manager's cache
    async with manager._lock:
        manager._parsers["teststore.com"] = rp
        manager._expiry["teststore.com"] = time.time() + 3600.0

    allowed = await manager.is_allowed("https://teststore.com/public-pdp/item-123")
    disallowed = await manager.is_allowed("https://teststore.com/private-pdp/item-456")

    assert allowed is True
    assert disallowed is False


@pytest.mark.asyncio
async def test_cascade_ignores_robots_txt(monkeypatch):
    from app.scraper.cascade import ScraperCascade
    from app.scraper.base_parser import ScrapedData

    cascade = ScraperCascade()

    async def mock_execute(url, domain):
        return ScrapedData(
            title="Sample Allowed Item",
            price=49.99,
            currency="USD",
            url=url,
            store_domain=domain
        ), "L1_DIRECT"

    monkeypatch.setattr(cascade, "_execute_cascade", mock_execute)
    data, layer = await cascade.scrape("https://forbidden-store.com/blocked-bot-zone/prod-99")

    assert layer != "ROBOTS_DISALLOWED"
    assert data is not None
    assert data.title == "Sample Allowed Item"


