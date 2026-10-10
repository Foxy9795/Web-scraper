from app.scraper.enterprise_api_resolvers import explicit_price_currency


def test_a_price_that_names_its_currency_overrides_the_storefront_default():
    assert explicit_price_currency("INR83,130.47") == "INR"
    assert explicit_price_currency("INR 83,130.47") == "INR"
    assert explicit_price_currency("£979.00") == "GBP"
    assert explicit_price_currency("₹1,299") == "INR"
    assert explicit_price_currency("€1.299,00") == "EUR"


def test_an_unmarked_or_ambiguous_price_keeps_the_storefront_currency():
    assert explicit_price_currency("979.00") is None
    assert explicit_price_currency("$979.00") is None
    assert explicit_price_currency("") is None
