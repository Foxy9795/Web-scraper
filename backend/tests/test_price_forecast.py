"""
test_price_forecast.py — Unit & Integration Tests for Price Forecasting Engine.
"""

from datetime import datetime, timezone, timedelta
import pytest
from app.services.price_forecast import calculate_price_forecast


class MockHistory:
    def __init__(self, price: float, days_ago: int, currency: str = "USD"):
        self.price = price
        self.currency = currency
        self.recorded_at = datetime.now(timezone.utc) - timedelta(days=days_ago)


def test_forecast_unavailable_on_zero_price():
    res = calculate_price_forecast(0.0, "USD", [])
    assert res["verdict"] == "UNAVAILABLE"
    assert res["confidence_score"] == 0


def test_forecast_few_data_points_fallback():
    histories = [MockHistory(100.0, 5)]
    res = calculate_price_forecast(95.0, "USD", histories)
    assert res["verdict"] == "FAIR_PRICE"
    assert res["confidence_score"] >= 40
    assert len(res["forecast_points"]) == 4


def test_forecast_buy_now_at_cyclical_low():
    # Historical prices: $150, $145, $140, $135, $130, $125
    # Current price: $99 (All time low / extreme dip)
    histories = [
        MockHistory(150.0, 30),
        MockHistory(145.0, 25),
        MockHistory(140.0, 20),
        MockHistory(135.0, 15),
        MockHistory(130.0, 10),
        MockHistory(125.0, 5),
    ]
    res = calculate_price_forecast(99.0, "USD", histories)
    assert res["verdict"] == "BUY_NOW"
    assert "Buy" in res["verdict_label"]
    assert res["badge_color"] == "emerald"
    assert res["confidence_score"] >= 75


def test_forecast_wait_at_cyclical_high():
    # Historical prices: $100, $105, $102, $98, $104
    # Current price: $160 (Elevated high)
    histories = [
        MockHistory(100.0, 25),
        MockHistory(105.0, 20),
        MockHistory(102.0, 15),
        MockHistory(98.0, 10),
        MockHistory(104.0, 5),
    ]
    res = calculate_price_forecast(160.0, "USD", histories)
    assert res["verdict"] == "WAIT"
    assert res["badge_color"] in ["amber", "rose"]
    assert res["expected_drop_pct"] > 0
