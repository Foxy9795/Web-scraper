import pytest

from app.scraper.stores import get_parser_for_url
from app.scraper.stores.amazon_us import AmazonUSParser
from app.scraper.stores.amazon_in import AmazonINParser


@pytest.mark.parametrize("host", ["amazon.ae", "amazon.sa", "amazon.nl", "amazon.com.br", "amazon.com.mx", "amazon.sg", "amazon.com.au", "amazon.fr", "amazon.it", "amazon.es"])
def test_every_amazon_storefront_uses_the_amazon_parser(host):
    p = get_parser_for_url(f"https://www.{host}/dp/B0CTD76W9C")
    assert isinstance(p, AmazonUSParser)
    assert p.domain == host


def test_amazon_in_keeps_its_own_parser_and_other_stores_stay_generic():
    assert isinstance(get_parser_for_url("https://www.amazon.in/dp/B0CTD76W9C"), AmazonINParser)
    assert not isinstance(get_parser_for_url("https://www.amazonbasics.example/x"), AmazonUSParser)
