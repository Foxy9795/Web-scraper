import pytest
import asyncio
import time
from bs4 import BeautifulSoup
from app.scraper.browser_profile_storage import browser_profile_storage
from app.scraper.autoscaled_pool import autoscaled_pool
from app.scraper.polite_scraper import DomainRateLimiter
from app.scraper.proxy_rotator import VettedProxyManager, ProxyEntry
from app.scraper.adaptive_locator import adaptive_locator


def test_browser_profile_storage():
    profile_dir = browser_profile_storage.get_profile_dir("amazon.com")
    assert "amazon.com" in profile_dir
    assert browser_profile_storage.clear_profile("amazon.com") is True


@pytest.mark.asyncio
async def test_autoscaled_pool_concurrency():
    async with autoscaled_pool:
        assert autoscaled_pool._active_tasks >= 1
    assert autoscaled_pool._active_tasks == 0


def test_autothrottle_ewma_pacing():
    limiter = DomainRateLimiter(delay_ms=1000)
    # Baseline delay is 1.0s
    assert limiter.get_effective_delay("bestbuy.com") == 1.0
    
    # Simulate high server latency spike (4.0s)
    limiter.record_latency("bestbuy.com", 4.0)
    assert limiter.get_effective_delay("bestbuy.com") > 1.0


def test_proxy_quarantine_reputation():
    mgr = VettedProxyManager()
    entry = ProxyEntry(url="http://192.168.1.100:8080", is_alive=True)
    mgr._pool.append(entry)
    
    # 3 failures triggers quarantine
    mgr.record_proxy_failure(entry.url)
    mgr.record_proxy_failure(entry.url)
    mgr.record_proxy_failure(entry.url)
    
    assert entry.failure_count == 3
    assert entry.quarantine_until > time.time()
    
    # Success clears quarantine
    mgr.record_proxy_success(entry.url)
    assert entry.failure_count == 0
    assert entry.quarantine_until == 0.0


def test_semantic_markdown_fallback():
    html = """
    <html>
      <head><title>Obscure Shop</title></head>
      <body>
        <div class="custom-header">Navigation</div>
        <div class="product-wrapper-unusual">
          <h1>Super Precision Gaming Mouse G Pro</h1>
          <div class="random-price-box-9823">
            <span>Special Deal: $149.99</span>
            <span class="mrp">Regular: $199.99</span>
          </div>
        </div>
      </body>
    </html>
    """
    res = adaptive_locator.extract_product_data(html, "https://obscureshop.com/p/123", "obscureshop.com")
    assert res is not None
    assert "Super Precision Gaming Mouse" in res.title
    assert res.price == 149.99
    assert res.original_price == 199.99
