"""Variant matrix: per-variant price / stock / SKU as declared by the page, never invented."""
import json

from app.scraper.variant_matrix import _major, extract_variant_matrix

PAD = "<!-- padding so the page is long enough to be parsed -->" * 8


def _page(body: str) -> str:
    return f"<html><head><title>t</title></head><body>{PAD}{body}</body></html>"


SHOPIFY = json.dumps({
    "title": "Trail Shoe", "options": [{"name": "Size"}, {"name": "Color"}],
    "variants": [
        {"id": 111, "title": "9 / Black", "option1": "9", "option2": "Black", "price": 12900, "compare_at_price": 15900, "available": True, "sku": "TS-9-BLK"},
        {"id": 222, "title": "10 / Black", "option1": "10", "option2": "Black", "price": 12900, "compare_at_price": None, "available": False, "sku": "TS-10-BLK"},
    ],
})


def test_shopify_whole_number_prices_are_minor_units_and_stock_is_from_the_page():
    html = _page(f'<script>Shopify.currency = {{"active":"INR","rate":"1.0"}};</script><script type="application/json" data-product-json>{SHOPIFY}</script>')
    matrix = extract_variant_matrix(html, "https://shop.example.in/products/trail-shoe")
    assert matrix.source == "shopify_product_json" and matrix.currency == "INR"
    first, second = matrix.variants
    assert first.price == 129.0 and first.original_price == 159.0          # 12900 / 100, never 12,900
    assert first.options == {"Size": "9", "Color": "Black"} and first.in_stock is True and first.sku == "TS-9-BLK"
    assert second.in_stock is False and second.original_price is None
    summary = matrix.summary()
    assert summary["min_price"] == summary["max_price"] == 129.0 and summary["in_stock_variants"] == 1
    assert summary["options"] == {"Size": ["9", "10"], "Color": ["Black"]}


def test_shopify_meta_block_has_no_option_names_and_no_stock():
    meta = json.dumps({"product": {"id": 1, "variants": [{"id": 1, "price": 2940, "public_title": "Small", "sku": "S"}, {"id": 2, "price": 3140, "public_title": "Large", "sku": "L"}]}})
    html = _page(f"<script>var meta = {meta};\nfor (var attr in meta) {{ }}</script>")
    matrix = extract_variant_matrix(html, "https://shop.example.com/products/x")
    assert matrix.source == "shopify_meta"
    assert [v.price for v in matrix.variants] == [29.4, 31.4]
    assert all(v.options == {} and v.in_stock is None for v in matrix.variants)      # nothing invented
    assert matrix.summary()["in_stock_variants"] is None


def test_woocommerce_variations():
    rows = [{"variation_id": 7, "display_price": 24.5, "display_regular_price": 30, "is_in_stock": True, "sku": "A", "attributes": {"attribute_pa_size": "m"}},
            {"variation_id": 8, "display_price": 26, "display_regular_price": 26, "is_in_stock": False, "sku": "B", "attributes": {"attribute_pa_size": "l"}}]
    html = _page(f"<form class='variations_form' data-product_variations='{json.dumps(rows)}'></form>")
    matrix = extract_variant_matrix(html, "https://store.example.co.uk/product/tee")
    assert matrix.source == "woocommerce"
    assert [(v.options, v.price, v.in_stock) for v in matrix.variants] == [({"Size": "m"}, 24.5, True), ({"Size": "l"}, 26.0, False)]
    assert matrix.currency == "GBP"


def test_json_ld_multiple_offers_and_unknown_availability_stays_none():
    ld = {"@context": "https://schema.org", "@type": "Product", "name": "Mug", "offers": [
        {"@type": "Offer", "name": "Small", "sku": "M-S", "price": "9.99", "priceCurrency": "USD", "availability": "https://schema.org/InStock"},
        {"@type": "Offer", "name": "Large", "sku": "M-L", "price": "12.50", "priceCurrency": "USD", "availability": "https://schema.org/SoldOut"},
        {"@type": "Offer", "name": "Gift", "sku": "M-G", "price": "20", "priceCurrency": "USD"}]}
    html = _page(f'<script type="application/ld+json">{json.dumps(ld)}</script>')
    matrix = extract_variant_matrix(html, "https://example.com/p/mug")
    assert matrix.source == "json_ld" and matrix.currency == "USD"
    assert [v.in_stock for v in matrix.variants] == [True, False, None]
    assert [v.price for v in matrix.variants] == [9.99, 12.5, 20.0]


def test_amazon_twister_gives_options_and_asins_but_no_prices():
    html = _page('<script>{"dimensionToAsinMap":{"0_0":"B0AAA11111","0_1":"B0BBB22222"},"dimensionValuesDisplayData":{"B0AAA11111":["Black","64GB"],"B0BBB22222":["Black","128GB"]},"other":1}</script>')
    matrix = extract_variant_matrix(html, "https://www.amazon.in/dp/B0AAA11111")
    assert matrix.source == "amazon_twister"
    assert [v.sku for v in matrix.variants] == ["B0AAA11111", "B0BBB22222"]
    assert all(v.price is None and v.in_stock is None for v in matrix.variants)      # the page does not say; neither do we
    assert matrix.summary()["priced_variants"] == 0 and matrix.summary()["min_price"] is None


def test_single_variant_or_plain_page_has_no_matrix():
    one = json.dumps({"options": [{"name": "Title"}], "variants": [{"id": 1, "title": "Default Title", "option1": "Default Title", "price": 1000, "available": True}]})
    assert extract_variant_matrix(_page(f'<script type="application/json">{one}</script>'), "https://s.example.com/products/p") is None
    assert extract_variant_matrix(_page("<h1>Just a page</h1>"), "https://s.example.com/products/p") is None
    assert extract_variant_matrix("", "https://s.example.com/") is None


def test_money_parsing_rules():
    assert _major(2940, True) == 29.4 and _major(2940, False) == 2940.0
    assert _major("1,299.50", False) == 1299.5 and _major("12,50", False) == 12.5
    assert _major(0, True) is None and _major(None, True) is None and _major("free", False) is None and _major(True, False) is None


# ---- the live variants endpoint ----------------------------------------------------------------------------------------

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.api import products as products_api  # noqa: E402
from app.models.enums import DataSource  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.models.store import Store  # noqa: E402
from app.models.store_product import StoreProduct  # noqa: E402


async def _make_product(db_session, url="https://shop.example.in/products/trail-shoe", currency="INR"):
    store = (await db_session.execute(select(Store).where(Store.domain == "target.com"))).scalar_one_or_none()
    if not store:
        store = Store(name="Target", domain="target.com", slug="target")
        db_session.add(store)
        await db_session.flush()
    product = Product(title="Trail Shoe", canonical_name="trail-shoe", category="Footwear")
    db_session.add(product)
    await db_session.flush()
    db_session.add(StoreProduct(store_id=store.id, product_id=product.id, url=url, current_price=129.0, currency=currency, in_stock=True, data_source=DataSource.SCRAPED_LIVE))
    await db_session.commit()
    return product.id


@pytest.mark.asyncio
async def test_variants_endpoint_returns_declared_variants_converted(client, db_session, monkeypatch):
    product_id = await _make_product(db_session)
    html = _page(f'<script>Shopify.currency = {{"active":"INR"}};</script><script type="application/json">{SHOPIFY}</script>')
    calls = []

    async def fake_fetch(self, url):
        calls.append(url)
        return html, "L1_HTTPX"

    monkeypatch.setattr(products_api.ScraperCascade, "fetch_html", fake_fetch)
    products_api._VARIANT_CACHE.clear()
    data = (await client.get(f"/api/v1/products/{product_id}/variants?currency=USD")).json()
    assert data["has_variants"] is True and data["total_variants"] == 2 and data["currency"] == "INR"
    first = data["variants"][0]
    assert first["price"] == 129.0 and 0.5 < first["price_converted"] < 3.0 and first["in_stock"] is True
    assert data["variants"][1]["in_stock"] is False and data["in_stock_variants"] == 1
    await client.get(f"/api/v1/products/{product_id}/variants?currency=USD")
    assert len(calls) == 1                                                   # the second request is served from the 10-minute cache


@pytest.mark.asyncio
async def test_variants_endpoint_single_variant_page_and_unreadable_page(client, db_session, monkeypatch):
    product_id = await _make_product(db_session)
    responses = [(_page("<h1>plain page</h1>"), "L1_HTTPX"), (None, "FAILED")]

    async def fake_fetch(self, url):
        return responses.pop(0)

    monkeypatch.setattr(products_api.ScraperCascade, "fetch_html", fake_fetch)
    products_api._VARIANT_CACHE.clear()
    plain = (await client.get(f"/api/v1/products/{product_id}/variants?currency=USD")).json()
    assert plain["has_variants"] is False
    products_api._VARIANT_CACHE.clear()
    from sqlalchemy import text
    await db_session.execute(text("update store_products set variants_json = NULL"))   # the first read is now kept on the listing; forget it to test an unreadable page
    await db_session.commit()
    failed = await client.get(f"/api/v1/products/{product_id}/variants?currency=USD")
    assert failed.status_code == 502
    assert (await client.get("/api/v1/products/99999/variants")).status_code == 404
