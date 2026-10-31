import pytest
from bs4 import BeautifulSoup

from app.scraper.rating_text import card_rating, parse_count, rating_and_count
from app.scraper.search_page_parser import parse_search_page


@pytest.mark.parametrize("text,expected", [("1,234", 1234), ("1.2K", 1200), ("3 M", 3_000_000), ("12", 12), ("abc", None), ("0", None)])
def test_parse_count(text, expected):
    assert parse_count(text) == expected


def test_rating_and_count_from_label():
    assert rating_and_count("4.5 out of 5 Stars. 1,234 reviews") == (4.5, 1234)
    assert rating_and_count("4,5 von 5 Sternen") == (4.5, None)
    assert rating_and_count("no rating here") == (None, None)
    assert rating_and_count("7 out of 5") == (None, None)       # outside 0-5 is not a rating


def test_card_rating_reads_aria_and_never_invents():
    soup = BeautifulSoup('<div><a aria-label="4.6 out of 5 stars, rating details"></a><a aria-label="2,310 ratings"></a></div>', "lxml")
    assert card_rating(soup.div) == (4.6, 2310)
    bare = BeautifulSoup("<div><span>Nice mug</span></div>", "lxml")
    assert card_rating(bare.div) == (None, None)


def test_jsonld_aggregate_rating_reaches_the_item():
    html = """<html><body><script type="application/ld+json">
    {"@type":"Product","name":"Black Cotton Shirt","url":"https://shop.example/products/black-shirt",
     "offers":{"price":"19.99","priceCurrency":"USD"},"aggregateRating":{"ratingValue":"4.4","reviewCount":"87"}}</script>""" + "<p>" + "padding " * 80 + "</p></body></html>"
    items = parse_search_page(html, "https://shop.example/search?q=black", "shop.example", "black", 24)
    assert items and items[0]["rating"] == 4.4 and items[0]["review_count"] == 87
