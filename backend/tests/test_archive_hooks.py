"""Hooks from the scraping / discovery / image / specs code into the per-product archive: queued, safe, never blocking, and what each one writes."""
import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models.product import Product
from app.models.review import Review
from app.models.store_product import StoreProduct
from app.scraper.base_parser import ScrapedData
from app.services import archive_hooks as hooks
from app.services import product_archive as pa
from tests.test_price_integrity import seeded_listing  # noqa: F401  (a real product + listing in the isolated test database)
from tests.test_sweep_and_discovery_round import TITLE, _item, _product


@pytest.fixture
def arch(tmp_path, monkeypatch):
    root = tmp_path / "products"
    monkeypatch.setitem(pa._state, "root", root)
    monkeypatch.setattr(hooks, "RETRY_DELAYS", (0.05, 0.05, 0.05, 0.05))
    hooks.force_enabled(True)
    yield root
    hooks.flush()
    hooks.force_enabled(False)


def _folder(root: Path, pid: int, title: str = "Widget", slug: str = "widget") -> Path:
    pdir = root / f"{pid}-{slug}"
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "product.json").write_text(json.dumps({"id": pid, "title": title}), encoding="utf-8")
    return pdir


def _page(text: str) -> str:
    """A product-page-sized document (tiny pages are treated as walls by the cascade's challenge detector, as they would be live)."""
    return "<html><head><title>Product</title></head><body>" + f"<p>{text}</p>" + "<div>product description and specifications for this item</div>" * 80 + "</body></html>"


def _events(pdir: Path):
    return pa.read_jsonl(pdir / "events.jsonl")


# ---- plumbing ---------------------------------------------------------------------------------------------------------------------------------

def test_hooks_are_inert_unless_the_archive_is_installed(tmp_path, monkeypatch):
    root = tmp_path / "products"
    monkeypatch.setitem(pa._state, "root", root)
    hooks.force_enabled(False)
    assert hooks.enabled() is False
    assert hooks.note_page(1, "https://a.example/p", "<html>x</html>") is False
    assert hooks.note_event(1, "x") is False and hooks.note_images(1, ["https://a/i.jpg"], "a") is False
    assert not root.exists()


def test_hooks_never_raise_even_when_the_write_fails(arch, monkeypatch):
    _folder(arch, 1)
    monkeypatch.setattr(pa, "archive_page", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    assert hooks.note_page(1, "https://a.example/p", "<html>x</html>") is True        # queued; the failure happens (and is logged) in the worker
    assert hooks.flush()


def test_the_queue_is_bounded(arch, monkeypatch):
    monkeypatch.setattr(hooks, "MAX_QUEUE", 0)
    assert hooks.note_event(1, "x") is False


# ---- pages ------------------------------------------------------------------------------------------------------------------------------------

def test_note_page_keeps_the_last_three_per_store_with_provenance(arch):
    pdir = _folder(arch, 5)
    for i in range(5):
        assert hooks.note_page(5, f"https://www.shop.example/p?{i}", f"<html>page {i}</html>", layer="L1_HTTPX", kind="scrape", observed_at=f"2026-10-2{i}T10:00:00+00:00")
    assert hooks.flush()
    folder = pdir / "stores" / "shop.example" / "pages"
    assert len(list(folder.glob("*.html.gz"))) == 3
    idx = json.loads((folder / "index.json").read_text())["pages"]
    assert len(idx) == 3 and all(v["layer"] == "L1_HTTPX" and v["url"].startswith("https://www.shop.example/p?") and v["observed_at"] for v in idx.values())
    import gzip
    newest = sorted(folder.glob("*.html.gz"))[-1]
    assert "page 4" in gzip.decompress(newest.read_bytes()).decode()
    assert [r["id"] for r in json.loads((arch / "INDEX.json").read_text())["products"]] == [5]


def test_the_same_page_is_stored_once(arch):
    pdir = _folder(arch, 5)
    hooks.note_page(5, "https://shop.example/p", "<html>same</html>", layer="L1")
    hooks.note_page(5, "https://shop.example/p", "<html>same</html>", layer="L1")
    assert hooks.flush()
    assert len(list((pdir / "stores" / "shop.example" / "pages").glob("*.html.gz"))) == 1


def test_a_page_for_a_product_without_a_folder_waits_for_the_archive_writer(arch):
    assert hooks.note_page(9, "https://shop.example/p", "<html>late</html>", layer="L2")
    import time
    time.sleep(0.08)
    pdir = _folder(arch, 9)                                                       # the archive writer builds the folder a moment later
    assert hooks.flush()
    assert len(list((pdir / "stores" / "shop.example" / "pages").glob("*.html.gz"))) == 1
    assert not list(arch.glob("9-product"))                                        # the hook never invents a folder of its own


def test_page_capture_skips_walls_and_pages_the_price_did_not_come_from():
    from app.scraper import cascade as c
    good = _page("Widget $5")
    t_seen = c.LAST_SEEN_PAGE.set("")           # other tests may have left a page in this context
    tok = c._LAST_HTML.set(good)
    try:
        assert hooks.current_scrape_page(ScrapedData(title="Widget", price=5.0)) == good
        card = ScrapedData(title="Widget", price=5.0)
        card.price_source = "SEARCH_CARD"
        assert hooks.current_scrape_page(card) == ""
        c._LAST_HTML.set("<html><body>Just a moment... verify you are human</body></html>")
        assert hooks.current_scrape_page(ScrapedData(title="Widget", price=5.0)) == ""
        c._LAST_HTML.set("")
        assert hooks.current_scrape_page(None) == ""
    finally:
        c._LAST_HTML.reset(tok)
        c.LAST_SEEN_PAGE.reset(t_seen)


# ---- scheduler / rescrape / extension ---------------------------------------------------------------------------------------------------------

async def _make_folder_from_db(pid, root):
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as s:
        snap = await pa.load_snapshot(s, pid)
    return pa.write_product_archive(snap, root=root)


async def test_scheduler_archives_the_page_and_images_of_an_accepted_reading(seeded_listing, arch, monkeypatch):  # noqa: F811
    import app.services.scheduler as scheduler
    from app.scraper import cascade as c, polite_scraper
    from app.scraper.cascade import scraper_cascade
    product_id, _ = seeded_listing
    pdir = await _make_folder_from_db(product_id, arch)

    async def fake_slot(_d):
        return None

    async def fake_scrape(_url):
        c._LAST_HTML.set(_page("Sanity Widget 3000 $101.00"))      # the cascade leaves the page it read in task-local state
        d = ScrapedData(title="Sanity Widget 3000", price=101.0, currency="USD")
        d.image_candidates = ["https://img.sanity.example/a.jpg", "https://img.sanity.example/b.jpg"]
        return d, "L1_HTTPX"

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    await scheduler.check_single_product(product_id)
    assert hooks.flush()
    folder = pdir / "stores" / "sanity-shop.example" / "pages"
    pages = json.loads((folder / "index.json").read_text())["pages"]
    assert len(pages) == 1 and next(iter(pages.values()))["layer"] == "L1_HTTPX" and next(iter(pages.values()))["kind"] == "scrape"
    imgs = {i["url"]: i for i in json.loads((pdir / "images" / "index.json").read_text())["images"]}
    assert imgs["https://img.sanity.example/a.jpg"]["rank"] == 0 and imgs["https://img.sanity.example/b.jpg"]["ranks"] == {"sanity-shop.example": 1}
    assert imgs["https://img.sanity.example/a.jpg"]["hash"] and "scheduler" in imgs["https://img.sanity.example/a.jpg"]["sources"]


async def test_rescrape_archives_the_page_of_each_accepted_store(seeded_listing, arch, monkeypatch):  # noqa: F811
    from app.core.database import AsyncSessionLocal
    from app.scraper import cascade as c
    from app.services import rescrape
    product_id, _ = seeded_listing
    pdir = await _make_folder_from_db(product_id, arch)

    class FakeCascade:
        async def scrape(self, url):
            c._LAST_HTML.set(_page("rescraped $100.50"))
            return ScrapedData(title="Sanity Widget 3000", price=100.5, currency="USD"), "L2_CURL"

    monkeypatch.setattr(rescrape, "ScraperCascade", FakeCascade)
    async with AsyncSessionLocal() as db:
        res = await rescrape.rescrape_product(db, product_id)
    assert res["refreshed_count"] == 1
    assert hooks.flush()
    pages = json.loads((pdir / "stores" / "sanity-shop.example" / "pages" / "index.json").read_text())["pages"]
    rec = next(iter(pages.values()))
    assert rec["layer"] == "L2_CURL" and rec["kind"] == "rescrape" and rec["url"] == "https://sanity-shop.example/widget" and rec["observed_at"]


async def test_a_failed_rescrape_archives_nothing(seeded_listing, arch, monkeypatch):  # noqa: F811
    from app.core.database import AsyncSessionLocal
    from app.services import rescrape
    product_id, _ = seeded_listing
    pdir = await _make_folder_from_db(product_id, arch)

    class FakeCascade:
        async def scrape(self, url):
            return None, "FAILED"

    monkeypatch.setattr(rescrape, "ScraperCascade", FakeCascade)
    async with AsyncSessionLocal() as db:
        res = await rescrape.rescrape_product(db, product_id)
    assert res["failed_count"] == 1 and hooks.flush()
    assert not list((pdir / "stores").rglob("*.html.gz"))


EXT_PAGE = """<html><head><title>Linen Shirt Navy | Example Store</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Linen Shirt Navy","image":["https://img.example-store.com/s.jpg","https://img.example-store.com/t.jpg"],
"sku":"LS-NAVY","offers":{"@type":"Offer","price":"49.99","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head>
<body><h1>Linen Shirt Navy</h1><button>Add to cart</button></body></html>"""


async def test_extension_ingest_archives_the_rendered_page_and_images(client, db_session, arch):
    url = "https://www.example-store.com/products/linen-shirt-navy"
    resp = await client.post("/api/v1/extension/ingest", json={"url": url, "html": EXT_PAGE, "title": "x"})
    assert resp.json()["success"] is True
    pid = resp.json()["product_id"]
    snap = await pa.load_snapshot(db_session, pid)
    pdir = pa.write_product_archive(snap, root=arch)         # the archive writer creates the folder after the commit; queued hooks retry until it exists
    assert hooks.flush()
    pages = json.loads((pdir / "stores" / "example-store.com" / "pages" / "index.json").read_text())["pages"]
    assert [v["kind"] for v in pages.values()] == ["ext"] and next(iter(pages.values()))["layer"] == "BROWSER_EXTENSION"
    pa.write_product_archive(await pa.load_snapshot(db_session, pid), root=arch)      # the writer's own pick-up of extension_pages/ is recognised as the same page
    assert len(list((pdir / "stores" / "example-store.com" / "pages").glob("*.html.gz"))) == 1
    imgs = {i["url"]: i for i in json.loads((pdir / "images" / "index.json").read_text())["images"]}
    assert imgs["https://img.example-store.com/t.jpg"]["stores"] == ["example-store.com"] and "ingest" in imgs["https://img.example-store.com/t.jpg"]["sources"]


def test_a_snippet_never_pushes_a_full_page_out(arch):
    pdir = _folder(arch, 3)
    hooks.note_page(3, "https://shop.example/p", "<html>full page</html>", layer="L1")
    assert hooks.flush()
    snap = {"product": {"id": 3, "title": "Widget", "slug": "widget", "brand": None, "category": None, "gtin": None, "mpn": None, "description": None, "image_url": None,
                        "images_raw": [], "created_at": None, "updated_at": None},
            "listings": [{"store_product_id": 1, "store_id": 1, "store_name": "Shop", "domain": "shop.example", "country": None, "url": "https://shop.example/p", "current_price": 1.0,
                          "original_price": None, "currency": "USD", "in_stock": True, "stock_status": None, "condition": None, "data_source": None, "layer": None,
                          "price_source": None, "price_corroboration": None, "price_witness": None, "location_used": None, "ships_to_location": None, "ships_to_postal": None,
                          "observed_at": "2026-10-24T00:00:00+00:00", "scrape_error": None, "scrape_attempt_count": 1, "scrape_success_count": 1, "winning_selector": None,
                          "discount_percent": None, "seller_name": None, "seller_type": None, "shipping_cost": None, "shipping_note": None, "free_shipping_threshold": None,
                          "coupon": {}, "variants": None, "rating": None, "review_count": None, "delivery_stated": {}, "market": {}, "html_snapshot": "<b>$1</b>",
                          "created_at": None, "updated_at": None, "history": [], "reviews": [], "stock_events": []}]}
    pa.write_product_archive(snap, root=arch)
    names = [p.name for p in (pdir / "stores" / "shop.example" / "pages").glob("*.html.gz")]
    assert len(names) == 1 and "_snippet_" not in names[0]


# ---- discovery --------------------------------------------------------------------------------------------------------------------------------

async def test_discovery_records_accepted_rejected_and_pending_with_reasons(test_db, arch):
    from app.services import cross_store_discovery as csd
    p, ctx = await _product(test_db)
    pdir = _folder(arch, p.id, TITLE, "asus")
    ok, search_page, no_price = _item(1), _item(2, url="https://disc2.example/search?q=asus"), _item(3, price=None)
    ver = ScrapedData(title=TITLE, price=480.0, currency="USD", in_stock=True, in_stock_known=True)
    ver.resolution_layer, ver.price_source = "L1", "PAGE_DOM"
    await csd._apply_candidates(test_db, ctx, [ok, search_page], {ok["url"]: ver}, lambda e: None)
    await csd._apply_candidates(test_db, ctx, [no_price], {}, lambda e: None, pending={no_price["url"]})
    assert hooks.flush()
    ev = {(e["detail"]["decision"], e["store"]): e["detail"] for e in _events(pdir) if e["type"] == "discovery"}
    assert ev[("accepted", "disc1.example")]["reason"] and ev[("accepted", "disc1.example")]["price"] == 480.0 and ev[("accepted", "disc1.example")]["phase"] == "foreground"
    assert "not a single product page" in ev[("rejected", "disc2.example")]["reason"]
    assert ev[("pending", "disc3.example")]["reason"].startswith("its product page is still being read")


async def test_background_verification_outcome_is_recorded(test_db, arch, monkeypatch):
    from app.services import cross_store_discovery as csd
    import app.core.database as database
    p, ctx = await _product(test_db)
    pdir = _folder(arch, p.id, TITLE, "asus")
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

    async def fake_verify(urls, product, **k):
        return {u: ver for u in urls}

    monkeypatch.setattr(database, "async_session_factory", Factory())
    monkeypatch.setattr(csd, "_verify_candidates", fake_verify)
    await csd._verify_in_background(p.id, [card], lambda e: None)
    assert hooks.flush()
    details = [e["detail"] for e in _events(pdir) if e["type"] == "discovery" and e["detail"]["phase"] == "background"]
    assert {d["decision"] for d in details} == {"accepted", "summary"}
    assert next(d for d in details if d["decision"] == "summary")["stored"] == 1


# ---- images -----------------------------------------------------------------------------------------------------------------------------------

def test_images_merge_across_stores_with_ranks_and_survive_the_archive_writer(arch):
    pdir = _folder(arch, 4)
    hooks.note_images(4, ["https://a.example/1.jpg", "https://a.example/2.jpg"], store="www.a.example", source="ingest")
    hooks.note_images(4, ["https://b.example/x.jpg", "https://a.example/2.jpg"], store="b.example", source="rescrape")
    assert hooks.flush()
    imgs = {i["url"]: i for i in json.loads((pdir / "images" / "index.json").read_text())["images"]}
    two = imgs["https://a.example/2.jpg"]
    assert two["stores"] == ["a.example", "b.example"] and two["ranks"] == {"a.example": 1, "b.example": 1} and two["rank"] == 1
    assert two["sources"] == ["ingest", "rescrape"] and two["hash"]
    # a later archive rewrite keeps these entries and their extra keys
    snap = {"product": {"id": 4, "title": "Widget", "slug": "widget", "brand": None, "category": None, "gtin": None, "mpn": None, "description": None, "image_url": "https://a.example/1.jpg",
                        "images_raw": ["https://a.example/1.jpg"], "created_at": None, "updated_at": None}, "listings": []}
    pa.write_product_archive(snap, root=arch)
    after = {i["url"]: i for i in json.loads((pdir / "images" / "index.json").read_text())["images"]}
    assert set(after) == set(imgs) and after["https://a.example/2.jpg"]["ranks"] == two["ranks"]


def test_staged_image_keeps_the_original_and_records_the_staged_path(arch):
    pdir = _folder(arch, 6)
    staged = pdir / "images" / "staged" / "abc_light_512_v1.webp"
    staged.parent.mkdir(parents=True)
    staged.write_bytes(b"webp")
    assert hooks.note_staged_image(6, "https://a.example/1.jpg", b"\xff\xd8jpegbytes", "image/jpeg", staged)
    assert hooks.flush()
    entry = json.loads((pdir / "images" / "index.json").read_text())["images"][0]
    assert entry["staged"] == ["images/staged/abc_light_512_v1.webp"] and entry["content_sha256"] and entry["bytes"] == 11
    assert (pdir / "images" / entry["file"]).read_bytes() == b"\xff\xd8jpegbytes" and entry["file"].startswith(entry["hash"])


async def test_image_staging_run_calls_the_archive(arch, monkeypatch):
    from app.services import image_staging
    pdir = _folder(arch, 8)
    monkeypatch.setattr(image_staging, "stage_image_bytes", lambda raw, theme, size: (b"staged-bytes", "plate"))

    async def fetch(url):
        return b"raw-original", "image/png"

    target = pdir / "images" / "staged" / "k_light_512_v1.webp"
    await image_staging._run(target, "https://a.example/p.png", "light", 512, fetch, 8)
    assert hooks.flush() and target.read_bytes() == b"staged-bytes"
    entry = json.loads((pdir / "images" / "index.json").read_text())["images"][0]
    assert entry["file"].endswith(".png") and entry["staged"]


# ---- specs / reviews --------------------------------------------------------------------------------------------------------------------------

async def test_a_specs_refresh_asks_the_archive_writer_to_rewrite(arch, monkeypatch):
    from app.services import product_specs
    asked = []
    monkeypatch.setattr(pa, "schedule_product", lambda pid: asked.append(pid))

    async def nothing(session, url):
        return ""

    monkeypatch.setattr(product_specs, "_fetch_html", nothing)
    prod = type("P", (), {"id": 77, "title": "Widget 500g", "description": "", "brand": "Acme", "category": None, "mpn": None, "gtin": None, "listings": []})()
    await product_specs.product_specs(prod, force=True)
    assert asked == [77]
    entry = pa._load_specs_cache_entry(77)
    pdir = _folder(arch, 77)
    snap = {"product": {"id": 77, "title": "Widget 500g", "slug": "widget", "brand": None, "category": None, "gtin": None, "mpn": None, "description": None, "image_url": None,
                        "images_raw": [], "created_at": None, "updated_at": None}, "listings": []}
    pa.write_product_archive(snap, root=arch)
    assert json.loads((pdir / "specs.json").read_text())["specs"] == entry["specs"] and entry["specs"]


async def test_reviews_and_rating_reach_reviews_json_deduplicated_by_id(db_session, arch):
    p = Product(title="Reviewed Widget", canonical_slug="reviewed-widget-abc123")
    db_session.add(p)
    await db_session.flush()
    from app.models.store import Store
    st = Store(name="R Shop", domain="r-shop.example", slug="r-shop")
    db_session.add(st)
    await db_session.flush()
    sp = StoreProduct(product_id=p.id, store_id=st.id, url="https://r-shop.example/w", current_price=5.0, currency="USD", rating=4.5, review_count=2)
    db_session.add(sp)
    await db_session.flush()
    for author, body in (("Ann", "great"), ("Bob", "fine")):
        db_session.add(Review(store_product_id=sp.id, author=author, rating=5.0, body=body, review_date="2026-10-01"))
    await db_session.commit()
    pdir = pa.write_product_archive(await pa.load_snapshot(db_session, p.id), root=arch)
    path = pdir / "stores" / "r-shop.example" / "reviews.json"
    first = json.loads(path.read_text())
    assert first["summary"] == {"rating": 4.5, "review_count": 2} and len(first["reviews"]) == 2 and len({r["id"] for r in first["reviews"]}) == 2
    # the scrape finds one old review again plus a new one, and the store now shows a new rating: no duplicates, summary updated, nothing dropped
    db_session.add(Review(store_product_id=sp.id, author="Ann", rating=5.0, body="great", review_date="2026-10-01"))
    db_session.add(Review(store_product_id=sp.id, author="Cy", rating=3.0, body="meh", review_date="2026-10-02"))
    (await db_session.get(StoreProduct, sp.id)).rating = 4.2
    await db_session.commit()
    pa.write_product_archive(await pa.load_snapshot(db_session, p.id), root=arch)
    second = json.loads(path.read_text())
    assert second["summary"]["rating"] == 4.2 and len(second["reviews"]) == 3
    await db_session.delete(await db_session.get(Review, 1))
    await db_session.commit()
    pa.write_product_archive(await pa.load_snapshot(db_session, p.id), root=arch)
    assert len(json.loads(path.read_text())["reviews"]) == 3       # a row removed from the DB stays in the archive


# ---- the endpoint -----------------------------------------------------------------------------------------------------------------------------

async def test_archive_endpoint_requires_login_and_returns_the_stored_archive(client, db_session, auth_headers, tmp_path, monkeypatch):
    p = Product(title="Endpoint Widget", canonical_slug="endpoint-widget-abc123")
    db_session.add(p)
    await db_session.commit()
    root = pa.archive_root()
    pa.write_product_archive(await pa.load_snapshot(db_session, p.id), root=root)
    try:
        from tests.test_route_auth_sweep import _api_routes, _requires_login, PUBLIC_ROUTES
        found = [(m, path, r) for m, path, r in _api_routes() if path == "/api/v1/products/{product_id}/archive"]
        assert len(found) == 1 and _requires_login(found[0][2].dependant)           # login-protected like the other product routes (the test env allows guests, so not probed over HTTP)
        assert ("GET", "/api/v1/products/{product_id}/archive") not in PUBLIC_ROUTES
        ok = await client.get(f"/api/v1/products/{p.id}/archive", headers=auth_headers)
        assert ok.status_code == 200
        body = ok.json()
        assert body["product"]["id"] == p.id and body["product"]["title"] == "Endpoint Widget" and "stores" in body and "events" in body
        assert (await client.get(f"/api/v1/products/{p.id}/archive?include_history=false", headers=auth_headers)).status_code == 200
        assert (await client.get("/api/v1/products/987654/archive", headers=auth_headers)).status_code == 404
    finally:
        import shutil
        shutil.rmtree(root, ignore_errors=True)
