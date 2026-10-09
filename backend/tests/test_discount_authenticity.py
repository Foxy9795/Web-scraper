import pytest
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from app.services.discount_authenticity import analyze_discount_authenticity

@dataclass
class MockHistory:
    price: float
    currency: str = "USD"
    recorded_at: datetime = datetime.now(timezone.utc)


def _spread(*prices, days=20):
    """Readings spread evenly over `days` days, oldest first (the evidence rule needs history that spans time)."""
    now = datetime.now(timezone.utc)
    n = len(prices)
    return [MockHistory(price=p, recorded_at=now - timedelta(days=days * (n - i) / n)) for i, p in enumerate(prices)]


def test_fake_discount_detection():
    # Product was historically between $60 - $70, but retailer advertises "Was $120, Now $65"
    hist = _spread(60.0, 65.0, 70.0)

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
    hist = _spread(100.0, 95.0, 100.0)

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


def test_readings_taken_within_hours_make_no_verdict():
    """Regression: three readings from one evening produced 'Inflated List Price ... never recorded above X in the past 90 days'."""
    hist = [MockHistory(price=60.0), MockHistory(price=65.0), MockHistory(price=70.0)]          # all recorded "now": a zero-day span
    res = analyze_discount_authenticity(current_price=65.0, original_price=120.0, currency="USD", price_histories=hist, store_name="Retailer X", pdp_url="https://x.example.com/p")
    assert res["verdict"] == "INSUFFICIENT_HISTORY" and res["is_fake_discount"] is False and res["enough_history"] is False
    assert "cannot be checked yet" in res["explanation"] and "past 90 days" not in res["explanation"]


def test_enough_readings_but_too_short_a_span_is_still_insufficient():
    res = analyze_discount_authenticity(current_price=65.0, original_price=120.0, currency="USD", price_histories=_spread(60.0, 65.0, 70.0, 66.0, days=3),
                                        store_name="R", pdp_url="https://x.example.com/p")
    assert res["verdict"] == "INSUFFICIENT_HISTORY" and res["history_days"] < 7


def test_all_time_low_also_needs_real_history():
    short = analyze_discount_authenticity(current_price=50.0, original_price=None, currency="USD", price_histories=[MockHistory(price=60.0), MockHistory(price=55.0)],
                                          store_name="R", pdp_url="https://x.example.com/p")
    assert short["verdict"] == "INSUFFICIENT_HISTORY"
    long = analyze_discount_authenticity(current_price=50.0, original_price=None, currency="USD", price_histories=_spread(60.0, 58.0, 55.0, 57.0), store_name="R", pdp_url="https://x.example.com/p")
    assert long["verdict"] == "ALL_TIME_LOW" and long["history_days"] >= 7
