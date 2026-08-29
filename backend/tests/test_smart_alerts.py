import pytest
from app.services.notifications import trigger_price_alert, trigger_restock_alert, trigger_cross_store_arbitrage_alert


def test_smart_alert_percentile_trigger():
    res = trigger_price_alert(
        product_title="Apple Mac Mini M2",
        current_price=499.00,
        target_price=550.00,
        currency_code="USD",
        store_name="Best Buy",
        alert_type="PERCENTILE_RANGE",
        threshold_value=10.0,
        percentile_90d=8.5, # In bottom 8.5%
        is_all_time_low=False
    )

    assert res["alert_fired"] is True
    assert "bottom 8%" in res["message"] or "bottom 9%" in res["message"]


def test_smart_alert_percent_below_target():
    res = trigger_price_alert(
        product_title="Samsung 4K Monitor",
        current_price=240.00,
        target_price=300.00,
        currency_code="USD",
        store_name="Amazon",
        alert_type="PERCENT_BELOW_TARGET",
        threshold_value=15.0 # Required: 300 * 0.85 = 255. 240 <= 255 -> trigger!
    )

    assert res["alert_fired"] is True
    assert "15% below your target" in res["message"]


def test_smart_alert_restock_trigger():
    res = trigger_restock_alert(
        product_title="NVIDIA RTX 4090",
        store_name="Best Buy",
        price=1599.99,
        currency_code="USD",
        product_url="https://bestbuy.com/rtx4090"
    )

    assert res["alert_fired"] is True
    assert "BACK IN STOCK" in res["message"]
