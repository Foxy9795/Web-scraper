import pytest
from app.scraper.modules.embedded_state_extractor import EmbeddedStateExtractor


def test_recommendations_not_picked_over_main_product():
    # Simulated Next.js pageProps state where recommendations array precedes the main product
    state = {
        "recommendations": [
            {
                "title": "Cheap Silicone Case for Phone",
                "price": 9.99,
                "inStock": True,
                "sku": "CASE-001"
            },
            {
                "title": "Tempered Glass Screen Protector",
                "price": 4.99,
                "inStock": True,
                "sku": "GLASS-002"
            }
        ],
        "product": {
            "title": "Apple iPhone 15 Pro 128GB",
            "price": 999.00,
            "originalPrice": 1099.00,
            "inStock": True,
            "sku": "IPHONE15P-128"
        }
    }

    url = "https://www.bestbuy.com/site/apple-iphone-15-pro-128gb/6525412.p"
    result = EmbeddedStateExtractor._search_tree_for_product(state, url=url, domain="bestbuy.com")

    assert result is not None
    assert result.title == "Apple iPhone 15 Pro 128GB"
    assert result.price == 999.00
    assert result.original_price == 1099.00
    assert result.sku == "IPHONE15P-128"


def test_frequently_bought_together_deprioritized():
    state = {
        "frequently_bought": [
            {
                "name": "HDMI Cable 2m",
                "price": 12.50
            }
        ],
        "item": {
            "name": "Samsung 65-Inch OLED 4K Smart TV",
            "price": 1499.99,
            "inStock": True
        }
    }

    url = "https://www.target.com/p/samsung-65-inch-oled-4k-smart-tv/-/A-888999"
    result = EmbeddedStateExtractor._search_tree_for_product(state, url=url, domain="target.com")

    assert result is not None
    assert result.title == "Samsung 65-Inch OLED 4K Smart TV"
    assert result.price == 1499.99
