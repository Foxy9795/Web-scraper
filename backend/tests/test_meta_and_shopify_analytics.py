"""
Two product-page shapes that carried a price yet produced nothing.

The HTML under tests/fixtures/html/{meta_tags,embedded_state}/ is REAL saved storefront markup, cut to the pieces that matter (every kept piece is
copied verbatim):

* Mercari item page (a Next.js app): the price is only in `<meta name="product:price:amount" content="300">` + `<meta name="product:price:currency">`.
  The Next.js metadata API writes `name=`, the OpenGraph convention is `property=`; both spell the same tag. The page states no availability, so
  stock must stay unknown, and the currency is the JPY the page says (the .com / unknown-country default would have been USD).
* Gymshark's checkout-domain copy of a product page (Shopify): no <title>, no og:title, no JSON-LD, no <h1>. The price was found, but the page had
  no title and the trust gate (rightly) rejects an untitled record. Shopify's own analytics block names the product; it is used only for the
  product whose URL is the requested one and only when it states the price that was found.
"""
from pathlib import Path

from app.scraper.base_parser import _without_site_name
from app.scraper.cascade import ScraperCascade
from app.scraper.shopify_analytics import analytics_title_for_price, product_handle

FIXTURES = Path(__file__).parent / "fixtures" / "html"
MERCARI = "https://jp.mercari.com/item/m54293789933"
GYMSHARK = "https://gymshark.com/products/gymshark-700ml-bottle-bottles-black-aw26"
GYMSHARK_TITLE = "Gymshark 700ml Metal Insulated Straw Bottle - Black"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _extract(html: str, url: str):
    data, _layer = ScraperCascade().extract_from_rendered_html(html, url)
    return data


# ── Mercari: <meta name="product:price:amount"> ────────────────────────────────────────────────────────────────────────────────────────────────

def test_mercari_item_price_from_name_attribute_meta_tags():
    data = _extract(_fixture("meta_tags/mercari_item_name_attribute_product_price.html"), MERCARI)
    assert data is not None
    assert data.price == 300.0
    assert data.currency == "JPY"
    assert data.title == "カーズ2 ミニカー ラウール・サルール"   # the og:title minus its " by メルカリ" site suffix
    assert data.in_stock_known is False                          # the page does not state availability; the price is not evidence of stock


def test_property_attribute_meta_tags_still_work():
    html = _fixture("meta_tags/mercari_item_name_attribute_product_price.html").replace('name="product:price:', 'property="product:price:')
    data = _extract(html, MERCARI)
    assert data is not None and data.price == 300.0 and data.currency == "JPY"


def test_by_site_name_suffix_is_removed_only_when_it_is_the_pages_own_site_name():
    assert _without_site_name("Item by Mercari", "Mercari") == "Item"
    assert _without_site_name("Widget by Acme Tools", "Acme") == "Widget by Acme Tools"   # "Acme" is not the whole trailing name
    assert _without_site_name("by Mercari", "Mercari") == "by Mercari"                    # never strips the title down to nothing
    assert _without_site_name("Terry Bucket Hat | Brooklinen", "Brooklinen") == "Terry Bucket Hat | Brooklinen"   # separator suffixes are not touched
    assert _without_site_name("Terry Bucket Hat", "") == "Terry Bucket Hat"


# ── Gymshark: Shopify analytics names the product ──────────────────────────────────────────────────────────────────────────────────────────────

def test_shopify_page_without_any_heading_is_named_by_the_analytics_block():
    data = _extract(_fixture("embedded_state/gymshark_checkout_domain_shopify_analytics_only.html"), GYMSHARK)
    assert data is not None
    assert (data.price, data.currency) == (32.0, "USD")
    assert data.title == GYMSHARK_TITLE


def test_analytics_title_needs_the_urls_own_product_handle():
    html = _fixture("embedded_state/gymshark_checkout_domain_shopify_analytics_only.html")
    assert analytics_title_for_price(html, GYMSHARK, 32.0) == GYMSHARK_TITLE
    assert analytics_title_for_price(html, "https://gymshark.com/products/some-other-product", 32.0) is None
    assert analytics_title_for_price(html, "https://gymshark.com/collections/bottles", 32.0) is None
    # a locale / collection prefix does not change which product it is
    assert analytics_title_for_price(html, "https://uk.gymshark.com/collections/x/products/Gymshark-700ml-Bottle-Bottles-Black-AW26?v=1", 32.0) == GYMSHARK_TITLE


def test_analytics_title_is_not_attached_to_a_price_the_block_does_not_state():
    html = _fixture("embedded_state/gymshark_checkout_domain_shopify_analytics_only.html")
    assert analytics_title_for_price(html, GYMSHARK, 4.99) is None


def test_product_handle():
    assert product_handle("https://shop.example.com/en-gb/products/Blue-Mug?variant=1") == "blue-mug"
    assert product_handle("https://shop.example.com/pages/about") is None
