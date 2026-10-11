"""A DOM-only price on a Shopify /products/<handle> URL is checked against the store's own feed; a disagreement means the page showed another product."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.scraper import cascade as cascade_module
from app.scraper.cascade import ScraperCascade
from app.scraper.trust import PAGE_DOM, PAGE_STRUCTURED

URL = "https://plushbeds.com/products/p-rewards"


def _data(price, source=PAGE_DOM, corroboration="single"):
    return SimpleNamespace(price=price, price_source=source, price_corroboration=corroboration, title="Shop Organic Latex Mattresses | PlushBeds",
                           resolution_layer="L4_CAMOUFOX", currency="USD")


@pytest.fixture(autouse=True)
def _clean():
    cascade_module._NO_SHOPIFY_FEED.clear()
    yield
    cascade_module._NO_SHOPIFY_FEED.clear()


def _patch(monkeypatch, feed):
    c = ScraperCascade()
    resolve = AsyncMock(return_value=feed)
    monkeypatch.setattr(cascade_module.PlatformApis, "try_resolve", resolve)
    monkeypatch.setattr(c, "_gate", lambda data, *a, **k: data)
    return c, resolve


@pytest.mark.asyncio
async def test_a_disagreeing_dom_price_is_replaced_by_the_feed_price(monkeypatch):
    feed = SimpleNamespace(price=10.25, resolution_layer="L2B_SHOPIFY_JS")
    c, resolve = _patch(monkeypatch, feed)
    data, layer = await c._cross_check_shopify_feed(_data(199.0), "L4_CAMOUFOX", URL, "plushbeds.com")
    assert data is feed and layer == "L2B_SHOPIFY_JS"
    resolve.assert_awaited_once()


@pytest.mark.asyncio
async def test_an_agreeing_price_is_kept(monkeypatch):
    c, _ = _patch(monkeypatch, SimpleNamespace(price=199.0, resolution_layer="L2B_SHOPIFY_JS"))
    original = _data(199.0)
    data, layer = await c._cross_check_shopify_feed(original, "L4_CAMOUFOX", URL, "plushbeds.com")
    assert data is original and layer == "L4_CAMOUFOX"


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [_data(199.0, source=PAGE_STRUCTURED), _data(199.0, corroboration="agree")])
async def test_structured_or_corroborated_prices_cost_no_extra_request(monkeypatch, data):
    c, resolve = _patch(monkeypatch, SimpleNamespace(price=1.0, resolution_layer="x"))
    out, _ = await c._cross_check_shopify_feed(data, "L2_CURL_CFFI", URL, "plushbeds.com")
    assert out is data
    resolve.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_non_shopify_url_is_never_checked_and_a_missing_feed_is_remembered(monkeypatch):
    c, resolve = _patch(monkeypatch, None)
    d = _data(50.0)
    await c._cross_check_shopify_feed(d, "L4_CAMOUFOX", "https://shop.example/item/123", "shop.example")
    resolve.assert_not_awaited()
    await c._cross_check_shopify_feed(d, "L4_CAMOUFOX", "https://shop.example/products/thing", "shop.example")
    await c._cross_check_shopify_feed(d, "L4_CAMOUFOX", "https://shop.example/products/thing-2", "shop.example")
    assert resolve.await_count == 1   # the second look is skipped: the domain has no feed
