"""The extension's "open the stores that still fail" queue: the endpoint, the shared failing-store logic, the ingest reason, and the owner script's database default."""
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

from app.services import coverage_queue as cq

BACKEND = Path(__file__).resolve().parents[1]
CATEGORY = """<html><head><title>Shirts</title><script type="application/ld+json">{"@type":"CollectionPage","name":"Shirts"}</script></head><body><h1>Shirts</h1></body></html>"""
NOPRICE = """<html><head><title>Linen Shirt</title><script type="application/ld+json">{"@type":"Product","name":"Linen Shirt Navy","sku":"X1"}</script></head><body><h1>Linen Shirt Navy</h1></body></html>"""


def _fake_world(monkeypatch, tmp_path, outcomes, pins, extra=None):
    reg = {d: {"domain": d, "name": d.split(".")[0].title()} for d in outcomes}
    monkeypatch.setattr(cq, "registry_domains", lambda: reg)
    monkeypatch.setattr(cq, "latest_outcomes", lambda *a, **k: outcomes)
    cov = tmp_path / "cov"
    (cov / "triage").mkdir(parents=True)
    (cov / "pinned_pages.json").write_text(json.dumps(pins), encoding="utf-8")
    monkeypatch.setattr(cq, "COV", cov)
    monkeypatch.setattr(cq, "DISK_PINS", cov / "triage" / "disk_pins.json")
    monkeypatch.setattr(cq, "load_pins", lambda extra_files=None, cov=cov, _orig=cq.load_pins: _orig(extra_files, cov))
    if extra is not None:
        (cov / "triage" / "disk_pins.json").write_text(json.dumps(extra), encoding="utf-8")


def _row(outcome, url="https://shop.example.com/p/1", title="Thing", oos=False):
    return {"outcome": outcome, "pages": [{"class": outcome, "url": url, "title": title, "out_of_stock": oos}]}


def test_out_of_stock_counts_only_when_the_item_is_known_to_be_listed():
    listed = _row("OUT_OF_STOCK", "https://www.shop.example.com/products/linen-shirt-navy-12345", "Linen Shirt Navy", True)
    assert cq.is_working(listed) is True
    assert cq.is_working(_row("OUT_OF_STOCK", "https://www.amazon.com/dp/B0CHTVMXZJ?ref_=footer_reload_us", "", True)) is False   # no named product
    assert cq.is_working(_row("OUT_OF_STOCK", "https://shop.example.com/", "Home", True)) is False                                # not a product address
    assert cq.is_working(_row("STRUCTURED_OK")) is True
    assert cq.is_working(_row("NO_PRICE")) is False and cq.is_working(None) is False


def test_failing_stores_and_the_queue_use_pins_and_extra_pins_without_writing(monkeypatch, tmp_path):
    outcomes = {"good.com": _row("STRUCTURED_OK"), "walled.com": _row("BLOCKED"), "gap.com": _row("NO_PRICE"), "bare.com": _row("BLOCKED")}
    pins = {"walled.com": ["https://walled.com/p/aaa-111"], "good.com": ["https://good.com/p/x"]}
    _fake_world(monkeypatch, tmp_path, outcomes, pins, extra={"gap.com": ["https://gap.com/p/bbb-222"], "walled.com": ["https://walled.com/p/aaa-111", "https://walled.com/p/ccc-333"]})
    assert {s["domain"] for s in cq.failing_stores()} == {"walled.com", "gap.com", "bare.com"}
    items = cq.coverage_queue_items(50)
    assert {i["url"] for i in items} == {"https://walled.com/p/aaa-111", "https://gap.com/p/bbb-222"}          # pinned pages only; bare.com has no pin, so no home-page visit
    assert len(cq.coverage_queue_items(1)) == 1
    assert json.loads((tmp_path / "cov" / "pinned_pages.json").read_text()) == pins                            # nothing merged into the pins file
    rows = cq.queue_rows()                                   # main pins only: just walled.com has a product page
    assert [r[4] for r in rows] == [True, False, False] and rows[-1][3] == "https://gap.com/" or rows[-1][3] == "https://bare.com/"
    merged = cq.queue_rows([cq.DISK_PINS])                   # extra pins merged at read time: gap.com now has one too
    assert [r[4] for r in merged] == [True, True, False] and merged[-1][1] == "bare.com" and merged[-1][3] == "https://bare.com/"


@pytest.mark.asyncio
async def test_the_coverage_queue_endpoint_returns_pinned_pages_of_failing_stores(client, monkeypatch, tmp_path, auth_headers):
    _fake_world(monkeypatch, tmp_path, {"walled.com": _row("BLOCKED"), "good.com": _row("STRUCTURED_OK")}, {"walled.com": ["https://walled.com/p/aaa-111"], "good.com": ["https://good.com/p/x"]})
    resp = await client.get("/api/v1/extension/coverage-queue?limit=10", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json() == [{"domain": "walled.com", "name": "Walled", "url": "https://walled.com/p/aaa-111"}]
    assert (await client.get("/api/v1/extension/coverage-queue?limit=500", headers=auth_headers)).status_code == 422


@pytest.mark.asyncio
async def test_the_ingest_answer_says_why_nothing_was_saved(client):
    cat = await client.post("/api/v1/extension/ingest", json={"url": "https://www.example-store.com/spring-edit", "html": CATEGORY, "title": "x"})
    assert cat.json()["success"] is False and cat.json()["reason"] == "not_product_page"
    bare = await client.post("/api/v1/extension/ingest", json={"url": "https://www.example-store.com/products/linen-shirt-navy", "html": NOPRICE, "title": "x"})
    assert bare.json()["success"] is False and bare.json()["reason"] == "no_price"


def _script():
    spec = importlib.util.spec_from_file_location("owner_browser_queue", BACKEND / "scripts" / "owner_browser_queue.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_export_defaults_to_the_app_database_from_settings(monkeypatch, tmp_path, capsys):
    from app.core.config import settings
    db = tmp_path / "app.db"
    con = sqlite3.connect(db)
    con.execute("create table store_products (url text, current_price real, currency text, last_scraped_at text, scrape_layer_used text)")
    con.commit(); con.close()
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{db.as_posix()}")
    mod = _script()
    assert mod.default_db_path() == db
    # a relative sqlite URL resolves against backend/, and a missing file falls back to <DATA_DIR>/pricehound.db, then to "none"
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite+aiosqlite:///./nope.db")
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path / "nodata"))
    assert mod.default_db_path() is None
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "pricehound.db").write_bytes(db.read_bytes())
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path / "data"))
    assert mod.default_db_path() == tmp_path / "data" / "pricehound.db"


def test_export_without_any_database_stops_with_a_clear_message(monkeypatch, tmp_path):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite+aiosqlite:///./nope.db")
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path / "nodata"))
    mod = _script()
    with pytest.raises(SystemExit) as exc:
        mod.export(7, "")
    assert "No app database found" in str(exc.value) and "--db" in str(exc.value)


@pytest.mark.parametrize("url", [
    "https://media.bergdorfgoodman.com/f_auto,q_auto/w_1200,h_1500/01/bg_5044816_100258_m",
    "https://pdf.alza.cz/4006195062/32F70834A606111422D0122246467D",
    "https://torrid.com/todays-deals/shop-clothing-intimates-1/?promo_id=Global&promo_name=Cashmere",
    "https://www.mediaexpert.pl/s,kontakt-z-biurem-obslugi-klienta",
    "https://kogan.com/au/why-choose-freight-protection/",
    "https://world.taobao.com/dianpu/111481369.htm",
    "https://example.com/files/manual.pdf",
])
def test_clean_queue_url_refuses_images_files_and_non_product_pages(url):
    assert cq.clean_queue_url(url) is None


def test_clean_queue_url_strips_tracking_and_keeps_product_parameters():
    assert cq.clean_queue_url("https://www.bstn.com/eu_fr/p/adidas-samba-og-b75807-0285722?p=webgains_fr&wgexpiry=1769185155&wgu=1") == "https://www.bstn.com/eu_fr/p/adidas-samba-og-b75807-0285722"
    assert cq.clean_queue_url("https://www.bestbuy.com/site/x/6505727.p?skuId=6505727&utm_source=a&srsltid=zz") == "https://www.bestbuy.com/site/x/6505727.p?skuId=6505727"
    assert cq.clean_queue_url("https://www.nordstrom.com/s/kids-jacket/7696410") == "https://www.nordstrom.com/s/kids-jacket/7696410"


def test_pins_drop_junk_and_excluded_stores_at_read_time(tmp_path):
    cov = tmp_path / "cov"
    (cov / "triage").mkdir(parents=True)
    (cov / "pinned_pages.json").write_text(json.dumps({
        "good.com": ["https://good.com/p/widget-1", "https://media.good.com/f_auto/x"],
        "image.com": ["https://cdn.image.com/a.jpg"],
        "landing.com": ["https://landing.com/the-shop"],
    }), encoding="utf-8")
    (cov / "triage" / "queue_exclude.json").write_text(json.dumps({"landing.com": "landing page"}), encoding="utf-8")
    pins = cq.load_pins(cov=cov)
    assert pins == {"good.com": ["https://good.com/p/widget-1"]}
