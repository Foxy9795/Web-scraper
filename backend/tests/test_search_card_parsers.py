"""Search-card parsers: B&H splits its price over two nodes, and Amazon's bare "$" is not always US dollars."""
import asyncio

import pytest

from app.scraper import search_scrapers as ss

BH_CARD = """
<html><body><div data-selenium="miniProductPage">
  <a data-selenium="miniProductPageProductNameLink" href="/c/product/1952297-REG/asus_dual_rtx5060ti_o16g.html">
    <span data-selenium="miniProductPageName">ASUS GeForce RTX 5060 Ti Dual OC 16GB Graphics Card</span></a>
  <span data-selenium="uppedDecimalPrice"><span data-selenium="uppedDecimalPriceFirst">$1,799</span><sup data-selenium="uppedDecimalPriceSecond">99</sup></span>
  <span data-selenium="stockStatus">%s</span>
</div></body></html>
"""


class _Resp:
    status_code = 200

    def __init__(self, text):
        self.text = text


class _Session:
    def __init__(self, html):
        self.html = html

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, *a, **k):
        return _Resp(self.html)


def _bh(monkeypatch, stock):
    monkeypatch.setattr(ss, "AsyncSession", lambda **k: _Session(BH_CARD % stock))
    return asyncio.run(ss.search_bhphoto_live("asus 5060 ti"))


def test_bh_price_is_whole_plus_cents(monkeypatch):
    items = _bh(monkeypatch, "In Stock")
    assert len(items) == 1
    assert items[0]["price"] == 1799.99 and items[0]["currency"] == "USD" and items[0]["in_stock"] is True
    assert items[0]["url"] == "https://www.bhphotovideo.com/c/product/1952297-REG/asus_dual_rtx5060ti_o16g.html"


def test_bh_backorder_is_not_in_stock(monkeypatch):
    assert _bh(monkeypatch, "Backordered")[0]["in_stock"] is False


@pytest.mark.parametrize("domain,text,expected", [
    ("amazon.ca", "$1,119.99", "CAD"),
    ("amazon.com", "$1,154.68", "USD"),
    ("amazon.com.au", "$900.00", "AUD"),
    ("amazon.de", "INR 81,154.92", "INR"),     # a shopper in India sees the German store priced in rupees
    ("amazon.de", "1.099,00€", "EUR"),
    ("amazon.co.uk", "£899.00", "GBP"),
    ("amazon.in", "₹98,500", "INR"),
])
def test_amazon_card_currency(domain, text, expected):
    assert ss._amazon_card_currency(domain, text) == expected


def test_a_tracked_asin_outranks_a_better_text_match():
    same_asin = {"url": "https://www.amazon.ca/dp/B0F7WB6LSH", "similarity_score": 0.57, "_known_asin": True}
    other = {"url": "https://www.amazon.ca/dp/B0F4DVKSZ4", "similarity_score": 0.86, "_known_asin": False}
    assert ss._rank(same_asin) > ss._rank(other)
    assert ss._asin_of("https://www.amazon.in/ASUS-Dual/dp/B0F7WB6LSH/ref=sr_1_3?x=1") == "B0F7WB6LSH"
    assert ss._asin_of("https://www.bhphotovideo.com/c/product/1952297-REG/x.html") is None
