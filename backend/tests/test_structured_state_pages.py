"""
Product pages that carry structured data or embedded state with a price, yet used to give nothing (or a wrong price).

The HTML under tests/fixtures/html/{page_type,embedded_state}/ is REAL saved storefront markup, cut to the pieces that matter (every kept piece
is copied verbatim; Purplle's tile grid has its <img> and <svg> tags removed for size). Each test names the page-shape that failed:

* an FAQPage block on a product page made the page "non-product" (Newegg, Williams-Sonoma)
* the repeated add-to-cart control (sticky bar, modal, pickup form) made a PDP look like a listing (Wayfair, The Toy Shop, Best Buy Canada)
* a Sponsored tile above the buy box offered ANOTHER product's price (Wayfair)
* a feature-flag class containing "recommendations" on the element that wraps the whole product stripped the product (Converse)
* a money OBJECT {"number": "65.00", ...} was stringified into 6500 (Concept2)
* JSON assigned inside an ordinary script, with the name and the price in different records (ASOS)
* a shipping-promotion threshold was read as the price (NordicTrack: "FREE SHIPPING (UP TO $249 VALUE)")
* a category page rendered as a grid of tiles (Purplle) must stay price-less
"""
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from app.scraper import embedded_by_id, page_type
from app.scraper.cascade import ScraperCascade
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
from app.scraper.price_sanitizer import UniversalPriceSanitizer, is_promo_amount, sole_product_scope, strip_related_containers
from app.scraper.trust import clean_title_text

FIXTURES = Path(__file__).parent / "fixtures" / "html"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _extract(name: str, url: str):
    data, _layer = ScraperCascade().extract_from_rendered_html(_fixture(name), url)
    return data


NEWEGG = "https://www.newegg.com/lasko-2004w-clip-fan/p/N82E16803005663"
WILLIAMS_SONOMA = "https://www.williams-sonoma.com/products/kim-seybert-botanical-spray-napkin-rings/"
WAYFAIR = "https://www.wayfair.com/decor-pillows/pdp/red-barrel-studio-potted-basil-4-piece-wrapped-canvas-painting-set-w006238502.html"
TOYSHOP = "https://www.thetoyshop.com/shop-by-age/6-year-olds/Jenga-Classic-Stacking-Game/p/091876"
BESTBUY_CA = "https://www.bestbuy.ca/en-ca/product/belkin-soundform-isolate-over-ear-noise-cancelling-true-wireless-headphones-black/19178563"
CONVERSE = "https://www.converse.com/de/shop/p/go-2-backpack-unisex/MA5665.html"
CONCEPT2 = "https://www.concept2.com/product/20"
ASOS = "https://www.asos.com/pullbear/pullbear-basic-short-sleeve-cotton-t-shirt-in-blue-white/prd/210700183"
NORDICTRACK = "https://www.nordictrack.com/product/bundle-scxl-rw900"
PURPLLE = "https://www.purplle.com/body/hair-removal-shaving/hair-removal-cream-powders"


# ── real pages ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_newegg_product_page_with_faqpage_block_is_priced():
    data = _extract("page_type/newegg_pdp_with_faqpage.html", NEWEGG)
    assert data is not None and data.price == 30.99 and data.currency == "USD"
    assert "Clip Fan" in data.title


def test_williams_sonoma_product_page_with_faqpage_block_is_priced():
    data = _extract("page_type/williams_sonoma_pdp_with_faqpage.html", WILLIAMS_SONOMA)
    assert data is not None and data.price == 129.95 and data.currency == "USD"


def test_wayfair_takes_the_buy_box_price_not_the_sponsored_tile_above_it():
    html = _fixture("page_type/wayfair_pdp_sponsored_tile_and_repeated_buy_buttons.html")
    assert "$349.99" in html and "Sponsored" in html                      # the ad tile is really there ...
    data = _extract("page_type/wayfair_pdp_sponsored_tile_and_repeated_buy_buttons.html", WAYFAIR)
    assert data is not None and data.price == 91.99 and data.currency == "USD"   # ... and its price is not the product's


def test_wayfair_repeated_buy_buttons_are_a_listing_only_without_the_product_url():
    html = _fixture("page_type/wayfair_pdp_sponsored_tile_and_repeated_buy_buttons.html")
    assert page_type.looks_like_listing(html) is True       # six buy controls and no product markup, judged on the markup alone
    assert page_type.looks_like_listing(html, WAYFAIR) is False   # the URL names one product id: .../pdp/<slug>-w006238502.html


def test_toyshop_price_is_pounds_and_hidden_sold_out_text_is_not_a_stock_reading():
    html = _fixture("page_type/thetoyshop_pdp_hidden_sold_out_notice.html")
    assert "sold out" in html.lower()                       # the hidden (display:none) notice is in the page
    data = _extract("page_type/thetoyshop_pdp_hidden_sold_out_notice.html", TOYSHOP)
    assert data is not None and data.price == 12.0
    assert data.currency == "GBP"                           # "£12.00" is printed beside the price on a .com store
    assert data.stock_status == "unknown"                   # a hidden template said "sold out"; nothing visible stated the stock


def test_bestbuy_ca_product_page_with_modal_copies_of_the_buy_button():
    html = _fixture("page_type/bestbuy_ca_pdp_repeated_add_to_cart.html")
    assert page_type.looks_like_listing(html) is True
    data = _extract("page_type/bestbuy_ca_pdp_repeated_add_to_cart.html", BESTBUY_CA)
    assert data is not None and data.price == 49.99 and data.currency == "CAD"


def test_converse_product_scope_with_recommendations_feature_flag_class_keeps_its_price():
    html = _fixture("page_type/converse_de_microdata_product_scope.html")
    assert "pdp-main__recommendations-with-scrollbars-enabled" in html
    data = _extract("page_type/converse_de_microdata_product_scope.html", CONVERSE)
    assert data is not None and data.price == 45.0
    assert data.currency == "EUR"                           # itemprop=priceCurrency, not the .com domain's USD
    assert data.title == "Go 2 Backpack"                    # the page's <title> starts with a zero-width space


def test_concept2_money_object_price_is_65_not_6500():
    data = _extract("embedded_state/concept2_money_object_price.html", CONCEPT2)
    assert data is not None and data.price == 65.0 and data.currency == "USD"
    assert data.title == "Dynamic Link"


def test_asos_price_and_name_come_from_two_records_of_the_same_product_id():
    data = _extract("embedded_state/asos_stock_price_response.html", ASOS)
    assert data is not None and data.price == 9.99 and data.currency == "GBP"
    assert data.title.startswith("Pull&Bear Basic short sleeve cotton t-shirt")
    assert data.stock_status == "unknown"                   # the price record is used for the price only (embedded app state never proves stock)


def test_nordictrack_free_shipping_value_is_not_a_price():
    html = _fixture("page_type/nordictrack_shipping_banner_only.html")
    assert "UP TO $249 VALUE" in html
    assert _extract("page_type/nordictrack_shipping_banner_only.html", NORDICTRACK) is None


def test_purplle_category_tile_grid_stays_without_a_price():
    html = _fixture("page_type/purplle_category_tile_grid.html")
    assert page_type.looks_like_listing(html, PURPLLE) is True
    data = _extract("page_type/purplle_category_tile_grid.html", PURPLLE)
    assert data is None or not data.price


# ── page_type gate ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

FAQ = '<script type="application/ld+json">{"@type":"FAQPage","mainEntity":[]}</script>'


def test_bare_faqpage_page_is_still_not_a_product():
    assert page_type.declares_non_product_page(FAQ)
    assert page_type.declares_non_product_page(FAQ, "https://help.example.com/faq/shipping")
    assert page_type.declares_non_product_page(FAQ + '<meta property="og:title" content="Shipping questions">', "https://example.com/p/faq")  # "p" without an id


def test_faqpage_next_to_product_evidence_is_not_a_non_product_declaration():
    assert not page_type.declares_non_product_page(FAQ + '<meta property="og:type" content="og:product">')
    assert not page_type.declares_non_product_page(FAQ + '<div itemscope itemtype="https://schema.org/Product"><span itemprop="price" content="12.00"></span></div>')
    assert not page_type.declares_non_product_page(FAQ, "https://www.newegg.com/some-item/p/N82E16803005663")


def test_faqpage_on_a_grid_of_priced_tiles_stays_a_category_page():
    # itemprop=price alone proves nothing (every tile of a category page has one), and a year in a campaign slug is not a product id
    tiles = "".join(f'<li itemscope itemtype="https://schema.org/Product"><span itemprop="price" content="{10 + i}.00"></span></li>' for i in range(6))
    assert page_type.declares_non_product_page(FAQ + '<span itemprop="price" content="12.00"></span>')
    assert page_type.declares_non_product_page(FAQ + tiles, "https://shop.example.com/widgets/all")
    assert page_type.declares_non_product_page(FAQ, "https://shop.example.com/products/spring-sale-2024")
    assert not page_type.declares_non_product_page(FAQ, "https://shop.example.com/products/spring-sale-20241")


def test_year_in_a_campaign_slug_is_not_a_product_id_where_the_url_overrides_a_listing():
    assert page_type.url_declares_product("https://shop.example.com/products/spring-sale-2024")                   # loose: enough as weak evidence of a PDP
    assert not page_type.url_declares_product("https://shop.example.com/products/spring-sale-2024", strict=True)
    assert page_type.url_declares_product("https://shop.example.com/p/1234", strict=True)                         # a four-digit id that is not a year
    assert page_type.url_declares_product(WAYFAIR, strict=True) and page_type.url_declares_product(TOYSHOP, strict=True) and page_type.url_declares_product(BESTBUY_CA, strict=True)
    tiles = "".join(f'<div class="card"><a href="/x/{i}">Widget {i}</a><span class="price">${10 + i}.00</span><button class="add-to-cart">Add to cart</button></div>' for i in range(6))
    campaign = f"<html><head><title>Spring sale</title></head><body><h1>Spring sale</h1>{tiles}</body></html>"
    assert page_type.looks_like_listing(campaign, "https://shop.example.com/products/spring-sale-2024")
    data, _ = ScraperCascade().extract_from_rendered_html(campaign, "https://shop.example.com/products/spring-sale-2024")
    assert data is None or not data.price      # the first tile's price must not become "the" price


def test_article_collection_and_item_list_declarations_are_not_weakened_by_a_product_url():
    product_url = "https://www.example.com/products/12345/blue-widget"
    for block in ('{"@type":"Article"}', '{"@type":"BlogPosting"}', '{"@type":"CollectionPage"}', '{"@type":"ItemList","itemListElement":[]}'):
        assert page_type.declares_non_product_page(f'<script type="application/ld+json">{block}</script>', product_url), block


def test_url_declares_product_for_slug_then_numeric_id_shape():
    assert page_type.url_declares_product(BESTBUY_CA)
    assert page_type.url_declares_product("https://www.example.com/en/product/blue-widget/1234567")
    assert not page_type.url_declares_product("https://www.example.com/en/product/blue-widget")             # no id
    assert not page_type.url_declares_product("https://www.example.com/en/category/blue-widgets/1234567")   # not a product marker
    assert not page_type.url_declares_product("https://www.example.com/en/product/blue-widget/12")          # too short to be an id


def _tiles(n, with_buttons=0):
    tile = '<div class="tile"><a href="/product/item-{i}">Item {i}</a><span>MRP ₹{m}</span><span>₹{p}</span></div>'
    body = "".join(tile.format(i=i, m=200 + i, p=150 + i) for i in range(n))
    buttons = "<button>Add to Cart</button>" * with_buttons
    return f"<html><body><h1>Hair removal</h1>{body}{buttons}</body></html>"


def test_grid_of_product_tiles_is_a_listing_without_any_buy_buttons():
    assert page_type.looks_like_listing(_tiles(7), "https://shop.example.com/body/hair-removal")
    assert not page_type.looks_like_listing(_tiles(3), "https://shop.example.com/body/hair-removal")           # too few tiles
    assert not page_type.looks_like_listing(_tiles(7), "https://shop.example.com/product/hair-removal-12345")   # the URL names one product


def test_tile_grid_in_header_and_footer_menus_does_not_count():
    menu = "".join(f'<a href="/product/item-{i}">Item {i} ₹{i + 100}</a>' for i in range(12))
    html = f"<html><body><header>{menu}</header><h1>Blue widget</h1><span class='price'>₹499</span><button>Add to Cart</button></body></html>"
    assert not page_type.looks_like_listing(html, "https://shop.example.com/widgets/blue")


def test_disabled_add_to_cart_form_counts_as_product_evidence_but_not_as_a_second_control():
    form = '<form class="comp-add-to-cart"><button type="submit" disabled>Add to Cart</button></form>'
    assert page_type.has_product_evidence(f"<html><body>{form}</body></html>")
    assert not page_type.looks_like_listing(f"<html><body>{form * 3}</body></html>")   # one control per button, not per form AND button


# ── prices that are not amounts ──────────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_container_is_never_parsed_as_a_price():
    for value in ({"number": "65.00", "currencyCode": "USD"}, ["65.00"], ("65.00",), {"65.00"}):
        assert UniversalPriceSanitizer.parse_numeric_price(value) is None, value


def test_money_object_reads_major_unit_keys_and_its_own_currency():
    money = EmbeddedStateExtractor._money_amount
    assert money({"number": "65.00", "currencyCode": "usd"}) == ("65.00", "USD")
    assert money({"amount": 12.5, "currency": "EUR"}) == (12.5, "EUR")
    assert money({"value": 3, "currency": "euro"}) == (3, None)             # not an ISO code: ignored
    assert money({"centAmount": 6500, "currencyCode": "USD"}) == (None, "USD")   # minor units are not an amount in the page's currency
    assert money(19.99) == (19.99, None)


def test_embedded_record_with_money_object_uses_the_records_currency():
    tree = {"product": {"name": "Wool Scarf", "price": {"number": "35.00", "currencyCode": "GBP"}}}
    data = EmbeddedStateExtractor._search_tree_for_product(tree, "https://shop.example.com/p/scarf", "shop.example.com")
    assert data is not None and data.price == 35.0 and data.currency == "GBP"


@pytest.mark.parametrize("text", [
    "FREE SHIPPING (UP TO $249 VALUE)",
    "Free delivery on orders over £39.99",
    "Free shipping on orders of $35 or more",
    "Limited-Time Specials with every $99 min. spend",
    "Free gift worth $50",
])
def test_shipping_and_spend_thresholds_are_promo_amounts(text):
    import re
    m = re.search(r"[$£]\s?\d[\d,.]*", text)
    assert is_promo_amount(text, m.start(), m.end())


@pytest.mark.parametrize("text, amount", [
    ("Jenga Classic £12.00", "£12.00"),
    ("Price: $249.00", "$249.00"),
    ("Now $249 Free shipping", "$249"),
    ("£12.00 Delivery from £3.99", "£12.00"),
    ("Delivery & Returns Price £12.00", "£12.00"),
    ("Sony WH-1000XM5 Wireless Over-Ear Headphones $399.99", "$399.99"),
    ("Up to 40 hours of battery life $199.99", "$199.99"),
    ("$49.99 + Free Shipping", "$49.99"),
    ("Fast shipping Our price: $49.99", "$49.99"),
    ("Free shipping over $50 now only $49.99", "$49.99"),
    ("Spend less on the Aero Over the Door Rack $29.00", "$29.00"),
])
def test_a_real_price_is_not_a_promo_amount(text, amount):
    start = text.index(amount)
    assert not is_promo_amount(text, start, start + len(amount))


def test_title_cleanup_removes_invisible_characters_only():
    assert clean_title_text("\u200bGo 2 Backpack") == "Go 2 Backpack"
    assert clean_title_text("\u200eG502 X PLUS\u200f") == "G502 X PLUS"
    assert clean_title_text("Re\u200bd Shirt") == "Red Shirt"
    assert clean_title_text(None) is None


# ── related-product containers ───────────────────────────────────────────────────────────────────────────────────────────────────────────────

PRODUCT_SCOPE = (
    '<head><title>Go 2 Backpack | Converse</title></head>'
    '<div id="pdpMain" class="pdp-main__recommendations-with-scrollbars-enabled" itemscope itemtype="http://schema.org/Product">'
    '<p data-product-name>Go 2 Backpack</p><span class="price">€45,00</span>'
    '<span itemprop="offers" itemscope itemtype="http://schema.org/Offer"><meta itemprop="price" content="45.00"></span>'
    '%s</div>'
)
TILE = '<li class="tile" itemscope itemtype="http://schema.org/Product"><span class="price">€9,00</span></li>'


def test_sole_top_level_product_scope_is_not_stripped_for_a_flag_class():
    soup = BeautifulSoup(PRODUCT_SCOPE % "", "lxml")
    assert sole_product_scope(soup) is soup.select_one("#pdpMain")
    clean = strip_related_containers(soup)
    assert clean.select_one("#pdpMain .price") is not None


def test_product_tiles_inside_a_recommendations_wrapper_are_still_removed():
    html = PRODUCT_SCOPE % f'<div class="recommendations"><ul>{TILE * 3}</ul></div>'
    clean = strip_related_containers(BeautifulSoup(html, "lxml"))
    assert "€9,00" not in clean.get_text()                  # the related tiles went with their wrapper
    assert "€45,00" in clean.get_text()


def test_a_lone_related_product_tile_is_not_the_pages_product_scope():
    # the main product has no microdata; the only Product scope on the page is ONE tile of a "related products" strip, which names another product
    html = (
        '<html><head><title>Mega Widget | MyShop</title></head><body><h1>Mega Widget</h1><div class="buy"><span class="price">$99.00</span></div>'
        '<div class="related-products" itemscope itemtype="https://schema.org/Product"><span itemprop="name">Little Widget</span>'
        '<span itemprop="price" content="5.00">$5.00</span></div></body></html>'
    )
    soup = BeautifulSoup(html, "lxml")
    assert sole_product_scope(soup) is None
    assert "$5.00" not in strip_related_containers(soup).get_text()
    assert UniversalPriceSanitizer.is_disqualified_node(soup.select_one(".related-products [itemprop=price]"))
    data, _ = ScraperCascade().extract_from_rendered_html(html, "https://shop.example.com/product/mega-widget-12345")
    assert data is not None and data.price == 99.0


def test_the_store_name_in_the_title_does_not_make_a_related_tile_the_pages_product_scope():
    # on a brand store every tile mentions the store ("MyShop Little Widget"), and the page title ends with it
    html = (
        '<html><head><title>Mega Widget | MyShop</title><meta property="og:site_name" content="MyShop"></head><body><p>Mega Widget</p><div class="buy"><span class="price">$99.00</span></div>'
        '<div class="related-products" itemscope itemtype="https://schema.org/Product"><span itemprop="name">MyShop Little Widget</span>'
        '<span itemprop="price" content="5.00">$5.00</span></div></body></html>'
    )
    soup = BeautifulSoup(html, "lxml")
    assert sole_product_scope(soup) is None
    data, _ = ScraperCascade().extract_from_rendered_html(html, "https://shop.example.com/product/mega-widget-12345")
    assert data is not None and data.price == 99.0
    # the same title with the store name FIRST names nothing either (the product part is never guessed)
    swapped = html.replace("<title>Mega Widget | MyShop</title>", "<title>MyShop | Mega Widget</title>")
    assert sole_product_scope(BeautifulSoup(swapped, "lxml")) is None


HOMEDEPOT_CA = "https://www.homedepot.ca/product/masonite-6-ft-full-15-lite-internal-grille-low-e-argon-right-hand-outswing-patio-door/1000100073"


def test_heading_words_in_separate_elements_keep_their_space():
    # REAL Home Depot Canada markup: <h1><span>Masonite </span><span>6 ft. Full 15-Lite ...</span></h1> was read as "Masonite6 ft. ..."
    soup = BeautifulSoup(_fixture("page_type/homedepot_ca_heading_in_two_spans.html"), "lxml")
    data = ScraperCascade()._parse_rendered_dom_for_price(soup, "homedepot.ca")
    assert data is not None and data.title == "Masonite 6 ft. Full 15-Lite Internal Grille Low-E / Argon Right Hand Outswing Patio Door"
    full = _extract("page_type/homedepot_ca_heading_in_two_spans.html", HOMEDEPOT_CA)
    assert full is not None and "Masonite6" not in (full.title or "")


def test_two_top_level_product_scopes_mean_a_listing_and_nothing_is_exempt():
    html = f'<div class="recommendations-grid">{TILE * 2}</div>'
    soup = BeautifulSoup(html, "lxml")
    assert sole_product_scope(soup) is None
    assert "€9,00" not in strip_related_containers(soup).get_text()


def test_price_node_inside_the_sole_product_scope_is_not_disqualified():
    soup = BeautifulSoup(PRODUCT_SCOPE % "", "lxml")
    assert not UniversalPriceSanitizer.is_disqualified_node(soup.select_one("#pdpMain .price"))


def test_price_node_in_a_recommendations_wrapper_is_still_disqualified():
    soup = BeautifulSoup(PRODUCT_SCOPE % f'<div class="recommendations">{TILE}</div>', "lxml")
    assert UniversalPriceSanitizer.is_disqualified_node(soup.select_one(".recommendations .price"))


def test_sponsored_tile_price_is_disqualified_but_the_buy_box_price_is_not():
    html = (
        '<div class="grid"><div class="tile"><span>Sponsored</span><a>Other Painting</a><span class="p">$349.99</span><span>was $429.99</span></div></div>'
        '<div class="buy"><h1>Potted Basil</h1><span class="p">$91.99</span><button>Add to Cart</button></div>'
    )
    soup = BeautifulSoup(html, "lxml")
    prices = soup.select("span.p")
    assert UniversalPriceSanitizer.is_disqualified_node(prices[0])
    assert not UniversalPriceSanitizer.is_disqualified_node(prices[1])


def test_an_ad_label_far_from_the_price_does_not_disqualify_it():
    filler = "".join(f"<p>paragraph {i} of the page with some words in it</p>" for i in range(30))
    html = f'<div><span>Sponsored</span>{filler}<div class="buy"><span class="p">$91.99</span></div></div>'
    assert not UniversalPriceSanitizer.is_disqualified_node(BeautifulSoup(html, "lxml").select_one("span.p"))


# ── embedded state tied to the URL's id ──────────────────────────────────────────────────────────────────────────────────────────────────────

ID_URL = "https://shop.example.com/item/Linen-Shirt/prd/456789"


def _script(body):
    return f"<html><body><script>{body}</script></body></html>"


def test_json_assigned_mid_script_is_read_and_name_comes_from_the_record_with_the_same_id():
    body = (
        "window.cfg = window.cfg || {};"
        "window.cfg.priceResponse = '[{\"productId\":456789,\"productPrice\":{\"current\":{\"value\":19.5,\"text\":\"£19.50\"},\"currency\":\"GBP\"}}]';"
        "window.cfg.product = {\"name\":\"Linen Shirt\",\"id\":456789,\"brand\":\"Acme\"}; window.cfg.other = 1;"
    )
    assert embedded_by_id.product_by_url_id(_script(body), ID_URL) == ("Linen Shirt", 19.5, "GBP")


def test_records_of_other_products_are_not_used_for_the_price_or_the_name():
    body = (
        "window.cfg.priceResponse = '[{\"productId\":999999,\"productPrice\":{\"current\":{\"value\":5.0},\"currency\":\"GBP\"}}]';"
        "window.cfg.product = {\"name\":\"Linen Shirt\",\"id\":456789};"
    )
    assert embedded_by_id.product_by_url_id(_script(body), ID_URL) is None


def test_price_record_without_any_name_for_that_id_gives_nothing():
    body = "window.cfg.priceResponse = '[{\"productId\":456789,\"productPrice\":{\"current\":{\"value\":19.5},\"currency\":\"GBP\"}}]';"
    assert embedded_by_id.product_by_url_id(_script(body), ID_URL) is None


def test_record_that_says_its_variants_have_different_prices_gives_nothing():
    body = (
        "window.cfg.priceResponse = '[{\"productId\":456789,\"hasMultiplePricesInStock\":true,\"productPrice\":{\"current\":{\"value\":19.5},\"currency\":\"GBP\"}}]';"
        "window.cfg.product = {\"name\":\"Linen Shirt\",\"id\":456789};"
    )
    assert embedded_by_id.product_by_url_id(_script(body), ID_URL) is None


def test_scripts_that_do_not_mention_the_id_or_a_price_are_not_scanned():
    assert list(embedded_by_id._assigned_json("window.a = {\"x\": 1};", ["456789"])) == []
    assert list(embedded_by_id._assigned_json("window.a = {\"id\": 456789};", ["456789"])) == []


def test_assigned_json_attempts_are_bounded():
    text = "price 456789 " + "x = [1];" * 500
    assert len(list(embedded_by_id._assigned_json(text, ["456789"]))) <= embedded_by_id._MAX_ASSIGNMENTS_PER_SCRIPT


# ── pages the regression corpus priced WRONGLY before (delivery fee, free-shipping threshold, Klarna instalment) ───────────────────────────────

BIRCHLANE = "https://www.birchlane.com/lighting/pdp/4-light-fabric-semi-flush-mount-ceiling-light-fixture-b110023765.html"
UNIQLO_AU = "https://www.uniqlo.com/au/en/products/E442063-000/00"
TIRERACK = "https://www.tirerack.com/parts/lug-nuts-wheel-locks"
ABEBOOKS = "https://www.abebooks.com/books/rarebooks/30-years-of-extraordinary-sales"


def test_birchlane_price_is_55_not_the_14_dollar_pay_in_4_instalment():
    html = _fixture("page_type/birchlane_pdp_financing_callout_before_price.html")
    assert html.index("in 4 interest-free payments") < html.index("PricingFull-leadPrice")      # the instalment comes first in the page
    data = _extract("page_type/birchlane_pdp_financing_callout_before_price.html", BIRCHLANE)
    assert data is not None and data.price == 55.0 and data.currency == "USD"


def test_uniqlo_delivery_and_return_fees_are_not_prices():
    html = _fixture("page_type/uniqlo_au_pdp_delivery_fees_only.html")
    assert "$7.95" in html and "$11.95" in html and "$4.95" in html
    assert _extract("page_type/uniqlo_au_pdp_delivery_fees_only.html", UNIQLO_AU) is None


def test_free_shipping_threshold_on_a_category_page_is_not_a_price():
    html = _fixture("page_type/tirerack_category_free_shipping_threshold.html")
    assert "orders over $50" in html
    assert _extract("page_type/tirerack_category_free_shipping_threshold.html", TIRERACK) is None


def test_article_saying_sold_out_is_not_an_out_of_stock_product():
    html = _fixture("page_type/abebooks_article_mentions_sold_out.html")
    assert "sold out on release" in html
    assert _extract("page_type/abebooks_article_mentions_sold_out.html", ABEBOOKS) is None


@pytest.mark.parametrize("text", [
    "Delivery Fee: Standard delivery is $7.95",
    "Express delivery is available for most areas at $11.95",
    "or $4.95 for orders over $75",
    "An $8 return fee applies per return parcel",
    "Standard Delivery available for £3.99",
    "Shipping: $5.99",
])
def test_delivery_and_return_fee_sentences_are_promo_amounts(text):
    import re
    first = re.search(r"[$£]\s?\d[\d,.]*", text)
    assert is_promo_amount(text, first.start(), first.end())


# ── RSC flight references are not numbers ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_flight_reference_strings_are_not_amounts():
    from app.scraper.rsc_flight_decoder import _number
    assert _number("$7:props:children:1:0:props:children:props:trackingEvent:product:price") is None   # read as 710.0 before
    assert _number("$undefined") is None
    assert _number("$29.99") == 29.99
    assert _number("1,299.00") == 1299.0
    assert _number({"amount": "29.99", "currencyCode": "USD"}) == 29.99
    assert _number(29.99) == 29.99


# ── tile-grid detection ignores a product page's own carousels ─────────────────────────────────────────────────────────────────────────────────

def _carousel_page(wrapper_class):
    tiles = "".join(f'<div><a href="/dp/B0{i:08d}">Item {i}</a><span>MRP ₹{300 + i}</span><span>₹{200 + i}</span></div>' for i in range(8))
    return (f'<html><body><h1>Alma Genius Racket</h1><span class="a-offscreen">₹1,199</span><button id="buy-now-button">Buy Now</button>'
            f'<div class="{wrapper_class}">{tiles}</div></body></html>')


def test_related_products_carousel_does_not_make_a_product_page_a_tile_grid():
    url = "https://www.amazon.com.br/Alma-Genius-Raquete/dp/B0GYFNLWG5/"
    assert not page_type.looks_like_listing(_carousel_page("a-carousel"), url)       # tiles are inside a carousel: related products
    assert page_type.looks_like_listing(_carousel_page("product-grid"), "https://www.amazon.com.br/b/?node=16194397011")     # the same tiles as the page's own grid, on a category address: a listing (a /dp/<ASIN> address names one product and is never one)


@pytest.mark.parametrize(("flag", "value", "expected"), [
    ("outOfStock", "false", True),
    ("outOfStock", "true", False),
    ("inStock", "false", False),
    ("inStock", "true", True),
])
def test_embedded_stock_flags_keep_their_polarity(flag, value, expected):
    from app.scraper.base_parser import BaseStoreParser, ScrapedData

    data = ScrapedData()
    BaseStoreParser()._parse_embedded_js(f'<script>{{"{flag}": {value}}}</script>', data)
    assert data.in_stock_known
    assert data.in_stock is expected
