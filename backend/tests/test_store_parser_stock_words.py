"""Store parsers decide out-of-stock from VISIBLE wording with no active cart control, not from any occurrence of a word in the page (advisor finding 2026-11-01)."""
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData
from app.scraper.stores.ebay import EbayParser


def _stock_after_css_fallback(html: str):
    data = ScrapedData(url="https://www.ebay.com/itm/1")
    EbayParser()._parse_css_fallback(BeautifulSoup(html, "html.parser"), data)
    return data.in_stock


def test_ebay_sold_count_and_seller_label_do_not_make_the_item_unavailable():
    html = "<html><body><h1>Camera</h1><span id='prcIsum'>$99.00</span><div>123 sold</div><div>Sold by topseller</div><button id='binBtn_btn'>Buy It Now</button></body></html>"
    assert _stock_after_css_fallback(html) is not False


def test_ebay_ended_listing_is_unavailable():
    html = "<html><body><h1>Camera</h1><p>This listing has ended.</p></body></html>"
    assert _stock_after_css_fallback(html) is False
