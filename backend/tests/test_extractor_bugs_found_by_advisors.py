"""Wrong or lost prices found by reading real store pages (advisor probes of 2026-10-13): each case is a small page that reproduces the page's markup."""
import pytest

from app.scraper.cascade import ScraperCascade
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.trust import is_listing_url

PAD = "<p>A sturdy product description that a real storefront would carry, long enough to look like a page.</p>" * 30


def page(body: str, head: str = "") -> str:
    return f"<html><head><title>Test Product</title>{head}</head><body><h1>Test Product</h1>{body}{PAD}</body></html>"


def ld(block: str) -> str:
    return f'<script type="application/ld+json">{block}</script>'


def test_sub_offers_inherit_the_parent_offers_currency_microsoft_in():
    block = '{"@context":"https://schema.org","@type":"Product","name":"Surface Laptop","offers":{"@type":"AggregateOffer","priceCurrency":"INR","lowPrice":"999","offers":[{"@type":"Offer","price":"999","currency":"INR"}]}}'
    got = extract_schema_jsonld(page("", ld(block)), "https://www.microsoft.com/en-in/d/surface-laptop/abc123")
    assert (got.price, got.currency) == (999.0, "INR")   # was labelled USD


def test_a_three_decimal_structured_price_is_a_decimal_not_a_thousands_group_raymour():
    block = '{"@context":"https://schema.org","@type":"Product","name":"Sofa","offers":{"@type":"Offer","price":"997.450","priceCurrency":"USD"}}'
    got = extract_schema_jsonld(page("", ld(block)), "https://www.raymourflanigan.com/p/sofa-1")
    assert got.price == 997.45   # was 997450.0, then dropped by the ceiling gate


def test_the_crossed_out_old_price_is_not_the_price_magento_hifiman():
    body = ('<div class="price-box"><span class="old-price"><span class="price">$149.00</span></span>'
            '<span class="special-price"><span class="price" id="product-price-123">$109.00</span></span></div><button class="add-to-cart">Add to cart</button>')
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://store.hifiman.com/he400se-planar")
    assert data.price == 109.0


def test_magento_2_marks_the_old_price_on_the_element():
    body = ('<div class="product-info-price"><span data-price-type="oldPrice" class="price-wrapper"><span class="price">$80.00</span></span>'
            '<span data-price-type="finalPrice" class="price-wrapper"><span class="price">$64.00</span></span></div><button class="add-to-cart">Add to cart</button>')
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://shop.example/blue-widget")
    assert data.price == 64.0


def test_a_membership_rate_sentence_is_not_a_price_peloton():
    body = '<p>A Member rate of $155 will be applied at checkout for members only.</p><button class="add-to-cart">Join</button>'
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://www.onepeloton.com/bike")
    assert data is None or not data.price


def test_the_real_price_beside_a_membership_sentence_still_wins():
    body = '<div class="product-price"><span class="price">$1,695</span></div><p>A Member rate of $155 will be applied.</p><button class="add-to-cart">Add to cart</button>'
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://www.onepeloton.com/shop/bike")
    assert data.price == 1695.0


@pytest.mark.parametrize("url", ["https://purple.com/mattresses/rejuvenate-collection", "https://shop.example/women/spring-collections"])
def test_collection_pages_are_listings(url):
    assert is_listing_url(url)


@pytest.mark.parametrize("url", ["https://shop.example/products/vintage-collection-vase-123456", "https://shop.example/p/the-collection-1234567"])
def test_products_that_merely_mention_a_collection_are_not_listings(url):
    assert not is_listing_url(url)


def test_a_next_js_price_hook_is_read_oura():
    body = '<div><span data-cy="product-detail-price">$59</span><button>Add to Cart</button></div>'
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://ouraring.com/store/accessories/oura-ring-4-charger")
    assert data.price == 59.0


def test_the_yuan_shops_are_not_labelled_usd():
    from app.services.currency import infer_currency_from_domain_or_text as infer
    assert infer("world.taobao.com") == "CNY" and infer("detail.tmall.com") == "CNY" and infer("jd.com") == "CNY"
    assert infer("amazon.com") == "USD" and infer("shop.example.in") == "INR"


def test_a_product_page_under_a_product_marker_is_not_a_listing_even_if_its_name_ends_in_collection():
    assert not is_listing_url("https://www.potterybarn.com/products/marina-modular-media-collection/")
    assert is_listing_url("https://purple.com/mattresses/rejuvenate-collection")


def test_a_price_followed_by_free_delivery_is_still_a_price():
    body = '<div class="buy"><b>£49.99</b> Free delivery</div><button class="add-to-cart">Add to basket</button>'
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://shop.example/p/blue-kettle-123456")
    assert data is not None and data.price == 49.99


def test_only_whole_class_tokens_mark_a_crossed_out_price():
    from bs4 import BeautifulSoup
    from app.scraper.price_sanitizer import UniversalPriceSanitizer as S
    soup = BeautifulSoup('<span class="gold-price">$50</span><span class="old-price">$80</span><span class="household-price">$9</span>', "html.parser")
    gold, old, house = soup.find_all("span")
    assert not S.is_strikethrough_node(gold) and S.is_strikethrough_node(old) and not S.is_strikethrough_node(house)


def test_dot_thousands_currencies_keep_their_thousands():
    from app.scraper.base_parser import parse_numeric_price
    assert parse_numeric_price("299.000", "IDR", "shop.co.id", "jsonld") == 299000.0
    assert parse_numeric_price("997.450", "USD", "shop.example", "jsonld") == 997.45


def test_a_disabled_data_cy_add_to_cart_button_is_purchase_evidence_oura():
    """Oura's store page (seen from India) ships the cart button DISABLED ("Available in India at ...") and no JSON-LD; the stated price is still the product's."""
    body = ('<section data-cy="carousel-product-content"><h1>Oura Ring Gen3 Charger</h1>'
            '<span data-cy="sormus-price"><span data-cy="product-detail-price">$59</span></span>'
            '<button data-cy="add-to-cart-button" disabled="" type="button"><span>Add to Cart</span></button></section>')
    data, _tag = ScraperCascade().extract_from_rendered_html(page(body), "https://ouraring.com/store/accessories/oura-ring-3-charger")
    assert data is not None and data.price == 59.0 and data.currency == "USD"


def test_a_category_page_of_data_cy_cart_buttons_is_still_a_listing():
    """The new cart-button pattern must not turn a tile grid into a product page: five or more controls with no product markup is a listing."""
    from app.scraper.page_type import looks_like_listing
    tiles = "".join(f'<div class="tile"><span class="price">${10 + i}</span><button data-cy="add-to-cart-button">Add to Cart</button></div>' for i in range(8))
    assert looks_like_listing(page(tiles), "https://shop.example/store/accessories")
    data, _tag = ScraperCascade().extract_from_rendered_html(page(tiles), "https://shop.example/store/accessories")
    assert data is None or data.price is None
