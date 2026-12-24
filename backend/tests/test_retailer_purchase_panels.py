import pytest

from app.scraper.cascade import ScraperCascade
from app.scraper.stores.asus import estore_offer
from app.scraper.stores.target import TargetParser
from bs4 import BeautifulSoup


ASUS_URL = "https://www.asus.com/in/accessories/asus-100w-usb-c-gan-charger/where-to-buy/"
ASUS_MERCHANT = "https://in.store.asus.com/asus-100w-usb-c-gan-charger-ac100-03.html"
ASUS_PANEL = f"""
<link rel="canonical" href="{ASUS_URL}">
<h1 class="header__modelName___x">ASUS 100W USB-C GaN Charger</h1>
<div class="header__ecButtonContainer___x"><div class="header__startingAtText___x">ASUS estore price</div>
  <div class="header__price___x">₹ 4,999.00</div><span>₹ 6,999.00</span><span>SAVE ₹ 2,000.00</span>
  <a class="header__buyBTN___x" href="{ASUS_MERCHANT}">Buy</a></div>
<a class="offlineTab__tdBuyButton___x" href="#">Buy</a>
<div class="tab__contentContainer___x"><div class="tab__stock___x">In Stock</div><a href="{ASUS_MERCHANT}">View</a></div>
"""


def test_asus_single_sku_uses_exact_merchant_price_and_stock():
    other = '<div class="tab__contentContainer___x"><div class="tab__stock___x">Out of Stock</div><a href="https://other.example/item">View</a></div>'
    result, _ = ScraperCascade().extract_from_rendered_html(ASUS_PANEL + other, ASUS_URL)
    assert (result.price, result.currency, result.stock_status) == (4999, "INR", "in_stock")


@pytest.mark.parametrize("html", [
    ASUS_PANEL.replace("ASUS estore price", "Price Starting at"),
    ASUS_PANEL.replace(f'href="{ASUS_MERCHANT}">View', 'href="https://other.example/item">View'),
    ASUS_PANEL + '<a class="offlineTab__tdBuyButton___y" href="#">Buy</a>',
])
def test_asus_offer_requires_single_sku_exact_header_and_matching_merchant(html):
    assert estore_offer(BeautifulSoup(html, "lxml")) is None


def test_target_title_denomination_does_not_price_an_empty_offer_panel():
    page = '<h1>Shopping Cart $25 Target GiftCard</h1><div data-test="module-product-detail-price-v2"></div>'
    assert not TargetParser().dom_price_is_in_product_area(page, 25)
    assert TargetParser().dom_price_is_in_product_area(page + '<meta property="product:price:amount" content="24">', 24)
    result, _ = ScraperCascade().extract_from_rendered_html(page, "https://www.target.com/p/-/A-90239090")
    assert result is None or result.price is None


def test_croma_place_prompt_and_disabled_purchase_controls_leave_stock_unknown():
    page = """<script type="application/ld+json">{"@type":"Product","name":"Fitbit Air",
        "offers":{"@type":"Offer","price":13999,"priceCurrency":"INR","availability":"InStock"}}</script>
        <div class="add-pincode-header-prompt">Update pincode for best prices and offers</div>
        <div class="cp-product-details"><div class="pd-action"><button class="disableBuyNow">Buy now</button>
        <button class="pdp-add-to-cart disableCartBtn">Add to cart</button></div></div>"""
    result, _ = ScraperCascade().extract_from_rendered_html(page, "https://www.croma.com/fitbit-air/p/327184")
    assert (result.price, result.stock_status, result.availability_detail) == (13999, "unknown", "location_stock_pending")
    confirmed, _ = ScraperCascade().extract_from_rendered_html(page.replace("disableCartBtn", "active"), "https://www.croma.com/fitbit-air/p/327184")
    assert confirmed.stock_status == "in_stock"
