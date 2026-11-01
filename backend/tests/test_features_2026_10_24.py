"""Features of 2026-10-24: stored-data insights, price-match dossier, archive backup, opt-in search discovery. No network: every fetch is a fake."""
import asyncio
import json
import os
import time
import zipfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.enums import DataSource
from app.models.product import Product
from app.models.review import Review
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.services import archive_backup, insights, price_match_dossier, search_discovery

NOW = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)


# ----------------------------------------------------------------------------- insights: tiers / effective price
def _listing(**kw):
    base = dict(current_price=100.0, currency="USD", in_stock=True, stock_status="in_stock", coupon_discount_pct=None, coupon_discount_amount=None,
                coupon_code=None, coupon_text=None, price_valid_until=None, variants_json=None)
    base.update(kw)
    return SimpleNamespace(**base)


def test_volume_tiers_only_from_a_stored_page_read():
    assert insights.volume_tiers_of(_listing()) is None
    assert insights.volume_tiers_of(_listing(variants_json="not json")) is None
    assert insights.volume_tiers_of(_listing(variants_json=json.dumps({"extras": {"volume_tiers": [], "min_order_quantity": None, "price_hidden_until_cart": None}}))) is None
    snap = {"checked_at": "2026-10-20T00:00:00+00:00", "extras": {"volume_tiers": [{"min_quantity": 1, "max_quantity": 9, "unit_price": 10.0}, {"min_quantity": 10, "max_quantity": None, "unit_price": 8.5}], "min_order_quantity": 2}}
    got = insights.volume_tiers_of(_listing(variants_json=json.dumps(snap)))
    assert [t["unit_price"] for t in got["tiers"]] == [10.0, 8.5] and got["min_order_quantity"] == 2 and got["read_at"].startswith("2026-10-20")


def test_effective_price_requires_stated_unconditional_unexpired_coupon():
    assert insights.effective_price_of(_listing()) is None                                              # no coupon stored
    got = insights.effective_price_of(_listing(coupon_discount_pct=10.0, coupon_text="Extra 10% off with code SAVE10", coupon_code="SAVE10"), NOW)
    assert got["effective_price"] == 90.0 and got["coupon_code"] == "SAVE10" and got["saving"] == 10.0
    assert insights.effective_price_of(_listing(coupon_discount_amount=15.0), NOW)["effective_price"] == 85.0
    assert insights.effective_price_of(_listing(coupon_discount_pct=10.0, in_stock=False), NOW) is None  # out of stock: not buyable
    assert insights.effective_price_of(_listing(coupon_discount_pct=10.0, price_valid_until="2026-10-01"), NOW) is None   # expired
    assert insights.effective_price_of(_listing(coupon_discount_amount=500.0), NOW) is None             # a coupon larger than the price is not applied
    assert insights.effective_price_of(_listing(current_price=None, coupon_discount_pct=10.0), NOW) is None


# ----------------------------------------------------------------------------- insights: review trend
def _reviews(recent, older):
    out = []
    for i, r in enumerate(recent):
        out.append({"rating": r, "review_date": (NOW - timedelta(days=5 + i)).strftime("%Y-%m-%d")})
    for i, r in enumerate(older):
        out.append({"rating": r, "review_date": (NOW - timedelta(days=200 + i)).strftime("%Y-%m-%d")})
    return out


def test_review_trend_says_not_enough_instead_of_stable():
    assert insights.review_trend([], NOW)["available"] is False
    t = insights.review_trend(_reviews([2, 2], [5, 5, 5, 5, 5]), NOW)
    assert t["available"] is False and t["verdict"] is None and "Needs at least" in t["reason"]
    undated = insights.review_trend([{"rating": 5, "review_date": "sometime"}] * 12, NOW)
    assert undated["available"] is False and undated["undated"] == 12


def test_review_trend_detects_a_clear_drop_and_ignores_noise():
    drop = insights.review_trend(_reviews([2, 2, 3, 2, 3, 2], [5, 5, 4, 5, 5, 4, 5]), NOW)
    assert drop["available"] and drop["verdict"] == "lower" and drop["delta"] < -0.4
    rise = insights.review_trend(_reviews([5, 5, 5, 4, 5, 5], [3, 3, 2, 3, 3, 3]), NOW)
    assert rise["verdict"] == "higher"
    flat = insights.review_trend(_reviews([4, 5, 4, 4, 5, 4], [4, 5, 4, 5, 4, 4]), NOW)
    assert flat["verdict"] == "no_clear_change"
    # a half-star difference inside very noisy ratings is not named
    noisy = insights.review_trend(_reviews([1, 5, 1, 5, 3, 3], [5, 1, 5, 1, 5, 3, 4, 2]), NOW)
    assert noisy["verdict"] == "no_clear_change"


@pytest.mark.parametrize("text,ok", [("2026-03-04", True), ("March 3, 2026", True), ("3 March 2026", True), ("Reviewed in the United States on March 3, 2026", True),
                                     ("2026-03-04T10:00:00Z", True), ("", False), ("yesterday", False), (None, False)])
def test_review_date_parsing_never_invents_a_date(text, ok):
    assert (insights.parse_review_date(text) is not None) is ok


# ----------------------------------------------------------------------------- insights: unit costs
def test_unit_costs_only_from_stated_figures():
    ssd = insights.unit_costs("Samsung 990 EVO 2TB NVMe SSD", 160.0, "USD")
    assert ssd == [{"kind": "per_tb", "label": "per TB", "value": 80.0, "currency": "USD", "read_from": "2TB"}]
    assert insights.unit_costs("SanDisk 512GB microSD card", 51.2)[0]["value"] == 102.4                  # 512 GB = 0.5 TB (1024-based)
    pack = insights.unit_costs("Duracell AA Batteries 24 Pack", 24.0)
    assert pack[0]["kind"] == "per_unit" and pack[0]["value"] == 1.0
    assert insights.unit_costs("Whey Protein Powder 2 kg", 40.0)[0] == {"kind": "per_100g", "label": "per 100 g", "value": 2.0, "currency": "", "read_from": "2 kg"}
    assert insights.unit_costs("Olive Oil 500 ml", 10.0)[0]["kind"] == "per_100ml"
    # nothing stated, or ambiguous: nothing returned
    assert insights.unit_costs("Apple iPhone 15 Pro 256GB", 999.0) == []                                  # a phone's GB is not a storage-device price
    assert insights.unit_costs("Laptop 16GB RAM 1TB SSD", 999.0) == []                                    # two different parts
    assert insights.unit_costs("Wireless Mouse", 20.0) == []
    assert insights.unit_costs("Samsung SSD 1TB", None) == []
    assert insights.unit_costs("Samsung SSD 1TB", 0) == []


def test_unit_costs_do_not_read_se_inside_other_words():
    # the ported spec_intelligence flagged any title containing "se" (case, base...) as a "Lite/SE edition"; this module has no such rule
    assert insights.unit_costs("Phone case base set", 10.0) == []


# ----------------------------------------------------------------------------- price-match dossier
def _sp(store, domain, price, **kw):
    base = dict(id=1, url=f"https://{domain}/p/1", current_price=price, currency="USD", in_stock=True, stock_status="in_stock", condition="new", seller_name=None,
                seller_type=None, price_source="PAGE_STRUCTURED", price_corroboration="agree", last_scraped_at=NOW - timedelta(days=1), data_source=DataSource.SCRAPED_LIVE,
                variants_json=None, store=SimpleNamespace(name=store, domain=domain))
    base.update(kw)
    return SimpleNamespace(**base)


PRODUCT = SimpleNamespace(id=7, title="Sony WH-1000XM5", brand="Sony", gtin=None, mpn="WH1000XM5")


def test_dossier_builds_a_claim_with_evidence_and_unknowns_stated():
    d = price_match_dossier.build_dossier(PRODUCT, [_sp("Best Buy", "bestbuy.com", 399.99), _sp("Amazon", "amazon.com", 348.0), _sp("Target", "target.com", 379.0)], "USD", NOW)
    assert d["eligible"] and len(d["claims"]) == 2
    top = d["claims"][0]
    assert top["claim_to"] == "Best Buy" and top["competitor"] == "Amazon" and top["difference"] == 51.99
    assert top["policy_url"] and top["competitor_listed_as_qualifying"] is True
    assert top["evidence"]["competitor_listing"]["seller"] == "not stated" and top["evidence"]["competitor_listing"]["condition"] == "new"
    md = price_match_dossier.to_markdown(d)
    assert "Price-match dossier: Sony WH-1000XM5" in md and "not stated" in md and "Confirm the current terms" in md and "Message to paste" in md
    assert "Customer Service" not in md and "1-888" not in md             # no invented phone numbers / policy day limits


def test_dossier_excludes_what_cannot_back_a_claim():
    listings = [_sp("Best Buy", "bestbuy.com", 399.99), _sp("Amazon", "amazon.com", 300.0, in_stock=False),
                _sp("Newegg", "newegg.com", 250.0, condition="refurbished"), _sp("Target", "target.com", 310.0, data_source=DataSource.STALE),
                _sp("Walmart", "walmart.com", None)]
    d = price_match_dossier.build_dossier(PRODUCT, listings, "USD", NOW)
    assert d["eligible"] is False and "Needs at least two" in d["message"]
    reasons = {e["store"]: e["excluded_because"] for e in d["excluded"]}
    assert reasons["Amazon"] == "out of stock" and "refurbished" in reasons["Newegg"] and "stale" in reasons["Target"] and reasons["Walmart"] == "no price stored"


def test_dossier_flags_old_readings_and_ignores_tiny_differences():
    old = _sp("Amazon", "amazon.com", 348.0, last_scraped_at=NOW - timedelta(days=30))
    d = price_match_dossier.build_dossier(PRODUCT, [_sp("Best Buy", "bestbuy.com", 399.99), old], "USD", NOW)
    assert d["claims"][0]["stale_readings"] == ["Amazon"] and "Re-check before claiming" in price_match_dossier.to_markdown(d)
    same = price_match_dossier.build_dossier(PRODUCT, [_sp("Best Buy", "bestbuy.com", 100.0), _sp("Amazon", "amazon.com", 99.5)], "USD", NOW)
    assert same["eligible"] is False


# ----------------------------------------------------------------------------- API (stored data)
async def _seed(db_session):
    store = (await db_session.execute(select(Store).where(Store.domain == "target.com"))).scalar_one()
    other = (await db_session.execute(select(Store).where(Store.domain != "target.com"))).scalars().first()
    p = Product(title="Kingston 2TB NVMe SSD", canonical_name="kingston-2tb-ssd", category="Electronics")
    db_session.add(p)
    await db_session.flush()
    snap = json.dumps({"checked_at": "2026-10-20T00:00:00+00:00", "extras": {"volume_tiers": [{"min_quantity": 1, "max_quantity": 4, "unit_price": 120.0}, {"min_quantity": 5, "max_quantity": None, "unit_price": 110.0}]}})
    a = StoreProduct(store_id=store.id, product_id=p.id, url="https://target.com/kingston", current_price=120.0, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE,
                     coupon_discount_pct=10.0, coupon_text="Extra 10% off with code SAVE10", coupon_code="SAVE10", variants_json=snap, last_scraped_at=datetime.now(timezone.utc))
    b = StoreProduct(store_id=other.id, product_id=p.id, url=f"https://{other.domain}/kingston", current_price=140.0, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE,
                     last_scraped_at=datetime.now(timezone.utc))
    db_session.add_all([a, b])
    await db_session.flush()
    for i in range(6):
        db_session.add(Review(store_product_id=a.id, rating=2.0, body="x", review_date=(datetime.now(timezone.utc) - timedelta(days=3 + i)).strftime("%Y-%m-%d")))
        db_session.add(Review(store_product_id=a.id, rating=5.0, body="x", review_date=(datetime.now(timezone.utc) - timedelta(days=300 + i)).strftime("%Y-%m-%d")))
    await db_session.commit()
    return p


@pytest.mark.asyncio
async def test_insights_endpoint_on_stored_rows(client, db_session):
    p = await _seed(db_session)
    r = await client.get(f"/api/v1/insights/product/{p.id}?currency=USD")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["volume_tiers"][0]["tiers"][1]["unit_price"] == 110.0
    assert body["effective_prices"][0]["effective_price"] == 108.0 and body["effective_prices"][0]["coupon_code"] == "SAVE10"
    assert body["review_trend"]["available"] and body["review_trend"]["verdict"] == "lower"
    assert body["unit_costs"]["items"][0]["kind"] == "per_tb"
    assert (await client.get("/api/v1/insights/product/99999")).status_code == 404


@pytest.mark.asyncio
async def test_insights_endpoint_says_nothing_when_nothing_is_stored(client, db_session):
    store = (await db_session.execute(select(Store).where(Store.domain == "target.com"))).scalar_one()
    p = Product(title="Mystery Gadget", canonical_name="mystery-gadget", category="Electronics")
    db_session.add(p)
    await db_session.flush()
    db_session.add(StoreProduct(store_id=store.id, product_id=p.id, url="https://target.com/m", current_price=10.0, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE))
    await db_session.commit()
    body = (await client.get(f"/api/v1/insights/product/{p.id}")).json()
    assert body["volume_tiers"] == [] and body["effective_prices"] == [] and body["unit_costs"] is None
    assert body["review_trend"]["available"] is False and body["review_trend"]["verdict"] is None


@pytest.mark.asyncio
async def test_price_match_markdown_export_and_repaired_endpoint(client, db_session):
    p = await _seed(db_session)
    md = await client.get(f"/api/v1/insights/product/{p.id}/price-match?format=markdown")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert "attachment" in md.headers["content-disposition"] and "Price-match dossier: " in md.text and "kingston" in md.text.lower()
    js = await client.get(f"/api/v1/products/{p.id}/price-match")      # used to answer 500 (wrong call signature)
    assert js.status_code == 200 and js.json()["eligible"] is True
    assert (await client.get(f"/api/v1/products/{p.id}/depreciation")).status_code == 410      # modelled resale curves are not offered
    assert (await client.get(f"/api/v1/products/{p.id}/ghost-pricing")).status_code == 410
    assert (await client.get(f"/api/v1/products/{p.id}/geo-arbitrage")).status_code == 501


@pytest.mark.asyncio
async def test_compare_card_carries_unit_costs(client, db_session):
    from app.api.compare import _product_card
    p = await _seed(db_session)
    full = (await db_session.execute(select(Product).where(Product.id == p.id))).scalar_one()
    from sqlalchemy.orm import selectinload
    full = (await db_session.execute(select(Product).options(selectinload(Product.listings).selectinload(StoreProduct.store)).where(Product.id == p.id))).scalar_one()
    card = _product_card(full, "USD")
    assert card["unit_costs"][0]["value"] == 60.0       # 2 TB at the best price 120


# ----------------------------------------------------------------------------- archive backup
def _make_archive(root, files=3):
    for i in range(files):
        d = root / "products" / f"{i + 1}-item" / "stores" / "x.com"
        d.mkdir(parents=True)
        (d / "listing.json").write_text(json.dumps({"i": i}))
    (root / "products" / "INDEX.json").write_text("[]")


def test_backup_creates_verifies_and_keeps_the_newest_seven(tmp_path):
    _make_archive(tmp_path)
    for day in range(1, 10):
        stamp = datetime(2026, 10, day, 3, 0, tzinfo=timezone.utc)
        res = archive_backup.run_backup(str(tmp_path), keep=7, now=stamp, force=True)
        assert res["status"] == "created"
    names = [b["name"] for b in archive_backup.list_backups(str(tmp_path))]
    assert len(names) == 7 and names[0].endswith("20261009-030000.zip") and names[-1].endswith("20261003-030000.zip")
    with zipfile.ZipFile(tmp_path / "backups" / names[0]) as zf:
        assert zf.testzip() is None
        members = set(zf.namelist())
    assert "products/INDEX.json" in members and "products/1-item/stores/x.com/listing.json" in members
    assert not any(n.startswith("backups") for n in members)
    assert not list((tmp_path / "backups").glob("*.part"))


def test_backup_skips_when_unchanged_and_runs_again_after_a_change(tmp_path):
    _make_archive(tmp_path)
    first = archive_backup.run_backup(str(tmp_path), now=datetime(2026, 10, 1, tzinfo=timezone.utc))
    assert first["status"] == "created"
    again = archive_backup.run_backup(str(tmp_path), now=datetime(2026, 10, 2, tzinfo=timezone.utc))
    assert again["status"] == "unchanged" and len(archive_backup.list_backups(str(tmp_path))) == 1
    f = tmp_path / "products" / "1-item" / "stores" / "x.com" / "listing.json"
    future = time.time() + 120
    f.write_text("{}")
    os.utime(f, (future, future))
    third = archive_backup.run_backup(str(tmp_path), now=datetime(2026, 10, 3, tzinfo=timezone.utc))
    assert third["status"] == "created"


def test_backup_prune_touches_only_backup_named_files(tmp_path):
    _make_archive(tmp_path)
    (tmp_path / "backups").mkdir()
    keepme = tmp_path / "backups" / "notes.txt"
    keepme.write_text("mine")
    for day in range(1, 5):
        archive_backup.run_backup(str(tmp_path), keep=2, now=datetime(2026, 10, day, tzinfo=timezone.utc), force=True)
    assert keepme.exists() and len(archive_backup.list_backups(str(tmp_path))) == 2


def test_backup_with_no_archive_reports_it(tmp_path):
    assert archive_backup.run_backup(str(tmp_path))["status"] == "nothing_to_back_up"


@pytest.mark.asyncio
async def test_backup_endpoints(client, tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    _make_archive(tmp_path)
    run = await client.post("/api/v1/insights/backups/run")
    assert run.status_code == 200 and run.json()["status"] == "created"
    listing = (await client.get("/api/v1/insights/backups")).json()
    assert listing["keep"] == 7 and len(listing["backups"]) == 1


# ----------------------------------------------------------------------------- search discovery
RESULTS_HTML = """<html><body>
<div class="result"><h2 class="result__title"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.bestbuy.com%2Fsite%2Fsony-wh1000xm5%2F6505727.p%3FskuId%3D6505727">Sony WH-1000XM5 - Best Buy</a></h2></div>
<div class="result"><h2 class="result__title"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.bestbuy.com%2Fsite%2Fsearchpage.jsp%3Fst%3Dsony">Search results</a></h2></div>
<div class="result"><h2 class="result__title"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Frandom-blog.example%2Freview-of-sony">Blog review</a></h2></div>
<div class="result"><h2 class="result__title"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.amazon.com%2Fdp%2FB09XS7JWHH">Sony XM5 Amazon</a></h2></div>
</body></html>"""
ROBOTS_OPEN = "User-agent: *\nDisallow: /private\n"
ROBOTS_CLOSED = "User-agent: *\nDisallow: /\n"


class FakeNet:
    def __init__(self, robots=(200, ROBOTS_OPEN), page=(200, RESULTS_HTML)):
        self.robots, self.page, self.calls = robots, page, []

    async def __call__(self, url):
        self.calls.append(url)
        return self.robots if url.endswith("/robots.txt") else self.page


@pytest.fixture(autouse=True)
def _reset_search_state():
    search_discovery._robots_cache.clear()
    search_discovery._last_request_at = 0.0
    yield
    search_discovery._robots_cache.clear()


async def _no_sleep(_s):
    return None


@pytest.mark.asyncio
async def test_search_discovery_is_off_by_default_and_requests_nothing():
    from app.core.config import settings
    assert settings.ENABLE_SEARCH_DISCOVERY is False
    net = FakeNet()
    assert await search_discovery.find_candidates("Sony WH-1000XM5", "4548736134461", fetch=net) == []
    assert net.calls == []


@pytest.mark.asyncio
async def test_search_discovery_returns_only_price_less_store_product_candidates():
    net = FakeNet()
    got = await search_discovery.find_candidates("Sony WH-1000XM5", None, fetch=net, enabled=True, sleep=_no_sleep)
    urls = [c["url"] for c in got]
    assert any("bestbuy.com/site/sony-wh1000xm5" in u for u in urls) and any("amazon.com/dp/B09XS7JWHH" in u for u in urls)
    assert not any("searchpage" in u or "random-blog" in u for u in urls)      # search page and non-store domains are not candidates
    assert all(c["price"] is None and c["discovered_via"] == "search_engine" for c in got)
    assert net.calls[0].endswith("/robots.txt")


@pytest.mark.asyncio
async def test_search_discovery_obeys_robots_txt():
    closed = FakeNet(robots=(200, ROBOTS_CLOSED))
    assert await search_discovery.find_candidates("Sony WH-1000XM5", None, fetch=closed, enabled=True, sleep=_no_sleep) == []
    assert closed.calls == ["https://html.duckduckgo.com/robots.txt"]            # the results page itself was never requested
    search_discovery._robots_cache.clear()
    unreadable = FakeNet(robots=(503, ""))
    assert await search_discovery.find_candidates("Sony WH-1000XM5", None, fetch=unreadable, enabled=True, sleep=_no_sleep) == []
    assert len(unreadable.calls) == 1
    search_discovery._robots_cache.clear()
    absent = FakeNet(robots=(404, ""))
    assert await search_discovery.find_candidates("Sony WH-1000XM5", None, fetch=absent, enabled=True, sleep=_no_sleep)


@pytest.mark.asyncio
async def test_search_discovery_stops_on_a_challenge_or_error_page_without_workarounds():
    blocked = FakeNet(page=(403, "<html>verify you are human</html>"))
    assert await search_discovery.find_candidates("Sony WH-1000XM5", "4548736134461", fetch=blocked, enabled=True, sleep=_no_sleep) == []
    assert len([c for c in blocked.calls if not c.endswith("robots.txt")]) == 1   # one request, then it stops: no retry with another identity


@pytest.mark.asyncio
async def test_search_discovery_is_rate_limited():
    waits = []

    async def record_sleep(seconds):
        waits.append(seconds)

    net = FakeNet()
    await search_discovery.find_candidates("Sony WH-1000XM5", "4548736134461", fetch=net, enabled=True, sleep=record_sleep)
    assert len([c for c in net.calls if not c.endswith("robots.txt")]) == 2       # GTIN query and title query
    assert waits and waits[-1] > 0                                              # the second request waited for the interval


def test_build_queries_uses_a_valid_gtin_and_the_title():
    assert search_discovery.build_queries("Sony WH-1000XM5", "4548736134461") == ["4548736134461", "Sony WH-1000XM5 buy"]
    assert search_discovery.build_queries("Sony WH-1000XM5", "123") == ["Sony WH-1000XM5 buy"]


def test_search_candidates_are_tagged_in_the_archive_discovery_event(monkeypatch):
    from app.services import archive_hooks, cross_store_discovery
    seen = {}
    monkeypatch.setattr(archive_hooks, "note_discovery", lambda pid, decision, item, reason, phase, **extra: seen.update(extra=extra, decision=decision))
    cross_store_discovery._archive_decision(1, "rejected", {"url": "https://x.com/p/1", "discovered_via": "search_engine"}, "its page is a different product", "foreground")
    assert seen["extra"]["source"] == "search_engine" and seen["decision"] == "rejected"


@pytest.mark.asyncio
async def test_candidates_still_go_through_identity_verification(db_session, monkeypatch):
    """A search-engine candidate for a different product is rejected by the existing page check; one that matches is stored with the page's own price."""
    from app.services import cross_store_discovery as csd
    store = (await db_session.execute(select(Store).where(Store.domain == "target.com"))).scalar_one()
    p = Product(title="Sony WH-1000XM5 Wireless Headphones", brand="Sony", canonical_name="sony-xm5", category="Electronics")
    db_session.add(p)
    await db_session.flush()
    db_session.add(StoreProduct(store_id=store.id, product_id=p.id, url="https://target.com/sony", current_price=399.0, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE))
    await db_session.commit()

    wrong = {"title": "Sony WH-1000XM4 Headphones", "url": "https://www.bestbuy.com/site/sony-wh1000xm4/6408356.p", "domain": "bestbuy.com", "store_name": "Best Buy", "price": None,
             "sku": "", "discovered_via": "search_engine", "similarity_score": 0.9}

    async def fake_discover(**kwargs):
        assert kwargs.get("gtin") is None
        return [dict(wrong)], {}

    async def fake_verify(urls, product, **kw):
        return {u: csd._MISMATCH for u in urls}

    monkeypatch.setattr(csd, "discover_cross_store_listings", fake_discover)
    monkeypatch.setattr(csd, "_verify_candidates", fake_verify)
    csd._MISMATCH_TITLES.clear()
    out = await csd.auto_discover_competitors_for_product(db_session, p.id)
    assert out["new_listings"] == []                                          # the unverified lead never became a listing
    rows = (await db_session.execute(select(StoreProduct).where(StoreProduct.product_id == p.id))).scalars().all()
    assert len(rows) == 1
