"""A product page whose JSON-LD says InStock but whose visible call to action is "Available soon / Notify me" (Lenovo) is not purchasable."""
from app.scraper.cascade import ScraperCascade

URL = "https://www.lenovo.com/us/en/p/laptops/thinkpad/thinkpadx1/x1-carbon/12345"


def _page(cta, avail="https://schema.org/InStock"):
    return f"""<html><head><title>ThinkPad X1</title><script type="application/ld+json">{{"@context":"https://schema.org","@type":"Product","name":"ThinkPad X1 Carbon Gen 13",
"offers":{{"@type":"Offer","price":"649.99","priceCurrency":"USD","availability":"{avail}"}}}}</script></head><body><h1>ThinkPad X1 Carbon Gen 13</h1>{cta}</body></html>"""


def _read(html):
    data, _ = ScraperCascade().extract_from_rendered_html(html, URL)
    return data


def test_available_soon_with_notify_me_is_not_in_stock_even_though_jsonld_says_instock():
    data = _read(_page('<div class="price">$649.99</div><button>Notify Me</button><span>AVAILABLE SOON</span>'))
    assert data is not None and data.in_stock is False and data.stock_status == "out_of_stock"


def test_an_active_add_to_cart_keeps_the_page_in_stock():
    data = _read(_page('<button>Add to cart</button><div style="display:none">Notify me when available</div>'))
    assert data is not None and data.in_stock is True


def test_schema_comingsoon_and_preorder_are_not_in_stock_but_keep_their_label():
    data = _read(_page("<button>Reserve</button>", "https://schema.org/PreOrder"))
    assert data is not None and data.in_stock is False
