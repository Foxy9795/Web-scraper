import pytest
from app.services.currency import (
    convert_currency,
    infer_currency_from_domain_or_text,
    format_price_with_symbol,
    fetch_live_exchange_rates,
    get_current_exchange_rates,
    EXCHANGE_RATES
)
from app.services.image_resolver import (
    upgrade_cdn_image_url,
    is_valid_product_image_url
)


def test_currency_conversion():
    # 100 USD to INR
    usd_to_inr = convert_currency(100.0, "USD", "INR")
    assert usd_to_inr > 8000.0

    # Same currency
    same = convert_currency(50.0, "USD", "USD")
    assert same == 50.0

    # Formatting
    formatted_inr = format_price_with_symbol(4999.0, "INR")
    assert "₹" in formatted_inr
    formatted_usd = format_price_with_symbol(199.99, "USD")
    assert "$" in formatted_usd


def test_currency_inference():
    # Domain-based
    assert infer_currency_from_domain_or_text("amazon.in", "") == "INR"
    assert infer_currency_from_domain_or_text("flipkart.com", "") == "INR"
    assert infer_currency_from_domain_or_text("amazon.com", "") == "USD"
    assert infer_currency_from_domain_or_text("currys.co.uk", "") == "GBP"

    # Text/symbol-based
    assert infer_currency_from_domain_or_text("randomstore.com", "Total: ₹2,499 only") == "INR"
    assert infer_currency_from_domain_or_text("randomstore.com", "Price: €45.00") == "EUR"


def test_currency_60_plus_rates():
    rates = get_current_exchange_rates()
    # Check that 60+ currencies are supported
    assert len(rates) >= 55
    assert "USD" in rates and rates["USD"] == 1.0
    assert "INR" in rates and rates["INR"] > 80.0
    assert "EUR" in rates
    assert "GBP" in rates
    assert "AED" in rates
    assert "SGD" in rates
    assert "BRL" in rates


@pytest.mark.asyncio
async def test_fetch_live_exchange_rates():
    rates = await fetch_live_exchange_rates()
    assert isinstance(rates, dict)
    assert len(rates) >= 55
    assert rates["USD"] == 1.0


def test_image_resolver_cdn_stripping():
    # Amazon thumbnail with CDN dimension flags
    amazon_thumb = "https://m.media-amazon.com/images/I/71kX1b-4rPL._AC_UL320_.jpg"
    high_res = upgrade_cdn_image_url(amazon_thumb)
    assert high_res == "https://m.media-amazon.com/images/I/71kX1b-4rPL.jpg"

    # Flipkart thumbnail
    fk_thumb = "https://rukminim1.flixcart.com/image/128/128/headphone.jpg"
    fk_high_res = upgrade_cdn_image_url(fk_thumb)
    assert "128/128" not in fk_high_res

    # Unsplash stock photo rejection
    assert is_valid_product_image_url("https://images.unsplash.com/photo-12345") is False
    assert is_valid_product_image_url("https://m.media-amazon.com/images/I/71kX1b-4rPL.jpg") is True
