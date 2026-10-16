"""New-arrivals feed (services/new_arrivals.py): only store-published, recent, untracked products; nothing modelled."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.scraper.base_parser import ScrapedData
from app.services import new_arrivals as na

NOW = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)


def _p(handle, days_ago, title="Widget", image="https://cdn.example/x.jpg"):
    when = (NOW - timedelta(days=days_ago)).isoformat()
    return {"handle": handle, "title": title, "published_at": when, "images": [{"src": image}] if image else []}


def test_parse_keeps_only_recent_complete_products_newest_first():
    payload = {"products": [
        _p("old", 40), _p("new", 1), _p("newer", 0.2), {"handle": "", "title": "no handle", "published_at": NOW.isoformat()},
        {"handle": "no-date", "title": "No date"}, _p("future", -5),
    ]}
    out = na.parse_store_list("shop.example", payload, now=NOW)
    assert [o["url"] for o in out] == ["https://shop.example/products/newer", "https://shop.example/products/new"]
    assert out[0]["image_url"] == "https://cdn.example/x.jpg" and out[0]["store_domain"] == "shop.example"


def test_parse_handles_garbage_payloads():
    assert na.parse_store_list("s.example", {}) == []
    assert na.parse_store_list("s.example", {"products": None}) == []
    assert na.parse_store_list("www.s.example", {"products": [_p("a", 1, image=None)]}, now=NOW)[0]["store_domain"] == "s.example"


def test_pick_diverse_caps_items_per_store():
    items = [{"store_domain": "a.com", "n": i} for i in range(5)] + [{"store_domain": "b.com", "n": 9}]
    picked = na.pick_diverse(items, 6, per_store=2)
    assert [(p["store_domain"], p["n"]) for p in picked] == [("a.com", 0), ("a.com", 1), ("b.com", 9)]


def test_norm_ignores_www_scheme_case_and_trailing_slash():
    assert na._norm("https://WWW.Shop.com/Products/Abc/") == na._norm("http://shop.com/products/abc")


@pytest.mark.asyncio
async def test_untracked_only_and_unpriced_items_are_dropped(monkeypatch):
    na._pool.clear(); na._resolved.clear()
    raw = lambda h: {"title": h, "url": f"https://shop.example/products/{h}", "image_url": None,   # noqa: E731
                     "published_at": NOW.isoformat(), "store_domain": "shop.example"}
    na._pool["shop.example"] = {"at": 10**12, "items": [raw("tracked"), raw("seen"), raw("priced"), raw("nostated")]}

    async def fake_resolve(url):
        if url.endswith("/priced"):
            return ScrapedData(title="Priced", price=19.5, currency="EUR", in_stock=True, in_stock_known=True)
        return None
    monkeypatch.setattr(na.PlatformApis, "try_resolve", staticmethod(fake_resolve))

    async def no_refresh():
        return None
    monkeypatch.setattr(na, "_refresh_batch", no_refresh)
    out = await na.new_arrivals({"https://www.shop.example/products/tracked/"}, {"https://shop.example/products/seen"}, limit=5)
    assert [o["url"] for o in out] == ["https://shop.example/products/priced"]
    assert out[0]["price"] == 19.5 and out[0]["currency"] == "EUR" and out[0]["in_stock"] is True
    # a store that would not state a price is remembered, not asked again
    assert na._resolved["https://shop.example/products/nostated"] == {}
    na._pool.clear(); na._resolved.clear()


@pytest.mark.asyncio
async def test_endpoint_requires_login_in_production(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "ENVIRONMENT", "production", raising=False)
    resp = await client.get("/api/v1/discover/new-arrivals")
    assert resp.status_code in (401, 403)
