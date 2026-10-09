import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from bs4 import BeautifulSoup
from app.scraper.proxy_rotator import parse_commercial_provider_proxy, proxy_manager
from app.scraper.content_normalizer import content_normalizer
from app.scraper.base_parser import ScrapedData


def test_commercial_proxy_parsing():
    # 1. Bright Data
    bd = parse_commercial_provider_proxy("brightdata://user123:pass456@brd.superproxy.io:22225", target_country="US")
    assert "user123-country-us:pass456@brd.superproxy.io:22225" in bd

    # 2. Oxylabs
    oxy = parse_commercial_provider_proxy("oxylabs://user123:pass456@pr.oxylabs.io:7777", target_country="IN")
    assert "customer-user123-cc-IN:pass456@pr.oxylabs.io:7777" in oxy

    # 3. Smartproxy
    sp = parse_commercial_provider_proxy("smartproxy://user123:pass456@gate.smartproxy.com:7000", target_country="UK")
    assert "user123_country-uk:pass456@gate.smartproxy.com:7000" in sp

    # 4. Standard proxy
    std = parse_commercial_provider_proxy("http://192.168.1.1:8080", target_country="US")
    assert std == "http://192.168.1.1:8080"


def test_proxy_pool_management():
    proxy_manager.clear_pool()
    assert proxy_manager.pool_size == 0

    added = proxy_manager.add_proxy("http://proxy1.example.com:8080", country="US")
    assert added is True
    assert proxy_manager.pool_size == 1

    status = proxy_manager.get_pool_status()
    assert status["total_proxies"] == 1
    assert status["operating_mode"] == "ROTATING_GATEWAY"

    proxy_manager.clear_pool()
    assert proxy_manager.pool_size == 0


def test_content_normalizer_specs_and_markdown():
    sample_html = """
    <html>
      <body>
        <div class="product-title"><h1>Corsair Vengeance RGB Pro 32GB</h1></div>
        <div id="feature-bullets">
          <ul>
            <li>High performance DDR4 memory</li>
            <li>Dynamic multi-zone RGB lighting</li>
          </ul>
        </div>
        <table>
          <tr><th>Memory Type</th><td>DDR4</td></tr>
          <tr><th>Capacity</th><td>32 GB (2x16GB)</td></tr>
          <tr><th>Speed</th><td>3600 MHz</td></tr>
        </table>
        <div id="productDescription">
          <p>Corsair Vengeance RGB PRO Series DDR4 overclocked memory lights up your PC with dynamic RGB lighting.</p>
        </div>
        <div id="image-gallery">
          <img src="https://m.media-amazon.com/images/I/41sample._AC_US40_.jpg" data-old-hires="https://m.media-amazon.com/images/I/41sample.jpg" />
        </div>
      </body>
    </html>
    """
    normalized = content_normalizer.normalize_html_content(
        html=sample_html,
        title="Corsair Vengeance RGB Pro 32GB",
        price=149.99,
        currency="USD",
        in_stock=True,
        primary_image="https://m.media-amazon.com/images/I/41sample.jpg"
    )

    assert normalized["title"] == "Corsair Vengeance RGB Pro 32GB"
    assert normalized["price"] == 149.99
    assert normalized["in_stock"] is True
    assert normalized["specs"]["Memory Type"] == "DDR4"
    assert normalized["specs"]["Capacity"] == "32 GB (2x16GB)"
    assert normalized["specs"]["Speed"] == "3600 MHz"
    assert len(normalized["images"]) >= 1
    assert "# Corsair Vengeance RGB Pro 32GB" in normalized["markdown"]
    assert "High performance DDR4 memory" in normalized["markdown"]
    assert "Technical Specifications" in normalized["markdown"]


@pytest.mark.asyncio
async def test_scraper_gateway_endpoints(client):
    mock_scraped = ScrapedData(
        title="Test RAM 32GB",
        price=129.99,
        original_price=159.99,
        currency="USD",
        in_stock=True,
        store_domain="bestbuy.com",
        image_url="https://images.bestbuy.com/sample.jpg",
        rating=4.8,
        review_count=250,
        resolution_layer="L2_TLS_CURL_CFFI",
        winning_selector="JSON_LD"
    )

    with patch("app.scraper.cascade.ScraperCascade.scrape", new_callable=AsyncMock) as mock_scrape:
        # The real contract of ScraperCascade.scrape() is a (ScrapedData | None, layer_name) tuple.
        mock_scrape.return_value = (mock_scraped, "L2_TLS_CURL_CFFI")

        # 1. Test /extract
        resp = await client.post("/api/v1/scraper/extract", json={
            "url": "https://www.bestbuy.com/site/sample/12345.p",
            "target_currency": "USD",
            "include_markdown": True,
            "include_specs": True,
            "include_gallery": True
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["title"] == "Test RAM 32GB"
        assert data["price"] == 129.99
        assert data["provenance"]["resolution_layer"] == "L2_TLS_CURL_CFFI"

        # 2. Test /batch
        batch_resp = await client.post("/api/v1/scraper/batch", json={
            "urls": ["https://www.bestbuy.com/site/sample/1.p", "https://www.walmart.com/ip/2"],
            "concurrency": 2,
            "target_currency": "USD"
        })
        assert batch_resp.status_code == 200
        batch_data = batch_resp.json()
        assert batch_data["total_requested"] == 2
        assert batch_data["successful_count"] == 2
        assert len(batch_data["results"]) == 2

        # 3. Test /test playground
        test_resp = await client.post("/api/v1/scraper/test", json={
            "url": "https://www.bestbuy.com/site/sample/12345.p",
            "target_currency": "USD"
        })
        assert test_resp.status_code == 200
        test_data = test_resp.json()
        assert test_data["result_found"] is True
        assert test_data["scraped_data"]["price"] == 129.99

        # 4. Test /proxies status
        proxies_resp = await client.get("/api/v1/scraper/proxies")
        assert proxies_resp.status_code == 200
        assert "total_proxies" in proxies_resp.json()
