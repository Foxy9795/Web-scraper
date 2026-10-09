"""Bank / cashback promotion amounts are never the selling price (Apple India's "Get ₹4000 instant cashback" banner was read as the price)."""
from app.scraper.adaptive_locator import adaptive_locator
from app.scraper.schemer_extractor import PRICE_SPAN_PATTERN, SchemerExtractor

PROMO_ONLY = """<html><head><title>Apple Watch Series 12</title></head><body><h1>Apple Watch Series 12</h1>
<div class="ribbon"><p>Get ₹4000 instant cashback on Apple Watch Series 12 with eligible American Express cards.
Minimum transaction value of ₹10001 applies.</p></div></body></html>"""


def test_schemer_reads_whole_numbers():
    assert PRICE_SPAN_PATTERN.search("Price ₹4000 today").group(1) == "4000"
    assert PRICE_SPAN_PATTERN.search("₹1,49,900").group(1) == "1,49,900"


def test_schemer_ignores_promotion_amounts():
    assert SchemerExtractor().extract(PROMO_ONLY, "https://www.apple.com/in/apple-watch-series-12/", "apple.com") is None


def test_adaptive_locator_ignores_promotion_amounts():
    data = adaptive_locator.extract_product_data(PROMO_ONLY, "https://www.apple.com/in/apple-watch-series-12/", "apple.com")
    assert data is None or data.price not in (4000.0, 10001.0, 400.0)


def test_real_price_next_to_a_promo_still_reads():
    html = PROMO_ONLY.replace("</body>", '<span class="price">₹46,900</span></body>')
    data = SchemerExtractor().extract(html, "https://www.apple.com/in/apple-watch-series-12/", "apple.com")
    assert data is not None and data.price == 46900.0
