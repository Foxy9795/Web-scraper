"""Search-card prices: cents drawn apart from dollars must never become a four-digit price."""
import pytest

from app.scraper.search_scrapers import card_price_from_text
from app.scraper.search_page_parser import _price_from_text


@pytest.mark.parametrize("text,expected", [
    ("$16.98", 16.98),
    ("current price $16 98", 16.98),       # superscript-cents layout
    ("$7 67", 7.67),
    ("$1,698.00", 1698.0),
    ("Now $ 12.50 was $20.00", 12.5),
    ("$1.53 10.2 ¢/oz", 1.53),
    ("$1698", None),                       # glued dollars+cents are indistinguishable from USD 1,698: unknown
    ("$16", None),
    ("", None),
])
def test_card_price_needs_the_cents_to_be_shown(text, expected):
    assert card_price_from_text(text) == expected


@pytest.mark.parametrize("text", ["$16 98", "16 98 €", "EUR 12 99"])
def test_generic_card_never_merges_a_cents_group(text):
    got = _price_from_text(text, "shop.example")
    assert got is None or got[0] < 100
