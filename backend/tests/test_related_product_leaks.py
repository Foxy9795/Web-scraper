"""Phase 2: a related/recommended product's price must never become the page product's price."""
import pytest
from bs4 import BeautifulSoup

from app.scraper.cascade import ScraperCascade
from app.scraper.price_sanitizer import RELATED_CONTAINER_KEYWORDS, UniversalPriceSanitizer, strip_related_containers
from app.scraper.stores import get_parser_for_url

URL = "https://www.example-shop.com/p/linen-shirt-navy"
CLASSES = [
    "related-products", "recommendations", "carousel", "also-viewed", "product-recs", "swiper-slide", "similar-items",
    "recently-viewed", "upsell", "cross-sell", "you-may-like", "recommended",
]


def _page(cls, carousel_first=True):
    car = f'<section class="{cls}"><h2>You may also like</h2><div class="card"><a>Cheap Socks</a><span class="price">$4.99</span></div></section>'
    main = '<div class="product-info"><h1>Linen Shirt Navy</h1><span class="price">$59.00</span><button>Add to cart</button></div>'
    return f"<html><body>{car + main if carousel_first else main + car}</body></html>"


def _extract(html):
    return ScraperCascade()._extract_product_from_html(html, URL, "example-shop.com", get_parser_for_url(URL), "L1_HTTPX")[0]


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("carousel_first", [True, False])
def test_main_price_wins_over_recommendation_block(cls, carousel_first):
    data = _extract(_page(cls, carousel_first))
    assert data is not None and data.price == 59.0


@pytest.mark.parametrize("cls", CLASSES)
def test_page_with_only_a_recommendation_price_has_no_price(cls):
    html = (f'<html><head><title>Linen Shirt Navy</title></head><body><h1>Linen Shirt Navy</h1>'
            f'<section class="{cls}"><div class="card"><a>Cheap Socks</a><span class="price">$4.99</span></div></section></body></html>')
    data = _extract(html)
    assert data is None or not data.price


def test_embedded_json_price_of_another_product_is_ignored():
    other = '<html><body><h1>Linen Shirt Navy</h1><button>Add to cart</button><script>var recs=[{"name":"Cheap Socks","price":4.99}];</script></body></html>'
    assert (_extract(other) is None) or not _extract(other).price
    own = '<html><body><h1>Linen Shirt Navy</h1><button>Add to cart</button><script>var p={"name":"Linen Shirt Navy","price":59.0};</script></body></html>'
    assert _extract(own).price == 59.0
    # A nameless number in some script is no longer trusted (an accessory carousel's {"salePrice": 2499} was read as a phone's price);
    # only Shopify's own variant JSON is accepted without a name next to it.
    nameless = '<html><body><h1>Linen Shirt Navy</h1><button>Add to cart</button><script>var p={"price":59.0};</script></body></html>'
    assert (_extract(nameless) is None) or not _extract(nameless).price


def test_strip_related_containers_keeps_page_wrappers():
    html = '<html><body class="template-product related-theme"><main class="recommended-layout"><span class="price">$59</span></main><div class="carousel"><span class="price">$5</span></div><footer><span>$1</span></footer></body></html>'
    clean = strip_related_containers(BeautifulSoup(html, "lxml"))
    text = clean.get_text(" ", strip=True)
    assert "$59" in text and "$5" not in text.replace("$59", "") and "$1" not in text


def test_disqualified_node_and_strip_share_one_keyword_list():
    assert "also-viewed" in RELATED_CONTAINER_KEYWORDS and "carousel" in RELATED_CONTAINER_KEYWORDS
    soup = BeautifulSoup('<div class="also-viewed"><span class="price">$4.99</span></div>', "lxml")
    assert UniversalPriceSanitizer.is_disqualified_node(soup.select_one(".price"))
