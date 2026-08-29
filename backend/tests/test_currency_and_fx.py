import pytest
from unittest.mock import patch, AsyncMock
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.currency import currency_service, convert_currency, format_price


def test_currency_conversion_math():
    from app.services.currency import EXCHANGE_RATES
    # USD to INR
    inr = convert_currency(100.0, "USD", "INR")
    expected_inr = round(100.0 * EXCHANGE_RATES["INR"], 2)
    assert inr == expected_inr

    # INR to USD
    usd = convert_currency(expected_inr, "INR", "USD")
    assert usd == 100.0

    # Format prices
    assert format_price(49.99, "USD") == "$49.99"
    assert format_price(9999.0, "INR") == "₹9,999.00"
    assert format_price(15000, "JPY") == "¥15,000"



@pytest.mark.asyncio
async def test_live_fx_api_sync(db_session: AsyncSession):
    mock_resp = {
        "result": "success",
        "rates": {
            "USD": 1.0,
            "INR": 84.10,
            "EUR": 0.91,
            "GBP": 0.77
        }
    }

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value.status_code = 200
        mock_get.return_value.json = lambda: mock_resp

        success = await currency_service.refresh_rates_from_api(db_session)
        assert success is True
        assert currency_service.get_rate("INR") == 84.10
        assert currency_service.get_rate("EUR") == 0.91
