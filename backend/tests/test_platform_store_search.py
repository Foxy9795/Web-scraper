"""Stores' own public search endpoints (WooCommerce Store API, Shopify predictive search) feed discovery."""
import asyncio
import json

from app.scraper import search_scrapers as ss


class _R:
    def __init__(self, status, body):
        self.status_code, self.text = status, body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class _S:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    async def get(self, url, **k):
        self.calls.append(url)
        for key, resp in self.routes.items():
            if key in url:
                return resp
        return _R(404, "nope")


WOO = [{"name": "ASUS Dual RTX 5060 Ti 16GB OC", "permalink": "https://pc.example.in/p/asus-dual-5060ti/", "is_in_stock": True, "images": [{"src": "https://pc.example.in/a.jpg"}],
        "prices": {"price": "5999900", "currency_code": "INR", "currency_minor_unit": 2, "price_range": None}},
       {"name": "Variable thing", "permalink": "https://pc.example.in/p/v/", "prices": {"price": "100", "currency_code": "INR", "currency_minor_unit": 2,
                                                                                    "price_range": {"min_amount": "100", "max_amount": "900"}}}]
SHOPIFY = {"resources": {"results": {"products": [{"title": "ASUS Dual RTX 5060 Ti 16GB OC", "url": "/products/asus-dual-5060ti?_pos=1", "price": "799.99", "available": True, "image": "https://c/x.jpg"}]}}}


def test_woocommerce_search_hit_has_store_currency_and_range_is_skipped():
    s = _S({"wc/store/v1/products": _R(200, WOO)})
    items = asyncio.run(ss._platform_search_one(s, "woo-store-1.example", "asus 5060 ti"))
    assert len(items) == 1 and items[0]["price"] == 59999.0 and items[0]["currency"] == "INR" and items[0]["url"].endswith("/asus-dual-5060ti/")


def test_shopify_search_takes_currency_from_cart_js():
    s = _S({"search/suggest.json": _R(200, SHOPIFY), "cart.js": _R(200, {"currency": "USD"})})
    items = asyncio.run(ss._platform_search_one(s, "shopify-store-1.example", "asus 5060 ti"))
    assert items[0]["price"] == 799.99 and items[0]["currency"] == "USD" and items[0]["url"] == "https://shopify-store-1.example/products/asus-dual-5060ti"


def test_shopify_without_a_stated_currency_gives_nothing():
    s = _S({"search/suggest.json": _R(200, SHOPIFY), "cart.js": _R(404, "x")})
    assert asyncio.run(ss._platform_search_one(s, "shopify-store-2.example", "asus")) == []


def test_store_without_either_endpoint_is_remembered_and_not_asked_again():
    s = _S({})
    assert asyncio.run(ss._platform_search_one(s, "plain-store.example", "asus")) == []
    n = len(s.calls)
    assert asyncio.run(ss._platform_search_one(s, "plain-store.example", "asus")) == [] and len(s.calls) == n

def test_live_sweep_bounds_tasks(monkeypatch):
    count = 0
    real_ensure = asyncio.ensure_future
    def counting(coro):
        nonlocal count
        count += 1
        return real_ensure(coro)
    class Session:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
    monkeypatch.setattr(ss, "AsyncSession", Session)
    monkeypatch.setattr(ss.asyncio, "ensure_future", counting)
    monkeypatch.setattr(ss, "flush_store_capabilities", lambda: None)
    domains = [f"store{i}.example" for i in range(2000)]
    progress = []
    asyncio.run(ss.search_platform_stores_live("mouse", domains, concurrency=4, start_gap=0, already_searched=set(domains), render=False, on_progress=progress.append))
    assert count == 4
    assert progress[-1]["registered"] == 2000
    called = []
    active = 0
    peak = 0
    async def fake(domain):
        nonlocal active, peak
        called.append(domain)
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return []
    monkeypatch.setattr(ss, "_dedicated_search", lambda domain, query: fake(domain))
    monkeypatch.setattr(ss, "_has_dedicated_search", lambda domain: True)
    monkeypatch.setattr(ss, "store_capability", lambda domain: "unknown")
    asyncio.run(ss.search_platform_stores_live("mouse", domains[:10], concurrency=4, start_gap=0, render=False))
    assert called == domains[:10]
    assert peak == 4