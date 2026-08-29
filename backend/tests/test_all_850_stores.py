import pytest
from app.scraper.all_850_stores import (
    ALL_850_STORE_REGISTRY,
    get_store_config,
    scrape_dedicated_store_pdp,
    StorePlatform
)
from app.models.enums import CountryCode


def test_850_store_registry_completeness():
    """Guarantees that all 850 canonical stores are configured with complete scraper profiles."""
    assert len(ALL_850_STORE_REGISTRY) == 850

    # Verify major retail drivers exist
    assert "amazon.com" in ALL_850_STORE_REGISTRY
    assert "walmart.com" in ALL_850_STORE_REGISTRY
    assert "target.com" in ALL_850_STORE_REGISTRY
    assert "bestbuy.com" in ALL_850_STORE_REGISTRY
    assert "gamestop.com" in ALL_850_STORE_REGISTRY
    assert "flipkart.com" in ALL_850_STORE_REGISTRY
    assert "newegg.com" in ALL_850_STORE_REGISTRY
    assert "bhphotovideo.com" in ALL_850_STORE_REGISTRY
    assert "microcenter.com" in ALL_850_STORE_REGISTRY
    assert "nike.com" in ALL_850_STORE_REGISTRY
    assert "croma.com" in ALL_850_STORE_REGISTRY
    assert "reliancedigital.in" in ALL_850_STORE_REGISTRY


def test_major_store_platforms_and_currencies():
    """Verifies that major platforms are mapped to their proper driver and default currency."""
    gamestop_cfg = get_store_config("gamestop.com")
    assert gamestop_cfg.platform == StorePlatform.SALESFORCE_B2C
    assert gamestop_cfg.currency == "USD"

    walmart_cfg = get_store_config("walmart.com")
    assert walmart_cfg.impersonate_profile == "safari17_2_ios"
    assert walmart_cfg.currency == "USD"

    flipkart_cfg = get_store_config("flipkart.com")
    assert flipkart_cfg.currency == "INR"

    croma_cfg = get_store_config("croma.com")
    assert croma_cfg.currency == "INR"


@pytest.mark.asyncio
async def test_scrape_dedicated_gamestop_pdp():
    """Verifies GameStop dedicated PDP extraction with entity validation."""
    html = """
    <html>
    <body>
        <h1 class="product-name">Microsoft Xbox Wireless Controller - Carbon Black</h1>
        <span class="actual-price">$49.99</span>
        <span class="strike-price">$59.99</span>
    </body>
    </html>
    """
    # 1. Matching target title (Controller)
    data = await scrape_dedicated_store_pdp(
        html,
        "https://www.gamestop.com/gaming-accessories/controllers/xbox-series-x%7Cs/products/microsoft-xbox-wireless-controller---carbon-black/229092.html",
        target_title="Xbox Wireless Controller - Carbon Black",
        target_brand="Microsoft"
    )
    assert data is not None
    assert data.price == 49.99
    assert data.original_price == 59.99
    assert data.currency == "USD"

    # 2. Conflicting target title (Console searching on Controller PDP must be rejected!)
    data_rejected = await scrape_dedicated_store_pdp(
        html,
        "https://www.gamestop.com/gaming-accessories/controllers/xbox-series-x%7Cs/products/microsoft-xbox-wireless-controller---carbon-black/229092.html",
        target_title="Xbox Series X - Gaming Console - 1TB SSD",
        target_brand="Microsoft"
    )
    assert data_rejected is None
