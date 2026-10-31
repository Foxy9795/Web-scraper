"""The pieces added in the dashboard round: the all-stores sweep and its progress events, automatic delivery facts, the spec comparison, gallery cleaning,
the URL-only read mode and the stock cross-check."""
import asyncio
import types

import pytest

from app.scraper import search_scrapers as ss
from app.services import product_specs as specs
from app.services import store_delivery as sd


# ---- all-stores sweep -------------------------------------------------------------------------------------------------------------------------------

def test_sweep_reports_every_store_and_keeps_what_was_found_when_the_deadline_passes(monkeypatch):
    async def fake_platform(session, domain, query):
        if domain == "slow.example":
            await asyncio.sleep(5)
        return [{"title": "Console", "price": 9.0, "currency": "USD", "url": f"https://{domain}/products/console", "domain": domain, "store_name": domain, "in_stock": True}] if domain == "a.example" else []

    async def fake_generic(session, domain, query, max_hits=3):
        return []

    monkeypatch.setattr(ss, "_platform_search_one", fake_platform)
    monkeypatch.setattr(ss, "_generic_search_one", fake_generic)
    events, partial = [], []
    found = asyncio.run(ss.search_platform_stores_live("console", ["a.example", "b.example", "slow.example"], on_progress=events.append, deadline=0.5, partial_out=partial))
    assert [h["domain"] for h in found] == ["a.example"] == [h["domain"] for h in partial]
    progress = [e for e in events if e["type"] == "stores_progress"]
    assert [e["done"] for e in progress] == [1, 2] and all(e["total"] == 3 for e in progress)      # the slow store never finished: it is not counted as read
    assert events[-1]["type"] == "scope" and events[-1]["registered"] == 3


def test_a_search_page_yields_product_links_without_inventing_a_price():
    html = ('<html><body>' + "x" * 2100 + '<a href="/products/xbox-series-s-console-512gb"><img src="/i.jpg" alt="Xbox Series S Console 512GB"></a>'
            '<a href="/collections/consoles">Consoles</a></body></html>')

    class Session:
        async def get(self, url, **kw):
            return types.SimpleNamespace(status_code=200, text=html, url=url)

    hits = asyncio.run(ss._generic_search_one(Session(), "shop.example", "Xbox Series S Console 512GB"))
    assert len(hits) == 1 and hits[0]["price"] is None and hits[0]["url"].endswith("/products/xbox-series-s-console-512gb")


# ---- delivery ---------------------------------------------------------------------------------------------------------------------------------------

def test_delivery_facts_are_kept_per_country_and_go_stale_after_a_day():
    listing = types.SimpleNamespace(market_json=None)
    assert sd.is_fresh(listing, "IN", "500032") is False
    from datetime import datetime, timedelta, timezone
    import json
    now = datetime.now(timezone.utc)
    listing.market_json = json.dumps({"IN": {"postal": "500032", "observed_at": now.isoformat(), "delivery_cost": 12.0}})
    assert sd.is_fresh(listing, "IN", "500032") is True and sd.facts_for(listing, "IN", "500032")["delivery_cost"] == 12.0
    assert sd.facts_for(listing, "IN", "110001") is None                       # another PIN is not the same quote
    listing.market_json = json.dumps({"IN": {"postal": "500032", "observed_at": (now - timedelta(days=2)).isoformat()}})
    assert sd.is_fresh(listing, "IN", "500032") is False


def test_a_delivery_name_with_a_day_range_gives_the_days():
    assert sd._days_in("Standard (5-7 business days)") == (5, 7)
    assert sd._days_in("Express, 2 days") == (2, 2)
    assert sd._days_in("Courier") is None


# ---- specs ------------------------------------------------------------------------------------------------------------------------------------------

def test_specs_are_read_from_json_ld_tables_lists_and_noise_is_dropped():
    html = ('<script type="application/ld+json">{"@type":"Product","brand":{"name":"AMD"},"additionalProperty":[{"name":"Cores","value":"8"}]}</script>'
            '<table><tr><th>Socket</th><td>AM5</td></tr><tr><th>Add to cart</th><td>x</td></tr></table><dl><dt>gaming_console_type</dt><dd>Xbox</dd></dl>'
            '<div class="product-specs"><ul><li>Memory: DDR5 6000</li></ul></div>')
    got = dict(specs.extract_specs(html))
    assert got["Cores"] == "8" and got["Brand"] == "AMD" and got["Socket"] == "AM5" and got["Memory"] == "DDR5 6000"
    assert "Add to cart" not in got and got["Gaming console type"] == "Xbox"


def test_two_products_are_lined_up_by_name_with_differences_first():
    a = [{"name": "Memory", "value": "16 GB"}, {"name": "Colour", "value": "White"}, {"name": "Only A", "value": "1"}]
    b = [{"name": "memory", "value": "32 GB"}, {"name": "Color", "value": "white"}, {"name": "Only B", "value": "2"}]
    rows = specs.align_specs(a, b)
    by = {r["name"]: r for r in rows}
    assert by["Memory"]["same"] is False and by["Colour"]["same"] is True and by["Only A"]["b"] is None and by["Only B"]["a"] is None
    assert rows[0]["name"] == "Memory"                                          # the difference leads, the equal row follows, the one-sided rows come last
    assert rows[-1]["same"] is None


# ---- pictures ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_gallery_keeps_the_products_own_shots_front_first_and_drops_site_furniture():
    from app.services.image_resolver import clean_gallery
    urls = ["https://c1.neweggimages.com/productimage/nb640/19-113-793-03.png", "https://c1.neweggimages.com/productimage/nb640/19-113-793-01.png",
            "https://c1.neweggimages.com/productimage/nb640/19-113-793-02.png", "https://c1.neweggimages.com/productimage/nb640/19-113-877-01.png",
            "https://promotions.newegg.com/pcbuilder/374x50.jpg", "https://www.buydig.com/Assets/Manufacturers/brand-canon.png",
            "https://www.facebook.com/tr?id=1&ev=PageView&noscript=1"]
    got = clean_gallery(urls)
    # Newegg's "-01" file is the specs / back-of-box card and "-02" the front of the box (owner, 2026-10-29): the front leads, the specs card goes last
    assert [u.rsplit("-", 1)[-1] for u in got] == ["02.png", "03.png", "01.png"]


# ---- reading mode and stock ---------------------------------------------------------------------------------------------------------------------------

def test_url_only_mode_is_scoped_to_the_call():
    from app.scraper.cascade import URL_ONLY
    assert URL_ONLY.get() is False
    token = URL_ONLY.set(True)
    assert URL_ONLY.get() is True
    URL_ONLY.reset(token)
    assert URL_ONLY.get() is False


def test_page_markup_that_says_out_of_stock_is_detected():
    from app.scraper.platform_apis import page_says_out_of_stock_in_markup
    out = '<script type="application/ld+json">{"offers":{"availability":"https://schema.org/OutOfStock"}}</script>'
    ok = '<script type="application/ld+json">{"offers":{"availability":"https://schema.org/InStock"}}</script>'
    assert page_says_out_of_stock_in_markup(out) is True and page_says_out_of_stock_in_markup(ok) is False


@pytest.mark.asyncio
async def test_the_compare_endpoint_refuses_the_same_product_twice(client):
    resp = await client.get("/api/v1/compare/specs?a=1&b=1")
    assert resp.status_code in (401, 422)
