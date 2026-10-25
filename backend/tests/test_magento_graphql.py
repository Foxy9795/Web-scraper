"""Magento 2 public GraphQL: identity by url_key, price and currency from price_range, stock only when stated."""
from app.scraper.platform_apis import magento_url_key, parse_magento_products

URL = "https://www.havells.com/reo-fresh-air-plastic-ventilation-fans-white.html"


def _payload(**item):
    base = {"name": "Fresh Air Plastic Ventilation Fans", "sku": "X1", "url_key": "reo-fresh-air-plastic-ventilation-fans-white", "stock_status": "IN_STOCK",
            "price_range": {"minimum_price": {"final_price": {"value": 1240, "currency": "INR"}, "regular_price": {"value": 1500, "currency": "INR"}}}}
    base.update(item)
    return {"data": {"products": {"items": [base]}}}


def test_url_key():
    assert magento_url_key(URL) == "reo-fresh-air-plastic-ventilation-fans-white"
    assert magento_url_key("https://x.com/") is None


def test_price_currency_stock():
    d = parse_magento_products(_payload(), "reo-fresh-air-plastic-ventilation-fans-white", URL)
    assert d.price == 1240.0 and d.original_price == 1500.0 and d.currency == "INR" and d.in_stock and d.in_stock_known and d.identity_verified


def test_other_product_or_out_of_stock():
    assert parse_magento_products(_payload(url_key="something-else"), "reo-fresh-air-plastic-ventilation-fans-white", URL) is None
    d = parse_magento_products(_payload(stock_status="OUT_OF_STOCK"), "reo-fresh-air-plastic-ventilation-fans-white", URL)
    assert d.price == 1240.0 and d.in_stock is False and d.in_stock_known    # an out-of-stock listing keeps its listed price (shown with an Out of stock badge)
