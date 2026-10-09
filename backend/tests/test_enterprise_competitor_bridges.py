import pytest
from app.core.config import settings
from app.scraper.managed_scraper_bridge import ManagedScraperBridge
from app.scraper.session_manager import SessionManager


def test_managed_scraper_bridge_providers():
    bridge = ManagedScraperBridge()
    bridge.api_key = "test_api_key_12345"
    assert bridge.is_configured is True

    # 1. ZenRows
    bridge.provider = "zenrows"
    method, endpoint, json_payload, headers = bridge._build_request("https://www.nike.com/product/123")
    assert method == "GET"
    assert "api.zenrows.com" in endpoint
    assert "apikey=test_api_key_12345" in endpoint
    assert "antibot=true" in endpoint

    # 2. Scrapfly
    bridge.provider = "scrapfly"
    method, endpoint, json_payload, headers = bridge._build_request("https://www.nike.com/product/123")
    assert method == "GET"
    assert "api.scrapfly.io" in endpoint
    assert "key=test_api_key_12345" in endpoint
    assert "asp=true" in endpoint

    # 3. ScraperAPI
    bridge.provider = "scraperapi"
    method, endpoint, json_payload, headers = bridge._build_request("https://www.nike.com/product/123")
    assert method == "GET"
    assert "api.scraperapi.com" in endpoint
    assert "api_key=test_api_key_12345" in endpoint

    # 4. Oxylabs
    bridge.provider = "oxylabs"
    method, endpoint, json_payload, headers = bridge._build_request("https://www.nike.com/product/123")
    assert method == "POST"
    assert "realtime.oxylabs.io" in endpoint
    assert json_payload["url"] == "https://www.nike.com/product/123"

    # 5. Bright Data
    bridge.provider = "brightdata"
    method, endpoint, json_payload, headers = bridge._build_request("https://www.nike.com/product/123")
    assert method == "GET"
    assert "api.brightdata.com" in endpoint
    assert headers["Authorization"] == "Bearer test_api_key_12345"


def test_hybrid_session_cookie_sync():
    sm = SessionManager()
    domain = "nike.com"
    harvested = {"cf_clearance": "abc123token", "_abck": "xyz987token"}
    sm.store_cookies(domain, harvested)
    
    retrieved = sm.get_cookies(domain)
    assert retrieved.get("cf_clearance") == "abc123token"
    assert retrieved.get("_abck") == "xyz987token"


def test_remote_browser_ws_config():
    assert hasattr(settings, "REMOTE_BROWSER_WS_URL")
