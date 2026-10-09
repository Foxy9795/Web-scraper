"""WooCommerce Store API (public /wp-json/wc/store/v1/products): identity by slug, minor units, explicit stock, no price for ranges."""
import pytest

from app.scraper.platform_apis import parse_woocommerce_product, woocommerce_slug

URL = "https://shop.example.com/product/trail-runner-shoe/"


def _item(**over):
    base = {
        "slug": "trail-runner-shoe", "name": "Trail Runner <b>Shoe</b>", "sku": "TR-1", "is_in_stock": True,
        "prices": {"price": "7999", "regular_price": "9999", "sale_price": "7999", "currency_code": "EUR", "currency_minor_unit": 2, "price_range": None},
        "images": [{"src": "https://shop.example.com/img/a.jpg"}],
    }
    base.update(over)
    return base


def test_slug_from_common_woocommerce_urls():
    assert woocommerce_slug(URL) == "trail-runner-shoe"
    assert woocommerce_slug("https://x.com/shop/men/shoes/trail-runner-shoe/") == "trail-runner-shoe"
    assert woocommerce_slug("https://www.primeabgb.com/online-price-reviews-india/crucial-p310-nvme-1tb/") == "crucial-p310-nvme-1tb"
    assert woocommerce_slug("https://x.com/cart/") is None and woocommerce_slug("https://x.com/") is None


def test_price_in_minor_units_with_store_currency_and_stock():
    d = parse_woocommerce_product(_item(), URL)
    assert d.price == 79.99 and d.original_price == 99.99 and d.currency == "EUR"
    assert d.title == "Trail Runner Shoe" and d.in_stock is True and d.in_stock_known and d.identity_verified
    assert d.price_source == "OFFICIAL_API" and d.resolution_layer == "L2B_WOOCOMMERCE_STORE_API"


def test_zero_decimal_currency():
    it = _item(prices={"price": "12000", "regular_price": "12000", "currency_code": "JPY", "currency_minor_unit": 0})
    assert parse_woocommerce_product(it, URL).price == 12000.0


def test_out_of_stock_has_no_selling_price():
    d = parse_woocommerce_product(_item(is_in_stock=False), URL)
    assert d.price is None and d.in_stock is False and d.in_stock_known


def test_stock_unknown_when_not_stated():
    d = parse_woocommerce_product(_item(is_in_stock=None), URL)
    assert d.price == 79.99 and not d.in_stock_known


@pytest.mark.parametrize("change", [
    {"slug": "another-shoe"},                                                                                     # identity mismatch
    {"prices": {"price": "7999", "currency_code": "", "currency_minor_unit": 2}},                                # no currency
    {"prices": {"price": "7999", "currency_code": "EUR", "currency_minor_unit": 2, "price_range": {"min_amount": "5000", "max_amount": "9000"}}},  # range
    {"prices": {"price": "0", "currency_code": "EUR", "currency_minor_unit": 2}},                                # no price
    {"name": ""},
])
def test_doubt_means_none(change):
    assert parse_woocommerce_product(_item(**change), URL) is None
