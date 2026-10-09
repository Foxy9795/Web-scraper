"""DOM prices on listing-shaped pages (category / series / editorial) are not product prices."""
from app.scraper import page_type
from app.scraper.trust import is_listing_url

TILE = '<div class="tile"><a href="/p/{i}">Card {i}</a><span class="price">₹{p}</span><button class="add-to-cart">Add to cart</button></div>'


def test_many_buy_buttons_without_product_markup_is_a_listing():
    html = "<html><body><h1>RX 6000 series</h1>" + "".join(TILE.format(i=i, p=10000 + i) for i in range(8)) + "</body></html>"
    assert page_type.looks_like_listing(html)


def test_product_page_with_a_small_carousel_is_not_a_listing():
    html = "<html><body><h1>Radeon RX 6600</h1><span class='price'>₹21,000</span><button id='add-to-cart'>Add to cart</button>" \
        + "".join(TILE.format(i=i, p=9000 + i) for i in range(2)) + "</body></html>"
    assert not page_type.looks_like_listing(html)


def test_product_markup_wins_over_button_count():
    html = '<html><head><script type="application/ld+json">{"@type":"Product","name":"X"}</script></head><body>' \
        + "".join(TILE.format(i=i, p=1) for i in range(9)) + "</body></html>"
    assert not page_type.looks_like_listing(html)


def test_editorial_and_set_urls_are_listings():
    assert is_listing_url("https://www.breuninger.com/de/editorial/beauty/beauty-trends-gua-sha/")
    assert is_listing_url("https://www.farfetch.com/in/sets/new-in-this-week-eu-women.aspx")
    assert not is_listing_url("https://www.example.com/products/blog-notebook-a5")


def test_product_id_urls_declare_a_product():
    assert page_type.url_declares_product("https://www.hopscotch.in/products/15172/boys-sherwani")
    assert page_type.url_declares_product("https://www.croma.com/apple-iphone-16/p/309676")
    assert not page_type.url_declares_product("https://www.shoppersstop.com/fragrance/c-2082")
    assert not page_type.url_declares_product("https://www.example.com/products/summer-dresses")
    assert not page_type.url_declares_product("https://www.example.com/blog/2026/09/our-story")
