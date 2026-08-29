import pytest
from datetime import datetime, timezone
from dataclasses import dataclass
from app.services.discount_authenticity import analyze_discount_authenticity

@dataclass
class MockHistory:
    price: float
    currency: str = "USD"
    recorded_at: datetime = datetime.now(timezone.utc)


def test_fake_discount_detection():
    # Product was historically between $60 - $70, but retailer advertises "Was $120, Now $65"
    hist = [
        MockHistory(price=60.0),
        MockHistory(price=65.0),
        MockHistory(price=70.0),
    ]

    res = analyze_discount_authenticity(
        current_price=65.0,
        original_price=120.0,
        currency="USD",
        price_histories=hist,
        store_name="Retailer X",
        pdp_url="https://bestbuy.com/p1"
    )

    assert res is not None
    assert res["is_fake_discount"] is True
    assert res["verdict"] == "INFLATED_WAS_PRICE"
    assert res["inflation_gap"] > 0


def test_genuine_discount_verification():
    # Product was historically $100, currently on sale at $70 from original $100
    hist = [
        MockHistory(price=100.0),
        MockHistory(price=95.0),
        MockHistory(price=100.0),
    ]

    res = analyze_discount_authenticity(
        current_price=70.0,
        original_price=100.0,
        currency="USD",
        price_histories=hist,
        store_name="Target",
        pdp_url="https://target.com/p1"
    )

    assert res is not None
    assert res["is_fake_discount"] is False
    assert res["verdict"] == "GENUINE_DEAL"
    assert res["authentic_discount_vs_avg"] >= 20.0
