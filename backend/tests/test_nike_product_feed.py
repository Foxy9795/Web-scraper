"""Nike's own product feed (api.nike.com/product_feed/threads/v2, the endpoint nike.com calls): recorded response, identity by style-colour."""
import copy
import json
from pathlib import Path

from app.scraper.official_api_resolvers import _nike_locale, _nike_style_color, parse_nike_product_feed

FEED = json.loads((Path(__file__).parent / "fixtures" / "official_api" / "nike_product_feed_CW2288-111.json").read_text())
URL = "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111"


def test_url_parts():
    assert _nike_style_color(URL) == "CW2288-111"
    assert _nike_locale(URL) == ("US", "en")
    assert _nike_locale("https://www.nike.com/gb/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111") == ("GB", "en-GB")
    assert _nike_style_color("https://www.nike.com/w/mens-shoes-nik1zy7ok") is None


def test_recorded_feed_gives_price_currency_and_stock():
    d = parse_nike_product_feed(FEED, "CW2288-111", URL)
    assert d.price == 115.0 and d.currency == "USD" and d.original_price is None
    assert "Air Force 1" in d.title and d.identity_verified and d.price_source == "OFFICIAL_API"
    assert d.in_stock_known and d.in_stock is True


def test_other_style_colour_is_not_this_product():
    assert parse_nike_product_feed(FEED, "DD8959-100", URL) is None


def test_sold_out_has_no_price_and_sale_keeps_full_price():
    feed = copy.deepcopy(FEED)
    info = feed["objects"][0]["productInfo"][0]
    info["availability"]["available"] = False
    assert parse_nike_product_feed(feed, "CW2288-111", URL).price is None
    feed = copy.deepcopy(FEED)
    info = feed["objects"][0]["productInfo"][0]
    info["merchPrice"]["currentPrice"] = 89.97
    d = parse_nike_product_feed(feed, "CW2288-111", URL)
    assert d.price == 89.97 and d.original_price == 115.0
