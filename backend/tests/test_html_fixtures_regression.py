import os
import pytest
from app.scraper.stores import get_parser_for_url

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures", "html")


def read_fixture(filename: str) -> str:
    path = os.path.join(FIXTURES_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def test_newegg_fixture_regression():
    html = read_fixture("newegg.html")
    parser = get_parser_for_url("https://www.newegg.com/p/N82E16819113793")
    res = parser.parse(html, "https://www.newegg.com/p/N82E16819113793")

    assert res is not None
    assert "AMD Ryzen 7 7800X3D" in res.title
    assert res.price == 369.99
    assert res.original_price == 449.99
    assert res.currency == "USD"
    assert res.in_stock is True
    assert res.winning_selector is not None
    assert "price-current" in res.winning_selector
    assert res.html_snapshot is not None


def test_amazon_us_fixture_regression():
    html = read_fixture("amazon_us.html")
    parser = get_parser_for_url("https://www.amazon.com/dp/B0D1XD1ZV3")
    res = parser.parse(html, "https://www.amazon.com/dp/B0D1XD1ZV3")

    assert res is not None
    assert "AirPods Pro" in res.title
    assert res.price == 189.99
    assert res.currency == "USD"
    assert res.in_stock is True


def test_bestbuy_fixture_regression():
    html = read_fixture("bestbuy.html")
    parser = get_parser_for_url("https://www.bestbuy.com/site/sony-wh1000xm5/6505727.p")
    res = parser.parse(html, "https://www.bestbuy.com/site/sony-wh1000xm5/6505727.p")

    assert res is not None
    assert "Sony - WH-1000XM5" in res.title
    assert res.price == 329.99
    assert res.currency == "USD"


def test_walmart_fixture_regression():
    html = read_fixture("walmart.html")
    parser = get_parser_for_url("https://www.walmart.com/ip/Apple-Watch-SE/1897284451")
    res = parser.parse(html, "https://www.walmart.com/ip/Apple-Watch-SE/1897284451")

    assert res is not None
    assert "Apple Watch SE" in res.title
    assert res.price == 189.00
    assert res.currency == "USD"


def test_nike_fixture_regression():
    html = read_fixture("nike.html")
    parser = get_parser_for_url("https://www.nike.com/t/air-force-1-07/CW2288-111")
    res = parser.parse(html, "https://www.nike.com/t/air-force-1-07/CW2288-111")

    assert res is not None
    assert "Nike Air Force 1" in res.title
    assert res.price == 115.00
    assert res.currency == "USD"


def test_bhphoto_fixture_regression():
    html = read_fixture("bhphoto.html")
    parser = get_parser_for_url("https://www.bhphotovideo.com/c/product/1667800-REG/sony_ilce_7m4_b_alpha_a7_iv_mirrorless.html")
    res = parser.parse(html, "https://www.bhphotovideo.com/c/product/1667800-REG/sony_ilce_7m4_b_alpha_a7_iv_mirrorless.html")

    assert res is not None
    assert "Sony Alpha a7 IV" in res.title
    assert res.price == 2298.00
    assert res.currency == "USD"


def test_costco_fixture_regression():
    html = read_fixture("costco.html")
    parser = get_parser_for_url("https://www.costco.com/apple-macbook-air-13-inch.product.100985420.html")
    res = parser.parse(html, "https://www.costco.com/apple-macbook-air-13-inch.product.100985420.html")

    assert res is not None
    assert "MacBook Air" in res.title
    assert res.price == 899.99
    assert res.currency == "USD"


def test_microcenter_fixture_regression():
    html = read_fixture("microcenter.html")
    parser = get_parser_for_url("https://www.microcenter.com/product/670842/intel-core-i9-14900k")
    res = parser.parse(html, "https://www.microcenter.com/product/670842/intel-core-i9-14900k")

    assert res is not None
    assert "Core i9-14900K" in res.title
    assert res.price == 549.99
    assert res.original_price == 599.99
    assert res.currency == "USD"
    assert res.in_stock is True


def test_target_fixture_regression():
    html = read_fixture("target.html")
    parser = get_parser_for_url("https://www.target.com/p/apple-ipad-10-9-inch/-/A-86782435")
    res = parser.parse(html, "https://www.target.com/p/apple-ipad-10-9-inch/-/A-86782435")

    assert res is not None
    assert "Apple iPad" in res.title
    assert res.price == 349.00
    assert res.currency == "USD"
    assert res.in_stock is True


def test_flipkart_fixture_regression():
    html = read_fixture("flipkart.html")
    parser = get_parser_for_url("https://www.flipkart.com/sony-wh-1000xm5/p/itm12345")
    res = parser.parse(html, "https://www.flipkart.com/sony-wh-1000xm5/p/itm12345")

    assert res is not None
    assert "WH-1000XM5" in res.title
    assert res.price == 26990.0
    assert res.original_price == 34990.0
    assert res.currency == "INR"


def test_sephora_fixture_regression():
    html = read_fixture("sephora.html")
    parser = get_parser_for_url("https://www.sephora.com/product/sauvage-eau-de-parfum-P427618")
    res = parser.parse(html, "https://www.sephora.com/product/sauvage-eau-de-parfum-P427618")

    assert res is not None
    assert "Sauvage" in res.title
    assert res.price == 145.00
    assert res.currency == "USD"
    assert res.in_stock is True
