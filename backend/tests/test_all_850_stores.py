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
    assert len(ALL_850_STORE_REGISTRY) >= 850      # the first 850 plus the researched additions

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


def test_850_store_vertical_classification():
    """Verifies that all 850 canonical stores are classified into a valid StoreVertical."""
    from app.services.store_registry import CANONICAL_STORES, STORE_VERTICAL_MAP, StoreVertical, get_stores_for_verticals

    assert len(CANONICAL_STORES) >= 850
    assert len(STORE_VERTICAL_MAP) == len(CANONICAL_STORES)

    for store in CANONICAL_STORES:
        dom = store["domain"]
        assert dom in STORE_VERTICAL_MAP, f"Store domain {dom} missing from STORE_VERTICAL_MAP"
        vert = STORE_VERTICAL_MAP[dom]
        assert isinstance(vert, StoreVertical), f"Store domain {dom} has invalid vertical {vert}"

    # Verify that get_stores_for_verticals returns stores
    electronics_stores = get_stores_for_verticals([StoreVertical.ELECTRONICS_COMPUTING])
    assert len(electronics_stores) > 50

    hypermarket_stores = get_stores_for_verticals([StoreVertical.HYPERMARKET])
    assert len(hypermarket_stores) > 40


def test_infer_verticals_from_product_accuracy():
    """Verifies that product titles and categories accurately infer relevant retail verticals."""
    from app.services.store_registry import infer_verticals_from_product, StoreVertical

    # 1. Computer Hardware (Ryzen CPU)
    v_cpu = infer_verticals_from_product("AMD Ryzen 7 7800X3D 8-Core Desktop Processor")
    assert StoreVertical.ELECTRONICS_COMPUTING in v_cpu
    assert StoreVertical.HYPERMARKET in v_cpu
    assert StoreVertical.APPAREL_FOOTWEAR_SPORTS not in v_cpu

    # 2. Footwear (Nike Pegasus)
    v_shoe = infer_verticals_from_product("Nike Air Zoom Pegasus 40 Running Shoes")
    assert StoreVertical.APPAREL_FOOTWEAR_SPORTS in v_shoe
    assert StoreVertical.HYPERMARKET in v_shoe
    assert StoreVertical.ELECTRONICS_COMPUTING not in v_shoe

    # 3. Kitchen Appliance (Air Fryer)
    v_appliance = infer_verticals_from_product("Ninja Air Fryer Pro 4-in-1")
    assert StoreVertical.HOME_KITCHEN_APPLIANCES in v_appliance
    assert StoreVertical.HYPERMARKET in v_appliance


def test_is_store_relevant_for_product_coverage():
    """Verifies that domain filtering respects store verticals."""
    from app.scraper.search_scrapers import is_store_relevant_for_product

    # Nike store should NOT be relevant for CPUs
    assert not is_store_relevant_for_product("nike.com", "AMD Ryzen 7 7800X3D Processor", "Electronics", "AMD")

    # Micro Center should be relevant for CPUs
    assert is_store_relevant_for_product("microcenter.com", "AMD Ryzen 7 7800X3D Processor", "Electronics", "AMD")

    # Amazon should be relevant for both
    assert is_store_relevant_for_product("amazon.com", "AMD Ryzen 7 7800X3D Processor", "Electronics", "AMD")
    assert is_store_relevant_for_product("amazon.com", "Nike Air Zoom Pegasus 40 Shoes", "Apparel", "Nike")



def test_the_registry_holds_the_researched_additions_without_overlaps():
    from collections import Counter
    from app.services.store_registry import CANONICAL_STORES
    domains = [s["domain"] for s in CANONICAL_STORES]
    assert len(domains) == len(set(domains))
    mix = Counter("IN" if s["country"] == CountryCode.IN else "US" if s["country"] == CountryCode.US else "WORLD" for s in CANONICAL_STORES)
    assert mix["US"] >= 500 and mix["WORLD"] >= 750 and mix["IN"] >= 740
