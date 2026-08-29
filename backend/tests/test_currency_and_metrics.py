import pytest
from app.services.currency import convert_currency, format_price, currency_service, DEFAULT_EXCHANGE_RATES
from app.services.deal_metrics import compute_listing_deal_metrics
from app.models.price_history import PriceHistory
from datetime import datetime, timezone, timedelta


def test_currency_conversions_and_formatting():
    currency_service._rates_cache = dict(DEFAULT_EXCHANGE_RATES)

    # USD to INR
    inr_val = convert_currency(100.0, "USD", "INR")
    expected_inr = round(100.0 * DEFAULT_EXCHANGE_RATES["INR"], 2)
    assert inr_val == expected_inr

    # Same currency
    assert convert_currency(50.0, "USD", "USD") == 50.0

    # Format price
    assert format_price(1299.99, "USD") == "$1,299.99"
    assert format_price(4999.00, "INR") == "₹4,999.00"
    assert format_price(59.99, "GBP") == "£59.99"
    assert format_price(89.00, "EUR") == "€89.00"



def test_deal_metrics_scenarios():
    now = datetime.now(timezone.utc)
    histories = [
        PriceHistory(price=100.0, recorded_at=now - timedelta(days=60)),
        PriceHistory(price=95.0, recorded_at=now - timedelta(days=30)),
        PriceHistory(price=90.0, recorded_at=now - timedelta(days=5)),
    ]

    # 1. Steal deal (50% off)
    steal = compute_listing_deal_metrics(
        current_price=50.0,
        original_price=100.0,
        currency="USD",
        price_histories=histories
    )
    assert steal["deal_rating"] == "STEAL"
    assert steal["discount_percent"] == 50.0
    assert steal["is_all_time_low"] is True

    # 2. Great deal (All time low)
    great = compute_listing_deal_metrics(
        current_price=85.0,
        original_price=90.0,
        currency="USD",
        price_histories=histories
    )
    assert great["deal_rating"] == "GREAT_DEAL"
    assert great["is_all_time_low"] is True

    # 3. Fair price (Above minimum history)
    fair = compute_listing_deal_metrics(
        current_price=95.0,
        original_price=95.0,
        currency="USD",
        price_histories=histories
    )
    assert fair["deal_rating"] == "FAIR_PRICE"
    assert fair["is_all_time_low"] is False
