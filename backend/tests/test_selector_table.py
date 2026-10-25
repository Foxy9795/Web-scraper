"""stores/selector_table.py: per-domain CSS price selectors; trimmed copy of a rendered Lazada Philippines product page."""
from app.scraper.stores import get_parser_for_url
from app.scraper.stores.selector_table import SELECTOR_TABLE

LAZADA_URL = "https://www.lazada.com.ph/products/kids-education-learning-computer-tablet-i5067912676.html"
LAZADA_HTML = (
    '<html><head><title>Kids Education Tablet | Lazada</title></head><body><h1>Kids Education Tablet</h1>'
    '<div class="pdp-v2-product-price-content"><div class="pdp-v2-product-price-content-salePrice"><span class="pdp-v2-product-price-content-salePrice-amount">₱168.00</span></div>'
    '<div class="pdp-v2-product-price-content-originalPrice"><span class="pdp-v2-product-price-content-originalPrice-amount">₱269.00</span></div></div>'
    '</body></html>'
)


def test_lazada_ph_price_and_list_price_from_the_buy_box():
    d = get_parser_for_url(LAZADA_URL).parse(LAZADA_HTML, LAZADA_URL)
    assert d.price == 168.0 and d.original_price == 269.0 and d.currency == "PHP" and d.title == "Kids Education Tablet"
    assert d.winning_selector.startswith("css:")


def test_a_price_inside_a_related_products_block_is_not_taken():
    html = ('<html><body><h1>X</h1><div class="recommendations carousel"><span class="pdp-v2-product-price-content-salePrice-amount">₱99.00</span></div></body></html>')
    d = get_parser_for_url(LAZADA_URL).parse(html, LAZADA_URL)
    assert not d.price


def test_every_table_domain_is_registered():
    for domain in SELECTOR_TABLE:
        assert get_parser_for_url(f"https://www.{domain}/x").price_selector == SELECTOR_TABLE[domain][0]


OY_URL = "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000121637"
OY_HTML = ('<html><body><main><div class="page_right-section__simsA"><h3>Hand cream 50ml</h3><button class="GoodsDetailInfo_btn-benefits__3Ytbz">'
           '<span data-qa-name="text-product-discount-price"><span>8,400</span><span>원 </span></span></button></div></main></body></html>')


def test_oliveyoung_krw_price_and_hashed_css_module_classes_are_not_related_blocks():
    d = get_parser_for_url(OY_URL).parse(OY_HTML, OY_URL)
    assert d.price == 8400.0 and d.currency == "KRW"   # 'sims' inside 'page_right-section__simsA' is not the related-items keyword


def test_a_from_price_with_a_tilde_is_not_taken():
    d = get_parser_for_url(OY_URL).parse(OY_HTML.replace("<span>8,400</span><span>원 </span>", "<span>17,000</span><span>원 ~</span>"), OY_URL)
    assert not d.price
