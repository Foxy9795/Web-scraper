"""Shopify product-JSON fallback (scraper/platform_apis.py), tested on a RECORDED response."""
import asyncio
import copy
import json
from pathlib import Path

from app.scraper import platform_apis as pa

FIX = Path(__file__).parent / "fixtures" / "official_api" / "shopify_cc_moonrise.js.json"
URL = "https://fellowproducts.com/products/cc-moonrise"


def _product():
    return json.loads(FIX.read_text(encoding="utf-8"))


def test_handle_is_read_only_from_product_paths():
    assert pa.shopify_handle(URL) == "cc-moonrise"
    assert pa.shopify_handle("https://www.skims.com/en-in/products/cotton-capri-navy") == "cotton-capri-navy"
    assert pa.shopify_handle("https://x.com/collections/mens") is None
    assert pa.shopify_handle("https://x.com/collections/mens/products/blue-shirt") is None  # collection-scoped URL: not resolved here, the HTML layers handle it
    assert pa.shopify_handle("https://x.com/") is None


def test_recorded_product_parses_with_minor_units_divided_once_and_explicit_stock():
    data = pa.parse_shopify_product_js(_product(), "USD", URL)
    assert (data.price, data.currency, data.title) == (25.0, "USD", "Moonrise")
    assert data.in_stock is True and data.in_stock_known is True
    assert data.price_source == "OFFICIAL_API" and data.identity_verified
    assert data.original_price is None and data.shipping_cost is None and data.condition is None


def test_identity_mismatch_and_missing_currency_give_no_result():
    other = _product()
    other["handle"] = "something-else"
    assert pa.parse_shopify_product_js(other, "USD", URL) is None
    assert pa.parse_shopify_product_js(_product(), None, URL) is None
    assert pa.parse_shopify_product_js(_product(), "usd", URL) is None


def test_non_integer_prices_are_refused_not_guessed():
    product = _product()
    product["variants"][0]["price"] = "25.00"        # a different format than the .js minor-unit integers
    assert pa.parse_shopify_product_js(product, "USD", URL) is None


def test_explicit_variant_is_honoured_and_sale_keeps_the_list_price():
    product = _product()
    product["variants"] = [
        {"id": 1, "sku": "A", "price": 2500, "compare_at_price": None, "available": True},
        {"id": 2, "sku": "B", "price": 1900, "compare_at_price": 2500, "available": False},
    ]
    chosen = pa.parse_shopify_product_js(product, "USD", URL + "?variant=2")
    assert (chosen.price, chosen.original_price, chosen.in_stock, chosen.in_stock_known) == (19.0, 25.0, False, True)   # sold out: the listed price is kept with the stock state
    product["variants"][1]["available"] = True
    on_sale = pa.parse_shopify_product_js(product, "USD", URL + "?variant=2")
    assert (on_sale.price, on_sale.original_price) == (19.0, 25.0)
    default = pa.parse_shopify_product_js(product, "USD", URL)
    assert default.price == 25.0 and "default variant" in default.winning_selector      # prices differ: documented as the theme's default, not "the" price


def test_stock_is_unknown_when_availability_is_not_stated():
    product = copy.deepcopy(_product())
    for variant in product["variants"]:
        variant.pop("available", None)
    assert pa.parse_shopify_product_js(product, "USD", URL).in_stock_known is False


class _Resp:
    def __init__(self, status, payload):
        self.status_code, self._payload, self.text = status, payload, json.dumps(payload)

    def json(self):
        return self._payload


def test_resolver_end_to_end_and_refusal(monkeypatch):
    async def ok(session, url, **kwargs):
        return _Resp(200, _product() if url.endswith(".js") and "cart" not in url else {"currency": "USD"})

    monkeypatch.setattr(pa, "get_with_retry", ok)
    assert asyncio.run(pa.PlatformApis.try_resolve(URL)).price == 25.0

    async def refused(session, url, **kwargs):
        return _Resp(403, {})

    monkeypatch.setattr(pa, "get_with_retry", refused)
    assert asyncio.run(pa.PlatformApis.try_resolve(URL)) is None
    assert asyncio.run(pa.PlatformApis.try_resolve("https://x.com/pages/about")) is None


def test_unknown_requested_variant_does_not_fall_back_to_another_sku():
    assert pa.parse_shopify_product_js(_product(), "USD", URL + "?variant=missing") is None
