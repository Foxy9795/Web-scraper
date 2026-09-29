import pytest
from app.scraper.cascade import is_challenge_page, ScraperCascade
from app.services.deal_metrics import compute_listing_deal_metrics
from app.models.price_history import PriceHistory
from datetime import datetime, timezone, timedelta


def test_challenge_page_detection():
    # Cloudflare Turnstile block
    cf_html = "<html><body><div class='challenge-platform'>Please verify you are a human</div></body></html>"
    assert is_challenge_page(cf_html, 403) is True

    # Akamai access denied
    akamai_html = "<html><body><h1>Access Denied</h1><p>You don't have permission to access on this server.</p></body></html>"
    assert is_challenge_page(akamai_html, 200) is True

    # Amazon Robot Check Captcha
    amazon_captcha = "<html><body><h4>Enter the characters you see below</h4><img src='captcha.jpg'></body></html>"
    assert is_challenge_page(amazon_captcha, 200) is True

    # Normal e-commerce HTML page
    normal_html = "<html><head><title>Gaming Console</title></head><body><h1>Gaming Console</h1><span class='price'>$499.99</span></body></html>" * 10
    assert is_challenge_page(normal_html, 200) is False


def test_hard_anti_bot_domains_list():
    from app.scraper.cascade import HARD_ANTI_BOT_DOMAINS
    # Ensure Amazon and major protected retailers skip Layer 1 directly to Layer 2
    assert "amazon.com" in HARD_ANTI_BOT_DOMAINS
    assert "amazon.in" in HARD_ANTI_BOT_DOMAINS
    assert "walmart.com" in HARD_ANTI_BOT_DOMAINS
    assert "nike.com" in HARD_ANTI_BOT_DOMAINS
    assert "flipkart.com" in HARD_ANTI_BOT_DOMAINS
    assert "target.com" in HARD_ANTI_BOT_DOMAINS


def test_deal_metrics_calculation():
    now = datetime.now(timezone.utc)
    # Historical prices over last 90 days: $100, $95, $90
    histories = [
        PriceHistory(price=100.0, currency="USD", recorded_at=now - timedelta(days=60)),
        PriceHistory(price=95.0, currency="USD", recorded_at=now - timedelta(days=30)),
        PriceHistory(price=90.0, currency="USD", recorded_at=now - timedelta(days=10)),
    ]

    # Case 1: Current price is $80 (All-time low and Lowest in 90 days)
    metrics_low = compute_listing_deal_metrics(
        current_price=80.0,
        original_price=100.0,
        currency="USD",
        price_histories=histories,
        target_currency="USD"
    )
    assert metrics_low["is_all_time_low"] is True
    assert metrics_low["is_lowest_in_90_days"] is True
    assert metrics_low["discount_percent"] == 20.0
    assert metrics_low["deal_rating"] == "STEAL"

    # Case 2: Current price is $110 (Higher than history)
    metrics_high = compute_listing_deal_metrics(
        current_price=110.0,
        original_price=110.0,
        currency="USD",
        price_histories=histories,
        target_currency="USD"
    )
    assert metrics_high["is_all_time_low"] is False
    assert metrics_high["is_lowest_in_90_days"] is False
    assert metrics_high["deal_rating"] == "FAIR_PRICE"


def test_expanded_store_search_endpoints_and_camoufox():
    from app.scraper.cascade import (
        STORE_SEARCH_ENDPOINTS,
        STORE_SEARCH_PRICE_SELECTORS,
        STORE_SEARCH_TITLE_SELECTORS,
        STORE_SEARCH_IMAGE_SELECTORS,
        ScraperCascade
    )

    # Global international stores registered
    expected_stores = [
        "walmart.com", "bestbuy.com", "flipkart.com", "nike.com", "nike.in",
        "newegg.com", "bhphotovideo.com", "target.com", "costco.com", "croma.com",
        "reliancedigital.in", "myntra.com", "ajio.com", "ebay.com", "currys.co.uk",
        "argos.co.uk", "jdsports.com", "footlocker.com", "nordstrom.com",
        "mediamarkt.de", "otto.de", "boulanger.com", "fnac.com", "yodobashi.com", "biccamera.com"
    ]

    for store in expected_stores:
        assert store in STORE_SEARCH_ENDPOINTS, f"Missing search endpoint for {store}"
        assert store in STORE_SEARCH_PRICE_SELECTORS, f"Missing price selector for {store}"
        assert store in STORE_SEARCH_TITLE_SELECTORS, f"Missing title selector for {store}"
        assert store in STORE_SEARCH_IMAGE_SELECTORS, f"Missing image selector for {store}"

    # Camoufox method is wired on ScraperCascade
    cascade = ScraperCascade()
    assert hasattr(cascade, "_layer_4_camoufox")
    assert hasattr(cascade, "_layer_4_playwright")
    assert not hasattr(cascade, "_resolve_via_google_cache")


@pytest.mark.asyncio
async def test_cascade_title_slug_fallback():
    """Verify ScraperCascade._finalize_scraped_data recovers title from URL slug if title is stub or generic."""
    from app.scraper.base_parser import ScrapedData
    cascade = ScraperCascade()

    stub_data = ScrapedData(
        title="Tracked Product",
        price=199.99,
        currency="USD",
        url="https://example.com/p/sony-wh-1000xm5-wireless-noise-canceling-headphones"
    )

    finalized = await cascade._finalize_scraped_data(
        stub_data,
        "https://example.com/p/sony-wh-1000xm5-wireless-noise-canceling-headphones",
        "example.com"
    )

    assert finalized is not None
    assert finalized.title == "Sony Wh 1000XM5 Wireless Noise Canceling Headphones"
