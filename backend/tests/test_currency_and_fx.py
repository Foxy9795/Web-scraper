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


def test_explicit_currency_reads_only_what_the_price_text_states():
    from app.services.currency import explicit_currency
    assert explicit_currency("USD19.87") == "USD" and explicit_currency("EUR 189,00") == "EUR"
    assert explicit_currency("£15.00") == "GBP" and explicit_currency("₹1,887.30") == "INR" and explicit_currency("INR\xa01,887.30") == "INR"
    assert explicit_currency("$19.87") is None and explicit_currency("¥2,980") is None     # ambiguous symbols: keep the store's own currency
    assert explicit_currency("") is None and explicit_currency("NEURO 5") is None            # no code hidden inside words


def test_amazon_price_currency_comes_from_the_price_text_not_the_domain():
    """amazon.co.uk served "USD 19.87" to a visitor whose session was localised to dollars; the parser labelled it GBP (the domain default)."""
    from app.scraper.stores import get_parser_for_url
    url = "https://www.amazon.co.uk/dp/B07R5QBCBL"
    def page(price_text):
        return ('<html><body><span id="productTitle">Merino Sock</span><div id="availability"><span>In stock</span></div>'
                '<div id="corePrice_feature_div"><span class="a-price"><span class="a-offscreen">%s</span></span></div>'
                '<input id="add-to-cart-button" type="submit"></body></html>' % price_text)
    usd = get_parser_for_url(url).parse(page("USD19.87"), url)
    gbp = get_parser_for_url(url).parse(page("£15.00"), url)
    assert (usd.price, usd.currency) == (19.87, "USD")
    assert (gbp.price, gbp.currency) == (15.0, "GBP")
