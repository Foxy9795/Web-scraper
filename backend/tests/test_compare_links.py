"""POST /products/compare: same-product check, cheapest, landed price only when shipping is stated."""
from types import SimpleNamespace

import pytest

from app.api import products as products_api
from app.scraper.base_parser import ScrapedData


def _data(title, price, currency="USD", shipping=None, in_stock=None):
    d = ScrapedData(title=title, price=price, currency=currency, shipping_cost=shipping)
    if in_stock is not None:
        d.in_stock = in_stock
    return d


def _patch(monkeypatch, by_url):
    class FakeCascade:
        async def scrape(self, url):
            value = by_url.get(url)
            return (value, "L2_CURL_CFFI") if value else (None, "FAILED")

    monkeypatch.setattr(products_api, "ScraperCascade", FakeCascade)

    async def public(url):
        return True

    monkeypatch.setattr(products_api, "is_safe_url_host_async", public)


@pytest.mark.asyncio
async def test_same_product_across_stores_cheapest_and_spread(client, monkeypatch):
    _patch(monkeypatch, {
        "https://a.example.com/p/1": _data("Sony WH-1000XM5 Wireless Headphones Black", 348.0, shipping=0.0),
        "https://b.example.com/p/9": _data("Sony WH-1000XM5 Wireless Noise Cancelling Headphones - Black", 329.0, shipping=25.0),
    })
    data = (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p/1", "https://b.example.com/p/9"]})).json()
    assert [r["same_product"] for r in data["rows"]] == [True, True]
    s = data["summary"]
    assert s["cheapest_url"] == "https://b.example.com/p/9" and s["cheapest_price"] == 329.0 and s["spread_amount"] == 19.0 and s["comparable"] == 2
    assert s["cheapest_landed_url"] == "https://a.example.com/p/1"            # 348 + 0 beats 329 + 25 = 354 once shipping is counted
    assert data["rows"][1]["landed_converted"] == 354.0


@pytest.mark.asyncio
async def test_a_different_model_is_flagged_with_the_matchers_reason_and_excluded(client, monkeypatch):
    _patch(monkeypatch, {
        "https://a.example.com/p/1": _data("Sony WH-1000XM5 Wireless Headphones", 348.0),
        "https://b.example.com/p/2": _data("Sony WH-1000XM4 Wireless Headphones", 229.0),
        "https://c.example.com/p/3": _data("Sony WH-1000XM5 Wireless Headphones Silver", 340.0),
    })
    data = (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p/1", "https://b.example.com/p/2", "https://c.example.com/p/3"]})).json()
    rows = {r["url"]: r for r in data["rows"]}
    assert rows["https://b.example.com/p/2"]["same_product"] is False and rows["https://b.example.com/p/2"]["difference"]
    assert data["summary"]["comparable"] == 2 and data["summary"]["cheapest_url"] == "https://c.example.com/p/3"     # the cheaper XM4 is not a valid comparison


@pytest.mark.asyncio
async def test_unreadable_page_is_reported_not_guessed_and_shipping_unknown_gives_no_landed_price(client, monkeypatch):
    _patch(monkeypatch, {
        "https://a.example.com/p/1": _data("Widget Pro 3000", 50.0),
        "https://b.example.com/p/2": _data("Widget Pro 3000", 55.0, shipping=5.0),
    })
    data = (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p/1", "https://b.example.com/p/2", "https://c.example.com/blocked"]})).json()
    failed = next(r for r in data["rows"] if r["url"].endswith("/blocked"))
    assert failed["ok"] is False and "price" not in failed
    s = data["summary"]
    assert s["failed"] == 1 and s["shipping_unstated_for"] == 1 and "cheapest_landed_url" not in s


@pytest.mark.asyncio
async def test_currency_is_converted_and_stock_is_unknown_unless_stated(client, monkeypatch):
    _patch(monkeypatch, {
        "https://a.example.com/p/1": _data("Widget Pro 3000", 8000.0, currency="INR"),
        "https://b.example.com/p/2": _data("Widget Pro 3000", 99.0, in_stock=False),
    })
    data = (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p/1", "https://b.example.com/p/2"], "currency": "USD"})).json()
    first, second = data["rows"]
    assert 50 < first["price_converted"] < 150 and first["in_stock"] is None and second["in_stock"] is False


@pytest.mark.asyncio
async def test_guards(client, monkeypatch):
    _patch(monkeypatch, {})
    assert (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p"]})).status_code == 422                  # needs two
    assert (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p", "https://a.example.com/p"]})).status_code == 400   # same link twice
    assert (await client.post("/api/v1/products/compare", json={"urls": ["https://a.example.com/p", "ftp://b.example.com/p"]})).status_code == 400
    assert (await client.post("/api/v1/products/compare", json={"urls": [f"https://s{i}.example.com/p" for i in range(7)]})).status_code == 422  # at most six

    async def private(url):
        return False

    monkeypatch.setattr(products_api, "is_safe_url_host_async", private)
    assert (await client.post("/api/v1/products/compare", json={"urls": ["http://127.0.0.1/a", "http://10.0.0.1/b"]})).status_code == 400
