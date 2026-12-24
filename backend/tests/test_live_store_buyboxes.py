"""Small reproductions of purchase panels from the November 60-store check."""
import pytest

from app.scraper.cascade import ScraperCascade
from app.scraper.inactive_buybox import inactive_buybox
from app.scraper.page_type import declares_non_product_page


def read(html, url):
    return ScraperCascade().extract_from_rendered_html(html, url)[0]


@pytest.mark.parametrize("code, amount", [("INR", "1,491.80"), ("USD", "19.87")])
def test_amazon_uk_preserves_the_displayed_offer(code, amount):
    html = f'''<h1 id="productTitle">SEALSKINZ Suffield Merino Liner Socks</h1>
        <div id="corePrice_feature_div"><span class="a-price">
          <span class="a-offscreen">{code}{amount}</span></span></div>
        <div id="availability"><span class="primary-availability-message">In stock</span></div>
        <button id="add-to-cart-button">Add to basket</button>'''
    result = read(html, "https://www.amazon.co.uk/dp/B07R5QBCBL")
    assert (result.price, result.currency, result.stock_status) == (float(amount.replace(",", "")), code, "in_stock")


def test_category_with_priced_product_tiles_is_rejected():
    schema = '''<script type="application/ld+json">{"@type":"Product","name":"HP Laptop",
        "offers":{"@type":"Offer","price":5599,"priceCurrency":"MYR"}}</script>'''
    assert read('<body class="page-products catalog-category-view"><h1>14-inch Laptops</h1>' + schema,
                "https://www.hp.com/my-bh/shop/personal-laptops-hp-14s") is None
    assert not declares_non_product_page('<body class="catalog-product-view">' + schema)


def test_malaysian_offer_uses_its_own_currency_and_stock():
    html = '''<meta property="og:type" content="product"><h1>HP Laptop 14</h1>
        <meta property="product:price:amount" content="3299">
        <meta property="product:price:currency" content="MYR">
        <link itemprop="availability" href="https://schema.org/OutOfStock">
        <p>Currently out of stock online</p>'''
    result = read(html, "https://www.hp.com/my-en/shop/hp-laptop-14-ep1252tu.html")
    assert (result.price, result.currency, result.stock_status) == (3299, "MYR", "out_of_stock")


def test_ikea_postcode_prompt_keeps_stock_unknown():
    from app.scraper.stock_signals import location_stock_pending
    markup = '<div class="js-how-to-get-it"><a>Check delivery and in-stock availability</a></div>'
    assert location_stock_pending(markup)
    assert not location_stock_pending(markup.replace("<a>", "<a hidden>"))


def test_pending_purchase_controls_do_not_confirm_schema_stock():
    schema = '''<script type="application/ld+json">{"@type":"Product","name":"Rear Derailleur",
        "offers":{"@type":"Offer","price":3499,"priceCurrency":"INR","availability":"InStock"}}</script>'''
    panel = '''<section aria-label="Product purchase actions" data-test-id="pdp-product-actions-desktop:wrapper">
        <div role="status" data-test-id="loader">Loading...</div></section>'''
    result = read(schema + panel, "https://www.decathlon.in/p/864435/rear-derailleur")
    assert (result.price, result.stock_status, result.availability_detail) == (3499, "unknown", "purchase_controls_loading")


def test_unselected_configuration_does_not_establish_stock():
    from app.scraper.stock_signals import pending_stock_detail
    html = '''<input type="radio" name="charging" data-trigger-id="product-selection-usbc">
        <input type="radio" name="charging" data-trigger-id="product-selection-wireless">
        <button data-autom="continueButton" disabled>Continue</button>'''
    assert pending_stock_detail(html) == "configuration_required"
    assert pending_stock_detail(html.replace('<input ', '<input checked ', 1)) is None


def test_model_starting_price_cannot_override_an_exact_sku_offer():
    schema = '''<h1>Vivobook Go 15</h1><script type="application/ld+json">
      {"@type":"Product","name":"Vivobook Go 15","offers":{"@type":"Offer",
       "price":40990,"priceCurrency":"INR","url":""}}</script>'''
    label = '<div class="header__startingAtText___abc">Price Starting at</div>'
    url = "https://www.asus.com/in/laptops/for-home/vivobook/go-15/"
    assert read(schema + label, url) is None
    state = '''<script type="application/json" id="__NUXT_DATA__">[
        {"ProductName":1,"StartingAtWording":2,"Price":3},"Vivobook Go 15","Price Starting at",""]</script>'''
    assert read(schema + state, url) is None
    assert read(schema.replace('"url":""', '"url":"https://www.asus.com/p/1234"') + label, url).price == 40990


def test_withdrawn_calendar_does_not_return_its_contents_value():
    html = '''<h1>Beauty Advent Calendar - Worth £450/€500</h1>
        <div class="sticky-grid_stickyTop__abc"><p>Sorry, this item is no longer available</p></div>'''
    result = read(html, "https://www.marksandspencer.com/advent-calendar/p/hbp61228694")
    assert (result.price, result.stock_status) == (None, "out_of_stock")
    assert inactive_buybox(html.replace('<p>', '<p hidden>'), "marksandspencer.com") == (False, None)


def test_dual_currency_contents_value_is_distinct_from_selling_price():
    from app.scraper.price_sanitizer import is_promo_amount
    text = "Beauty box worth £450/€500, now £75"
    for token in ("£450", "€500", "£75"):
        start = text.index(token)
        assert is_promo_amount(text, start, start + len(token)) == (token != "£75")


def test_tv_buyback_and_unrendered_price_are_not_offers():
    html = '''<h1>65 inch QN900F TV</h1><div class="pd-buying-price">
        <div class="pd-buying-price__new-price-inner">{{priceAnchor.priceWrapper.info.totalPrice}}</div>
        </div><p class="assured-buyback-popup-new__smc-price">₹5000.00</p>'''
    url = "https://www.samsung.com/in/tvs/qled-tv/qa65qn900fuxxl/"
    assert read(html, url) is None
    alert = '<div class="pd-buying-price__cta"><a class="tg-out-stock">Get stock alert</a></div>'
    hydrated = html.replace("{{priceAnchor.priceWrapper.info.totalPrice}}", alert)
    result = read(hydrated, url)
    assert (result.price, result.stock_status) == (None, "out_of_stock")
    assert inactive_buybox(html.replace("{{priceAnchor.priceWrapper.info.totalPrice}}", "₹242400"),
                           "samsung.com") == (False, None)
