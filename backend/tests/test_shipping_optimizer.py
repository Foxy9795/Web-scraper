import pytest
from app.services.bundle_optimizer import (
    get_store_shipping_rule,
    compute_threshold_aware_cart_split
)


def test_get_store_shipping_rule():
    amz = get_store_shipping_rule("https://www.amazon.com/dp/12345")
    assert amz["name"] == "Amazon"
    assert amz["free_threshold"] == 35.0
    assert amz["shipping_fee"] == 5.99

    bb = get_store_shipping_rule("bestbuy.com")
    assert bb["name"] == "Best Buy"
    assert bb["free_threshold"] == 35.0

    generic = get_store_shipping_rule("unknownretailer.co")
    assert generic["free_threshold"] == 50.0


def test_shipping_optimizer_threshold_clearing():
    """
    Item 1: $15 on Amazon, $16 on Walmart
    Item 2: $20 on Walmart (not on Amazon)

    Naive split:
      Item 1 at Amazon ($15) + $5.99 shipping = $20.99
      Item 2 at Walmart ($20) + $6.99 shipping = $26.99
      Naive Total = $47.98

    Threshold-Optimized:
      Both at Walmart: $16 + $20 = $36.00.
      $36.00 >= $35.00 threshold -> Free Shipping!
      Total Landed Cost = $36.00
      Total Savings = $11.98!
    """
    items = [
        {
            "item_id": 1,
            "title": "Item 1",
            "quantity": 1,
            "store_options": [
                {"store_domain": "amazon.com", "store_name": "Amazon", "price": 15.0},
                {"store_domain": "walmart.com", "store_name": "Walmart", "price": 16.0},
            ]
        },
        {
            "item_id": 2,
            "title": "Item 2",
            "quantity": 1,
            "store_options": [
                {"store_domain": "walmart.com", "store_name": "Walmart", "price": 20.0},
            ]
        }
    ]

    result = compute_threshold_aware_cart_split(items, target_currency="USD")
    assert result["total_landed_cost"] == 36.00
    assert result["naive_split_cost"] == 47.98
    assert result["total_savings_vs_naive"] == 11.98
    assert result["total_shipping_cost"] == 0.0
    assert len(result["stores"]) == 1
    assert result["stores"][0]["is_free_shipping"] is True
