"""Sweep coverage (all registry stores), the persisted capability map, and the discovery changes: nothing thrown away, out-of-stock kept,
search-card listings carry no SCRAPED_LIVE history, cheap platform verification, background verification of leftovers."""
import asyncio
import json
import time
import types

import pytest
from sqlalchemy import select

from app.models.price_history import PriceHistory
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.scraper import search_scrapers as ss
from app.scraper.base_parser import ScrapedData
from app.services import cross_store_discovery as csd

TITLE = "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition Graphics Card"


class _R:
    def __init__(self, status, body=""):
        self.status_code = status
        self.text = body if isinstance(body, str) else json.dumps(body)
        self.url = "https://x.example/"

    def json(self):
        return json.loads(self.text)


class _S:
    def __init__(self, routes=None, boom=None):
        self.routes, self.calls, self.boom = routes or {}, [], boom

    async def get(self, url, **k):
        self.calls.append(url)
        if self.boom:
            raise self.boom
        for key, resp in self.routes.items():
            if key in url:
                return resp
        return _R(404, "nope")


@pytest.fixture(autouse=True)
def fresh_caps(tmp_path, monkeypatch):
    monkeypatch.setattr(ss, "_CAPS_PATH_OVERRIDE", str(tmp_path / "store_capabilities.json"))
    monkeypatch.setattr(ss, "_CAPS", None)
    monkeypatch.setattr(ss, "_CAPS_DIRTY", False)
    monkeypatch.setattr(ss, "_PLATFORM_SEARCH_ABSENT", {})
    monkeypatch.setattr(ss, "_GENERIC_SEARCH_ABSENT", {})
    yield


# ---- capability map -----------------------------------------------------------------------------------------------------------------------------

def test_capability_map_is_written_atomically_reloaded_and_expires(tmp_path, monkeypatch):
    ss._caps_set("a.example", "shopify")
    ss._caps_set("b.example", "walled")
    assert ss.flush_store_capabilities() is True
    path = tmp_path / "store_capabilities.json"
    assert json.loads(path.read_text())["a.example"]["platform"] == "shopify"
    assert not list(tmp_path.glob("*.tmp"))                                   # temp file replaced, not left behind
    monkeypatch.setattr(ss, "_CAPS", None)                                    # a new process reads it back
    assert ss.store_capability("a.example") == "shopify"
    real = time.time
    monkeypatch.setattr(ss.time, "time", lambda: real() + ss.STORE_CAPABILITY_TTL_SECONDS + 10)
    assert ss.store_capability("a.example") is None                           # 7-day TTL
    assert ss.store_capability("b.example") is None


def test_known_woo_store_is_asked_only_through_woo():
    ss._caps_set("woo.example", "woo")
    s = _S({"wc/store/v1/products": _R(200, [])})
    assert asyncio.run(ss._platform_search_one(s, "woo.example", "asus")) == []
    assert len(s.calls) == 1 and "wc/store/v1" in s.calls[0]


def test_known_shopify_store_skips_the_woo_probe():
    ss._caps_set("shop.example", "shopify")
    s = _S({"search/suggest.json": _R(200, {"resources": {"results": {"products": []}}})})
    asyncio.run(ss._platform_search_one(s, "shop.example", "asus"))
    assert len(s.calls) == 1 and "suggest.json" in s.calls[0]


def test_timeouts_do_not_set_the_negative_cache_but_404_does():
    s = _S(boom=asyncio.TimeoutError())
    assert asyncio.run(ss._platform_search_one(s, "slow.example", "asus")) == []
    assert "slow.example" not in ss._PLATFORM_SEARCH_ABSENT and ss.store_capability("slow.example") is None
    s2 = _S()
    asyncio.run(ss._platform_search_one(s2, "plain.example", "asus"))
    assert "plain.example" in ss._PLATFORM_SEARCH_ABSENT and ss.store_capability("plain.example") == "html"


def test_generic_search_timeouts_and_server_errors_do_not_set_the_negative_cache():
    asyncio.run(ss._generic_search_one(_S(boom=asyncio.TimeoutError()), "slow.example", "Xbox Series S Console"))
    asyncio.run(ss._generic_search_one(_S({"": _R(503, "")}), "flaky.example", "Xbox Series S Console"))
    asyncio.run(ss._generic_search_one(_S(), "gone.example", "Xbox Series S Console"))
    assert set(ss._GENERIC_SEARCH_ABSENT) == {"gone.example"}


# ---- sweep covers every store ----------------------------------------------------------------------------------------------------------------------

def test_sweep_uses_the_amazon_searcher_for_amazon_sites_and_counts_every_store(monkeypatch):
    asked = []

    async def fake_amazon(query, domain="amazon.com"):
        asked.append(domain)
        return [{"title": "x", "price": 1.0, "currency": "EUR", "url": f"https://www.{domain}/dp/B0ABCDEFGH", "domain": domain, "store_name": domain, "in_stock": True}]

    async def nothing(session, domain, query, *a, **k):
        return []

    monkeypatch.setattr(ss, "search_amazon_live", fake_amazon)
    monkeypatch.setattr(ss, "_platform_search_one", nothing)
    monkeypatch.setattr(ss, "_generic_search_one", nothing)
    events = []
    domains = ["amazon.fr", "amazon.com", "walmart.com", "plain.example"]
    found = asyncio.run(ss.search_platform_stores_live("console", domains, on_progress=events.append, already_searched={"amazon.com", "walmart.com"}))
    assert asked == ["amazon.fr"] and [h["domain"] for h in found] == ["amazon.fr"]      # amazon.com / walmart.com belong to their named sources
    progress = [e for e in events if e["type"] == "stores_progress"]
    assert len(progress) == 4 and progress[-1]["done"] == 4 and all(e["total"] == 4 for e in progress)


def test_discovery_sweeps_all_registry_stores_and_reports_the_real_total(monkeypatch):
    from app.services.store_registry import CANONICAL_STORES
    seen = {}

    async def none(*a, **k):
        return []

    async def fake_sweep(query, domains, **k):
        seen.setdefault("calls", []).append(list(domains))
        seen["already"] = k.get("already_searched")
        return []

    for name in ("search_amazon_live", "search_walmart_live", "search_flipkart_live", "search_meta_stores_live", "search_bhphoto_live", "search_nike_live", "search_newegg_live"):
        monkeypatch.setattr(ss, name, none)
    monkeypatch.setattr(ss, "search_platform_stores_live", fake_sweep)
    _, tel = asyncio.run(ss.discover_cross_store_listings(query=TITLE, target_title=TITLE, brand="ASUS", return_telemetry=True))
    registry = {s["domain"].lower() for s in CANONICAL_STORES if s.get("domain")}
    first = seen["calls"][0]
    assert set(first) == registry and any(d.startswith("amazon.") for d in first) and "walmart.com" in first       # nothing filtered out
    assert tel["stores_scanned_count"] == len(registry)
    assert {"amazon.com", "walmart.com"} <= seen["already"]


def test_later_queries_sweep_the_json_platform_stores_again_and_nothing_is_capped(monkeypatch):
    ss._caps_set("target.com", "shopify")
    calls = []

    async def none(*a, **k):
        return []

    async def fake_sweep(query, domains, **k):
        calls.append((query, list(domains)))
        return []

    async def many(query, *a, **k):
        return [{"title": TITLE, "price": 100.0, "currency": "USD", "url": f"https://store{i}.example/products/asus-dual-5060-ti-16gb", "domain": f"store{i}.example",
                 "store_name": f"s{i}", "in_stock": True} for i in range(40)]

    for name in ("search_amazon_live", "search_walmart_live", "search_flipkart_live", "search_bhphoto_live", "search_nike_live", "search_newegg_live"):
        monkeypatch.setattr(ss, name, none)
    monkeypatch.setattr(ss, "search_meta_stores_live", many)
    monkeypatch.setattr(ss, "search_platform_stores_live", fake_sweep)
    found = asyncio.run(ss.discover_cross_store_listings(query=TITLE, target_title=TITLE, brand="ASUS"))
    assert len(found) == 40                                                      # the old 25-store cap is gone
    assert len(calls) >= 2 and calls[1][1] == ["target.com"]                  # the refined query still reaches the stores known to answer JSON search


def test_amazon_asin_is_tried_on_every_other_amazon_marketplace():
    best = {"amazon.com": {"url": "https://www.amazon.com/dp/B0ABCDEFGH", "title": TITLE, "domain": "amazon.com"}}
    added = ss._add_asin_probes(best, None, TITLE, ["amazon.com", "amazon.fr", "amazon.de", "walmart.com"])
    assert added == 2 and best["amazon.fr"]["url"] == "https://www.amazon.fr/dp/B0ABCDEFGH" and best["amazon.fr"]["price"] is None and "walmart.com" not in best
    only_known = {}
    assert ss._add_asin_probes(only_known, {"B0ZZZZZZZZ"}, TITLE, ["amazon.in", "amazon.nl"]) == 2
    assert ss._add_asin_probes({}, None, TITLE, ["amazon.in"]) == 0


# ---- cheap verification + verify window ----------------------------------------------------------------------------------------------------------------

def _patch_session(monkeypatch, routes):
    import curl_cffi.requests as cr

    class Session(_S):
        def __init__(self, *a, **k):
            super().__init__(routes)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(cr, "AsyncSession", Session)


def test_shopify_product_is_verified_through_its_own_js(monkeypatch):
    _patch_session(monkeypatch, {"/products/asus-dual.js": _R(200, {"title": TITLE, "price": 79999, "compare_at_price": 89999, "available": False, "price_varies": False}),
                                 "cart.js": _R(200, {"currency": "usd"})})
    data = asyncio.run(csd._cheap_verify("https://shop.example/products/asus-dual"))
    assert data.price == 799.99 and data.currency == "USD" and data.original_price == 899.99 and data.in_stock is False and data.in_stock_known is True


def test_woocommerce_product_is_verified_through_the_store_api_slug(monkeypatch):
    row = {"name": TITLE, "is_in_stock": True, "prices": {"price": "59999", "regular_price": "59999", "currency_code": "INR", "currency_minor_unit": 2, "price_range": None}}
    _patch_session(monkeypatch, {"products?slug=asus-dual-card": _R(200, [row])})
    data = asyncio.run(csd._cheap_verify("https://pc.example/product/asus-dual-card/"))
    assert data.price == 599.99 and data.currency == "INR"
    _patch_session(monkeypatch, {"products?slug=": _R(200, [])})
    assert asyncio.run(csd._cheap_verify("https://pc.example/product/missing/")) is None
    assert asyncio.run(csd._cheap_verify("https://plain.example/item/123")) is None


class _P:
    title, brand = TITLE, "ASUS"


def test_unfinished_pages_are_returned_as_leftovers(monkeypatch):
    import app.scraper.cascade as cascade

    class _C:
        async def scrape(self, url):
            if "slow" in url:
                await asyncio.sleep(5)
            return ScrapedData(title=TITLE, price=10.0, currency="USD"), "L1"

    async def no_cheap(url, hint=None):
        return None

    monkeypatch.setattr(cascade, "ScraperCascade", _C)
    monkeypatch.setattr(csd, "_cheap_verify", no_cheap)
    left = []
    out = asyncio.run(csd._verify_candidates(["https://a/fast", "https://a/slow"], _P(), window=0.3, leftover=left))
    assert list(out) == ["https://a/fast"] and left == ["https://a/slow"]


# ---- storing candidates -----------------------------------------------------------------------------------------------------------------------------

async def _product(db):
    p = Product(title=TITLE, canonical_slug="asus-dual-5060ti-test", brand="ASUS", category="Electronics")
    db.add(p)
    await db.commit()
    ctx = await csd._load_context(db, p.id, [])
    return p, ctx


def _item(i, **kw):
    base = {"title": TITLE, "price": 500.0, "currency": "USD", "url": f"https://disc{i}.example/products/asus-dual-5060-ti-16gb", "domain": f"disc{i}.example",
            "store_name": f"Disc {i}", "in_stock": True, "similarity_score": 0.9}
    base.update(kw)
    return base


async def test_out_of_stock_is_kept_as_a_row_and_search_card_has_no_scraped_live_history(test_db):
    p, ctx = await _product(test_db)
    ver = ScrapedData(title=TITLE, price=480.0, currency="USD", in_stock=False, in_stock_known=True)
    ver.resolution_layer, ver.price_source = "L1", "PAGE_DOM"
    unverified, verified_oos = _item(1), _item(2)
    events = []
    found = await csd._apply_candidates(test_db, ctx, [unverified, verified_oos], {verified_oos["url"]: ver}, events.append)
    assert len(found) == 2 and not [e for e in events if e["type"] == "candidate_rejected"]
    rows = {sp.url: sp for sp in (await test_db.execute(select(StoreProduct))).scalars().all()}
    card, oos = rows[unverified["url"]], rows[verified_oos["url"]]
    assert card.price_source == "SEARCH_CARD" and oos.in_stock is False and oos.price_source == "PAGE_DOM"
    hist = (await test_db.execute(select(PriceHistory))).scalars().all()
    assert [h.store_product_id for h in hist] == [oos.id]                      # no history row for the unread search-card listing


async def test_pending_candidate_without_price_is_not_rejected_and_background_upgrades_search_card(test_db, monkeypatch):
    p, ctx = await _product(test_db)
    no_price = _item(3, price=None)
    events = []
    assert await csd._apply_candidates(test_db, ctx, [no_price], {}, events.append, pending={no_price["url"]}) == []
    assert [e["type"] for e in events] == ["candidate_pending"]

    card = _item(4)
    await csd._apply_candidates(test_db, ctx, [card], {}, lambda e: None)
    ver = ScrapedData(title=TITLE, price=450.0, currency="USD", in_stock=True, in_stock_known=True)
    ver.resolution_layer, ver.price_source = "L1", "PAGE_DOM"

    class Factory:
        def __call__(self):
            return self

        async def __aenter__(self):
            return test_db

        async def __aexit__(self, *a):
            return False

    import app.core.database as database

    async def fake_verify(urls, product, **k):
        return {u: ver for u in urls}

    monkeypatch.setattr(database, "async_session_factory", Factory())
    monkeypatch.setattr(csd, "_verify_candidates", fake_verify)
    await csd._verify_in_background(p.id, [card], lambda e: None)
    sp = (await test_db.execute(select(StoreProduct).where(StoreProduct.url == card["url"]))).scalar_one()
    assert sp.price_source == "PAGE_DOM" and sp.current_price == 450.0
    hist = (await test_db.execute(select(PriceHistory).where(PriceHistory.store_product_id == sp.id))).scalars().all()
    assert len(hist) == 1


async def test_auto_discover_hands_unfinished_candidates_to_a_background_task(test_db, monkeypatch):
    p, _ = await _product(test_db)
    cand = _item(5)

    async def fake_discover(**k):
        return [cand], {}

    async def fake_verify(urls, product, **k):
        k["leftover"].extend(urls)
        return {}

    started = []
    monkeypatch.setattr(csd, "discover_cross_store_listings", fake_discover)
    monkeypatch.setattr(csd, "_verify_candidates", fake_verify)
    monkeypatch.setattr(csd, "_start_background_verification", lambda pid, items, emit: started.append((pid, [i["url"] for i in items])))
    res = await csd.auto_discover_competitors_for_product(test_db, p.id)
    assert started == [(p.id, [cand["url"]])] and res["pending_verification"] == 1
    assert len(res["new_listings"]) == 1 and res["new_listings"][0]["verified_on_product_page"] is False
