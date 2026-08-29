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
