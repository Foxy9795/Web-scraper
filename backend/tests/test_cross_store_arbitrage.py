import pytest
from app.services.cross_store_arbitrage import detect_cross_store_arbitrage


def test_cross_store_arbitrage_detection():
    listings = [
        {"store_name": "Best Buy", "current_price": 139.99, "currency": "USD", "url": "https://bestbuy.com/p1", "in_stock": True},
        {"store_name": "Amazon", "current_price": 179.99, "currency": "USD", "url": "https://amazon.com/p1", "in_stock": True},
        {"store_name": "Target", "current_price": 169.99, "currency": "USD", "url": "https://target.com/p1", "in_stock": True}
    ]

    arb = detect_cross_store_arbitrage(
        product_title="Apple AirPods Pro 2",
        listings=listings,
        user_currency="USD"
    )

    assert arb is not None
    assert arb["has_arbitrage"] is True
    assert arb["lowest_price"] == 139.99
    assert arb["lowest_store"] == "Best Buy"
    assert arb["max_savings_amount"] == 40.0 # 179.99 - 139.99
    assert "cheaper at Best Buy vs Amazon" in arb["headline"]


def test_cross_store_arbitrage_no_gap():
    listings = [
        {"store_name": "Best Buy", "current_price": 149.99, "currency": "USD", "url": "https://bestbuy.com/p1", "in_stock": True},
        {"store_name": "Amazon", "current_price": 150.00, "currency": "USD", "url": "https://amazon.com/p1", "in_stock": True}
    ]

    arb = detect_cross_store_arbitrage(
        product_title="Apple AirPods Pro 2",
        listings=listings,
        user_currency="USD",
        min_savings_amount=5.0
    )

    assert arb is None
