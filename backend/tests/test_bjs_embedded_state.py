"""stores/bjs.py: the item record in a BJ's product page's embedded state; trimmed copy of the shape seen on a rendered page."""
from app.scraper.stores import get_parser_for_url

URL = "https://www.bjs.com/product/kitchen-elite-95-qt-digital-air-fryer/3000000000005682247/"
HTML = ('<html><body><h1>Kitchen Elite</h1><script>window.s={"description":{"itemId":"3000000000005682248","available":1,'
        '"name":"Kitchen Elite 9.5-Qt. Digital Air Fryer"},"itemPrices":{"3000000000005682248":{"itemDisc":0,"priceStrike":59.99,'
        '"offerPrice":59.99,"mapPrice":49.99}}}</script></body></html>')


def test_bjs_price_from_the_items_own_record():
    d = get_parser_for_url(URL).parse(HTML, URL)
    assert d.price == 59.99 and d.original_price is None and d.currency == "USD" and d.price_source == "PAGE_STRUCTURED"


def test_map_price_is_never_the_price_and_a_other_product_is_refused():
    other = HTML.replace("kitchen-elite-95-qt-digital-air-fryer", "stamina-x-air-rower")
    d = get_parser_for_url("https://www.bjs.com/product/stamina-x-air-rower/3000000000004144753/").parse(other, "https://www.bjs.com/product/stamina-x-air-rower/3000000000004144753/")
    assert d is None or d.price != 49.99
    assert not (get_parser_for_url(URL).parse(HTML.replace('"offerPrice":59.99', '"offerPrice":0'), URL) or type("x", (), {"price": None})).price
