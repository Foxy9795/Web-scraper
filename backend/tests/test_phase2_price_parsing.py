"""Phase 2: locale-aware price parsing (price-parser arbiter inside UniversalPriceSanitizer)."""
import pytest

from app.scraper.price_sanitizer import UniversalPriceSanitizer as S


@pytest.mark.parametrize("text,currency,expected", [
    ("1.299,00 €", "EUR", 1299.0),
    ("1 299,00 €", "EUR", 1299.0),
    ("₹1,29,999.00", "INR", 129999.0),
    ("CHF 1'299.50", "CHF", 1299.5),
    ("1.299", "EUR", 1299.0),              # was read as 1.299 (a 1000x error)
    ("R$ 1.299,90", "BRL", 1299.9),        # was read as 1.29
    ("kr 1 299,00", "SEK", 1299.0),
    ("Rs. 4,999/-", "INR", 4999.0),
    ("AED 1,299", "AED", 1299.0),
    ("$1,299.99", "USD", 1299.99),
    ("£1,049.00 - £1,249.00", "GBP", 1049.0),   # ranges keep the low end
    ("0,99 €", "EUR", 0.99),
])
def test_locale_formats(text, currency, expected):
    assert S.parse_numeric_price(text, currency=currency) == expected


@pytest.mark.parametrize("text", [
    "$29.99/mo", "Save $15", "from $19/mo", "16GB", "iPhone 15", "12 x $9.99", "$49.99 / oz", "4K", "Model A1234",
])
def test_non_prices_stay_rejected(text):
    assert S.parse_numeric_price(text, currency="USD") is None


def test_numeric_inputs_keep_cents_logic():
    assert S.parse_numeric_price(299.99, currency="USD") == 299.99
    assert S.parse_numeric_price(0, currency="USD") is None
    assert S.parse_numeric_price(None) is None
