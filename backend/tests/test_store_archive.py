"""Permanent store archive + cross-store product groups (temp dirs only; never touches real data)."""
import hashlib
import json
import os
from pathlib import Path

import pytest

from app.services import product_groups as pg
from app.services import store_archive as sa
from app.services.store_archive_import import migrate_archive, run_import


def _w(path: Path, rows, raw_lines=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
        for line in raw_lines:
            fh.write(line + "\n")


def _page(url, price, title, cur="USD", cls="STRUCTURED_OK", layer="L0_X", **kw):
    return {"url": url, "price": price, "original_price": None, "currency": cur, "title": title, "layer": layer, "source": "PAGE_STRUCTURED",
            "class": cls, "identity_verified": True, "seconds": 1.5, **kw}


@pytest.fixture()
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "backend").mkdir(parents=True)
    (r / "docs" / "coverage" / "triage").mkdir(parents=True)
    run1 = [
        {"name": "Shop A", "domain": "shop-a.com", "country": "US", "group": None, "discovery": "sitemap", "outcome": "STRUCTURED_OK",
         "pages": [_page("https://www.shop-a.com/p/sony-wh-1000xm5-black?utm_source=x", 299.99, "Sony WH-1000XM5 Wireless Headphones Black"),
                   _page("https://shop-a.com/p/other", None, None, cls="NO_PRICE", failure="MISSING_DOM_SELECTOR")]},
        {"name": "Shop B", "domain": "www.shop-b.co.uk", "country": "GB", "discovery": "pinned", "outcome": "STRUCTURED_OK",
         "pages": [_page("https://shop-b.co.uk/sony-wh1000xm5-black", 279.0, "Sony WH-1000XM5 Wireless Headphones Black", cur="GBP")]},
        {"name": "Walled", "domain": "walled.com", "discovery": "blocked", "outcome": "BLOCKED",
         "pages": [{"url": "https://walled.com/p/1", "price": None, "class": "NO_PRICE", "failure": "CAPTCHA_TRIGGERED", "layer": "L1", "seconds": 3}]},
    ]
    _w(r / "backend" / "coverage_a.jsonl", run1, raw_lines=["{this is not json", ""])
    (r / "backend" / "copy_of_a.jsonl").write_bytes((r / "backend" / "coverage_a.jsonl").read_bytes())      # identical copy
    first = (r / "backend" / "coverage_a.jsonl").stat().st_mtime_ns
    os.utime(r / "backend" / "copy_of_a.jsonl", ns=(first + 2_000_000_000, first + 2_000_000_000))      # the copy is clearly newer: equal timestamps made the choice depend on file-name order
    _w(r / "docs" / "coverage" / "owner_browser_2026-10-19.jsonl",
       [{"domain": "shop-c.com", "name": "Shop C", "url": "https://shop-c.com/x/sony-wh1000xm5-silver", "price": 310.0, "currency": "USD",
         "outcome": "OWNER_BROWSER", "ingested_at": "2026-10-19T10:00:00+00:00"}])
    _w(r / "docs" / "coverage" / "triage" / "t.jsonl",
       [{"domain": "walled.com", "url": "https://walled.com/p/1", "outcome": "WALL", "cause": "cloudflare", "challenge": "cloudflare"}])
    return r


def _snapshot(root: Path):
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, p.stat().st_size) for p in root.rglob("*") if p.is_file()}


def _row(domain, url, price, title=None, cls="STRUCTURED_OK", ts="2026-10-01T00:00:00+00:00", **kw):
    return sa.make_reading(domain, url, title=title, price=price, currency="USD", cls=cls, layer="L0", ts=ts, time_basis="row", **kw)


def test_import_files_everything_and_never_touches_sources(repo, tmp_path):
    before = {p: p.read_bytes() for p in repo.rglob("*.jsonl")}
    data = tmp_path / "data"
    res = run_import(repo, data, with_groups=False)
    assert {p: p.read_bytes() for p in repo.rglob("*.jsonl")} == before
    assert res["files"]["duplicate_files"] == 1 and res["files"]["malformed_rows"] == 1
    root = data / "store_archive"
    a = json.loads((root / "shop-a.com" / "store.json").read_text("utf-8"))
    assert a["schema_version"] == 1 and a["name"] == "Shop A" and a["latest_outcome"]["outcome"] == "STRUCTURED_OK"
    assert a["layer_that_worked"] == "L0_X" and a["discovery_methods"] == {"sitemap": 1} and a["source"] == "archive"
    assert (root / "shop-b.co.uk").is_dir()                                    # www. stripped
    w = json.loads((root / "walled.com" / "store.json").read_text("utf-8"))
    assert w["latest_outcome"]["wall_type"] in ("cloudflare", "CAPTCHA_TRIGGERED") and w["latest_outcome"]["failure_reason"]
    assert len(w["outcomes"]) == 2                                              # coverage row + triage row
    readings = [json.loads(x) for x in (root / "shop-a.com" / "readings.jsonl").read_text("utf-8").splitlines()]
    assert len(readings) == 2 and readings[0]["currency"] == "USD" and readings[0]["time_basis"] == "file_mtime"
    assert readings[0]["source_file"] == "backend/coverage_a.jsonl" and readings[0]["run_id"]
    pdirs = list((root / "shop-a.com" / "products").iterdir())
    assert len(pdirs) == 2 and all((d / "readings.jsonl").exists() and (d / "product.json").exists() for d in pdirs)
    # B: the folder is the URL hash, never the title
    assert {d.name for d in pdirs} == {sa.url_hash("https://shop-a.com/p/other"),
                                       sa.url_hash("https://www.shop-a.com/p/sony-wh-1000xm5-black?utm_source=x")}
    c = json.loads((root / "shop-c.com" / "readings.jsonl").read_text("utf-8").splitlines()[0])
    assert c["ts"] == "2026-10-19T10:00:00+00:00" and c["time_basis"] == "row" and c["origin"] == "owner_browser"
    assert c["title"] is None                                                   # the store's name is never filed as a product title
    idx = json.loads((root / "INDEX.json").read_text("utf-8"))
    assert idx["store_count"] == 4 and (root / "README.md").exists() and (root / "SOURCES.json").exists()
    assert not (root / "shop-a.com" / "pages").exists()                         # no raw pages -> no pages folder (nothing invented)


def test_second_import_changes_nothing(repo, tmp_path):
    data = tmp_path / "data"
    run_import(repo, data)
    snap = _snapshot(data)
    res = run_import(repo, data)
    assert res["readings_added"] == 0
    assert _snapshot(data) == snap


def test_raw_pages_copied_once_by_content(repo, tmp_path):
    hdir = repo / "backend" / "coverage_a.jsonl.html" / "shop-a.com"
    hdir.mkdir(parents=True)
    h = hashlib.sha1(b"https://www.shop-a.com/p/sony-wh-1000xm5-black?utm_source=x").hexdigest()[:12]
    (hdir / f"{h}.html").write_text("<html>price 299.99</html>", encoding="utf-8")
    data = tmp_path / "data"
    res = run_import(repo, data, with_groups=False)
    assert res["raw_pages"]["copied"] == 1
    idx = json.loads((data / "store_archive" / "shop-a.com" / "pages" / "index.json").read_text("utf-8"))
    (entry,) = idx["pages"].values()
    assert entry["urls"] == ["https://www.shop-a.com/p/sony-wh-1000xm5-black?utm_source=x"]
    assert run_import(repo, data, with_groups=False)["raw_pages"]["copied"] == 0
    assert (hdir / f"{h}.html").exists()


def test_product_key_rules():
    url = "https://www.a.com/p/1?utm_source=z"
    k = sa.product_key(title="Sony WH-1000XM5 Wireless Headphones", url=url)
    assert k == sa.product_key(title="Sony WH-1000XM5 Wireless Headphones", url="https://a.com/p/1/")
    assert len(k) == 8 and k == sa.url_hash(url)
    assert k == sa.product_key(title="Something else entirely", url=url)     # B: the title never changes the folder
    assert sa.product_key(title="x", url="https://a.com/p/1") != sa.product_key(title="x", url="https://a.com/p/2")
    assert sa.product_key(gtin="4006381333931") == "gtin-04006381333931"     # only a row without any URL falls back to its identifiers
    assert sa.product_key(mpn="WH-1000XM5/B") == "mpn-wh1000xm5b"
    assert sa.product_key(gtin="1234567890123", title="x").startswith("x-")  # bad check digit is not a GTIN


def test_block_titles_are_untitled():
    for t in ("Access Denied", "Just a moment...", "Attention Required! | Cloudflare", "Bot detected", "Untitled"):
        assert sa.clean_page_title(t) is None
    assert sa.clean_page_title("Sony WH-1000XM5 Wireless Headphones") == "Sony WH-1000XM5 Wireless Headphones"
    r = _row("a.com", "https://a.com/p/9", 10.0, title="Access Denied")
    assert r["title"] == "Access Denied" and r["title_status"] == "block_page"   # kept as read, flagged
    assert sa.product_doc("a.com", sa.product_key(url=r["url"]), [r], "x")["title"] is None
    assert sa.product_doc("a.com", sa.product_key(url=r["url"]), [r], "x")["label"] is None


def test_groups_variants_and_tracked_link(repo, tmp_path):
    data = tmp_path / "data"
    pd = data / "products" / "7-sony-wh-1000xm5"            # a tracked product folder (only read; gains product_group.json)
    (pd / "stores" / "shop-d.com").mkdir(parents=True)
    (pd / "product.json").write_text(json.dumps({"id": 7, "title": "Sony WH-1000XM5 Wireless Headphones Black", "brand": "Sony", "gtin": None, "mpn": None}), "utf-8")
    (pd / "stores" / "shop-d.com" / "listing.json").write_text(json.dumps({
        "url": "https://shop-d.com/sony", "domain": "shop-d.com", "currency": "USD", "current_price": 305.0,
        "provenance": {"observed_at": "2026-10-20T00:00:00+00:00", "layer": "L0"}}), "utf-8")
    (pd / "stores" / "shop-d.com" / "price_history.jsonl").write_text(json.dumps({"ts": "2026-10-19T00:00:00+00:00", "price": 310.0, "currency": "USD"}) + "\n", "utf-8")
    before = (pd / "product.json").read_bytes()
    res = run_import(repo, data)
    assert (pd / "product.json").read_bytes() == before
    assert res["tracked"]["readings_seen"] == 2
    groups = json.loads((data / "product_groups" / "INDEX.json").read_text("utf-8"))
    keys = {g["key"]: g for g in groups["groups"]}
    assert "tracked-7" in keys
    gdir = data / "product_groups" / keys["tracked-7"]["folder"]
    g = json.loads((gdir / "group.json").read_text("utf-8"))
    doms = {m["domain"] for m in g["members"]}
    assert {"shop-a.com", "shop-b.co.uk", "shop-d.com"} <= doms                 # same product at other stores, matched to the tracked one
    assert "shop-c.com" not in doms                                             # silver is a different variant: never merged
    assert g["tracked_folder"] == "../../products/7-sony-wh-1000xm5"
    assert all(m["match_basis"] and m["confidence"] for m in g["members"])
    assert {r["currency"] for r in g["price_table"]} == {"USD", "GBP"}
    assert (gdir / "prices.csv").exists()
    for m in g["members"]:                                                      # relative links resolve
        assert (gdir / m["store_archive"]).resolve().is_dir()
    assert (pd / "product_group.json").exists() and (data / "product_groups" / "README.md").exists()
    snap = _snapshot(data)
    run_import(repo, data)
    assert _snapshot(data) == snap


def test_gtin_match_and_variant_guard():
    base = dict(price=1.0, currency="USD", currency_display="USD", currency_note=None, original_price=None, in_stock=None,
                read_at="2026-01-01T00:00:00+00:00", first_seen="2026-01-01T00:00:00+00:00", tracked_id=None, brand=None, mpn=None,
                price_status="verified", excluded_latest=None)
    recs = [
        {**base, "domain": "a.com", "product_key": "k1", "title": "Acme Widget Pro 256GB Black", "url": "u1", "gtin": "4006381333931", "path": "store_archive/a.com/products/k1"},
        {**base, "domain": "b.com", "product_key": "k2", "title": "Completely different words here", "url": "u2", "gtin": "4006381333931", "path": "store_archive/b.com/products/k2"},
        {**base, "domain": "c.com", "product_key": "k3", "title": "Acme Widget Pro 512GB Black", "url": "u3", "gtin": None, "path": "store_archive/c.com/products/k3"},
        {**base, "domain": "d.com", "product_key": "k4", "title": "Error 404 Access Denied", "url": "u4", "gtin": None, "path": "store_archive/d.com/products/k4"},
        {**base, "domain": "e.com", "product_key": "k5", "title": "Error 404 Access Denied", "url": "u5", "gtin": None, "path": "store_archive/e.com/products/k5"},
    ]
    out = pg.build_groups(recs)
    merged = [sorted(recs[i]["domain"] for i in g["idxs"]) for g in out["groups"]]
    assert merged == [["a.com", "b.com"]]                                       # GTIN merges; 512GB is another variant; junk titles never merge
    assert any("variant_differs" in info["reason"] and {recs[i]["domain"], recs[j]["domain"]} == {"a.com", "c.com"}
               for i, j, info in out["pairs"])


# ----------------------------------------------------------------------------- A: variants (tracked-9 shape)
def _grec(domain, key, title, url, tracked_id=None, tracked_title=None, gtin=None, cur="USD", price=100.0):
    own = title
    return {"domain": domain, "product_key": key, "title": title or tracked_title, "own_title": own,
            "title_source": "store_page" if own else ("tracked_product" if tracked_title else None),
            "tracked_title": tracked_title, "url": url, "gtin": gtin, "mpn": None, "brand": "Apple" if tracked_id else None,
            "tracked_id": tracked_id, "price": price, "original_price": None, "currency": cur, "currency_display": cur, "currency_note": None,
            "price_status": "verified", "excluded_latest": None, "in_stock": True, "read_at": "2026-10-20T00:00:00+00:00",
            "first_seen": "2026-10-01T00:00:00+00:00", "path": f"store_archive/{domain}/products/{key}"}


def test_tracked_group_holds_listings_with_another_colour_and_keeps_each_page_title():
    T = "Apple iPhone 17 Pro (256GB, Cosmic Orange)"
    recs = [
        _grec("alternate.de", "k1", None, "https://www.alternate.de/Apple/iPhone-17-Pro", 9, T, cur="EUR"),        # no store title, URL silent
        _grec("currys.co.uk", "k2", "Apple iPhone 17 Pro 256GB Deep Blue", "https://www.currys.co.uk/apple-iphone-17-pro-deep-blue", 9, T, cur="GBP"),
        _grec("cdw.com", "k3", "Apple iPhone 17 Pro 256GB Silver", "https://www.cdw.com/product/apple-iphone-17-pro-256gb-silver/8504876", 9, T),
        _grec("amazon.in", "k4", "Apple iPhone 17 Pro (256GB, Cosmic Orange)", "https://www.amazon.in/dp/B0FQG1LPVF", 9, T, cur="INR"),
    ]
    out = pg.build_groups(recs)
    (g,) = [g for g in out["groups"] if g["tracked_ids"] == [9]]
    members = sorted(recs[i]["domain"] for i in g["idxs"])
    assert members == ["alternate.de", "amazon.in"]
    held = {recs[i]["domain"]: reason for i, tid, reason in out["conflicts"]}
    assert set(held) == {"currys.co.uk", "cdw.com"}
    assert "deep" not in held["currys.co.uk"] and "variant_differs" in held["currys.co.uk"]
    assert "color: orange vs silver" in held["cdw.com"]


def test_store_title_is_the_page_own_title_not_the_tracked_name():
    recs = [_grec("x.com", "k1", "Some Other Page Title Words", "https://x.com/p/1", 9, "Tracked Name Words Here")]
    out = pg.build_groups(recs)
    assert recs[0]["_variant"] == pg.variant_facts("Some Other Page Title Words", "https://x.com/p/1")


def test_title_and_url_disagreeing_on_colour_is_a_conflict_not_a_merge():
    recs = [
        _grec("a.com", "k1", "Acme Phone Pro 256GB Black", "https://a.com/p/acme-phone-pro", gtin="4006381333931"),
        _grec("b.com", "k2", "Acme Phone Pro 256GB Black", "https://b.com/p/acme-phone-pro-silver", gtin="4006381333931"),
    ]
    out = pg.build_groups(recs)
    assert all(len(g["idxs"]) < 2 for g in out["groups"])                       # held, not merged
    assert any("variant_differs" in reason for _, _, reason in out["conflicts"])


# ----------------------------------------------------------------------------- B: migration of title-keyed folders
def test_migration_merges_title_keyed_folders_into_the_url_folder(tmp_path):
    root = tmp_path / "store_archive"
    url = "https://www.shop-q.com/p/essentials-tee-1"
    rows = [_row("shop-q.com", url, 20.0, title="Essentials 3-Stripes Tee", ts="2026-10-01T00:00:00+00:00"),
            _row("shop-q.com", url, 21.0, title="Untitled", ts="2026-10-02T00:00:00+00:00"),
            _row("shop-q.com", url, 22.0, title="Access Denied", ts="2026-10-03T00:00:00+00:00")]
    sd = root / "shop-q.com"
    legacy = {"essentials-3-stripes-tee-" + sa.url_hash(url): [rows[0]], "untitled-" + sa.url_hash(url): [rows[1], rows[2]]}
    _w(sd / "readings.jsonl", rows)
    for name, rs in legacy.items():
        _w(sd / "products" / name / "readings.jsonl", rs)
        (sd / "products" / name / "product.json").write_text("{}", "utf-8")
    stats = migrate_archive(root)
    assert stats["product_folders_merged_away"] == 2
    folders = [p.name for p in (sd / "products").iterdir()]
    assert folders == [sa.url_hash(url)]                                       # one folder: the URL hash
    kept = [json.loads(x)["id"] for x in (sd / "products" / folders[0] / "readings.jsonl").read_text("utf-8").splitlines()]
    assert sorted(kept) == sorted(r["id"] for r in rows)                       # every reading kept
    pj = json.loads((sd / "products" / folders[0] / "product.json").read_text("utf-8"))
    assert pj["reading_count"] == 3 and pj["title"] == "Essentials 3-Stripes Tee" and pj["label"] == "essentials-3-stripes-tee"
    assert "Access Denied" not in pj["titles"]
    assert migrate_archive(root)["product_folders_merged_away"] == 0           # second run: nothing left to merge


def test_migration_clears_tracked_title_and_store_name_titles(tmp_path):
    root = tmp_path / "store_archive"
    sd = root / "shop-r.com"
    url = "https://shop-r.com/p/1"
    tracked = sa.make_reading("shop-r.com", url, title=None, id_title="Tracked Product Name", price=5.0, currency="USD", cls="TRACKED", origin="tracked", ts="2026-10-01T00:00:00+00:00", time_basis="row")
    tracked["title"] = "Tracked Product Name"                                  # the legacy shape
    named = sa.make_reading("shop-r.com", url, title="Shop R", price=6.0, currency="USD", cls="DOM_ONLY", ts="2026-10-02T00:00:00+00:00", time_basis="row")
    _w(sd / "readings.jsonl", [tracked, named])
    (sd / "store.json").write_text(json.dumps({"domain": "shop-r.com", "name": "Shop R"}), "utf-8")
    migrate_archive(root)
    rows = [json.loads(x) for x in (sd / "readings.jsonl").read_text("utf-8").splitlines()]
    assert rows[0]["title"] is None and rows[0]["title_as_filed"] == "Tracked Product Name" and rows[0]["id"] == tracked["id"]
    assert rows[1]["title"] is None and rows[1]["title_as_filed"] == "Shop R"


# ----------------------------------------------------------------------------- C: page-only folders
def test_pages_only_folders_get_a_store_json_or_attach_to_the_registry_store(tmp_path):
    root = tmp_path / "store_archive"
    lone = root / "lonely-site.example"
    (lone / "pages").mkdir(parents=True)
    (lone / "pages" / "abc.html.gz").write_bytes(b"x")
    (lone / "pages" / "index.json").write_text(json.dumps({"pages": {"abc.html.gz": {"file": "abc.html.gz", "urls": ["https://lonely-site.example/p"]}}}), "utf-8")
    variant = root / "us.creative.com"                                          # locale variant of creative.com (registry store)
    (variant / "pages").mkdir(parents=True)
    (variant / "pages" / "def.html.gz").write_bytes(b"y")
    (variant / "pages" / "index.json").write_text(json.dumps({"pages": {"def.html.gz": {"file": "def.html.gz", "urls": ["https://us.creative.com/x"]}}}), "utf-8")
    stats = migrate_archive(root)
    assert stats["orphans_created"] == 1 and stats["orphans_attached"] == 1
    s = json.loads((root / "lonely-site.example" / "store.json").read_text("utf-8"))
    assert s["source"] == "pages_only" and s["latest_outcome"] is None and s["outcomes"] == []
    assert not variant.exists()
    target = root / "creative.com"
    idx = json.loads((target / "pages" / "index.json").read_text("utf-8"))
    assert "def.html.gz" in idx["pages"] and (target / "pages" / "def.html.gz").exists()
    assert json.loads((target / "store.json").read_text("utf-8"))["domain"] == "creative.com"


def test_index_counts_pages_only_stores_consistently(tmp_path):
    from app.services.store_archive_import import write_index
    root = tmp_path / "store_archive"
    (root / "solo.example" / "pages").mkdir(parents=True)
    migrate_archive(root)
    write_index(root)
    idx = json.loads((root / "INDEX.json").read_text("utf-8"))
    assert idx["store_count"] == len(idx["stores"]) == 1
    assert idx["pages_only"] == ["solo.example"] and idx["pages_only_count"] == 1
    assert idx["stores"][0]["pages_only"] is True and idx["stores"][0]["has_raw_pages"] is True


# ----------------------------------------------------------------------------- D: currency labels
def test_malformed_currency_labels_are_explained_never_rewritten():
    assert sa.currency_display("USX", "https://www.selfridges.com/AE/en/p/1", "selfridges.com") == (
        "AED", "label 'USX' is malformed; the URL path /AE/ suggests AED: probably AED, unconfirmed")
    assert sa.currency_display("USX", "https://www.selfridges.com/GB/p/1", "selfridges.com")[0] is None
    assert sa.currency_display("RS.", "https://www.samsung.com/in/p/1", "samsung.in")[0] == "INR"
    assert sa.currency_display("USD,USD", "https://www.cambridgeaudio.com/p", "cambridgeaudio.com")[0] == "USD"
    assert sa.currency_display("EUR", None, "x.de") == ("EUR", None)
    r = sa.annotate_reading({"currency": "USX", "url": "https://www.selfridges.com/AE/x", "domain": "selfridges.com", "price": 5, "class": "DOM_ONLY"})
    assert r["currency"] == "USX" and r["currency_display"] == "AED" and "probably AED" in r["currency_note"]


# ----------------------------------------------------------------------------- E: excluded readings never give a price
def test_wrong_and_unverified_readings_are_excluded_with_a_reason():
    url = "https://barnesandnoble.com/w/x"
    rows = [
        _row("barnesandnoble.com", url, 24.99, title="Book Title Words Here", cls="STRUCTURED_OK", ts="2026-10-01T00:00:00+00:00"),
        _row("barnesandnoble.com", url, 5.0, title="Book Title Words Here", cls="WRONG", ts="2026-10-05T00:00:00+00:00"),
    ]
    doc = sa.product_doc("barnesandnoble.com", sa.product_key(url=url), rows, "f")
    assert doc["latest"]["price"] == 24.99 and doc["latest"]["price_status"] == "verified"
    assert doc["latest_excluded"]["price"] == 5.0 and "WRONG" in doc["latest_excluded"]["price_excluded_reason"]
    assert sa.price_status({"price": 9.0, "class": "OUT_OF_STOCK"})[0] == "excluded"
    assert sa.price_status({"price": 9.0, "class": "NOT_A_PRODUCT"})[0] == "excluded"
    assert sa.price_status({"price": 9.0, "class": None})[0] == "excluded"
    assert sa.price_status({"price": 9.0, "class": "DOM_ONLY"})[0] == "single_source"
    only_wrong = sa.product_doc("plushbeds.com", sa.product_key(url="https://plushbeds.com/p"),
                                [_row("plushbeds.com", "https://plushbeds.com/p", 199.0, cls="WRONG")], "f")
    assert only_wrong["latest"] is None and only_wrong["latest_excluded"]["price"] == 199.0


def test_group_price_table_shows_excluded_status_never_the_wrong_price():
    member = {"domain": "plushbeds.com", "latest_price": None, "original_price": None, "currency": "USD", "currency_display": "USD",
              "currency_note": None, "price_status": None, "in_stock": None, "read_at": None, "url": "https://plushbeds.com/p/1",
              "match_basis": "anchor", "confidence": 1.0,
              "excluded_latest": {"price_status": "excluded", "reason": "class WRONG: this reading was judged wrong", "read_at": "2026-10-05", "class": "WRONG"}}
    table = pg._price_table([member])
    assert table[0]["price"] is None and table[0]["price_status"] == "excluded" and "WRONG" in table[0]["excluded_reason"]


# ----------------------------------------------------------------------------- F: one count everywhere
def test_possible_match_counts_agree_between_index_and_file(repo, tmp_path):
    data = tmp_path / "data"
    run_import(repo, data)
    idx = json.loads((data / "product_groups" / "INDEX.json").read_text("utf-8"))
    pm = json.loads((data / "product_groups" / "possible_matches.json").read_text("utf-8"))
    assert pm["total"] == idx["possible_matches"]
    assert pm["shown"] == min(pm["total"], 5000) and len(pm["pairs"]) == pm["shown"]
    assert sum(1 for p in pm["pairs"] if p["kind"] == "variant_conflict") == pm["variant_conflicts"]


def test_archive_group_listing_has_no_duplicate_folder_keys(repo, tmp_path):
    data = tmp_path / "data"
    run_import(repo, data)
    idx = json.loads((data / "product_groups" / "INDEX.json").read_text("utf-8"))
    folders = [g["folder"] for g in idx["groups"]]
    assert len(folders) == len(set(folders))


def test_live_hook_is_guarded(tmp_path, monkeypatch):
    root = tmp_path / "sa"
    assert sa.record_store_reading("shop-z.com", "https://shop-z.com/p/1", title="Thing One Two", price="12.5", currency="usd", root=root) is True
    assert sa.record_store_reading("shop-z.com", "https://shop-z.com/p/1", title="Thing One Two", price="12.5", currency="usd",
                                   ts="2026-01-01T00:00:00+00:00", root=root) is True
    rows = [json.loads(x) for x in (root / "shop-z.com" / "readings.jsonl").read_text("utf-8").splitlines()]
    assert len(rows) == 2 and rows[0]["price"] == 12.5 and rows[0]["currency"] == "USD"
    assert sa.record_store_reading("", "", root=root) is False                   # unusable input: False, never an exception
    assert sa.record_store_reading("x.com", "https://x.com/1", price=object(), root=root) in (True, False)
    monkeypatch.setenv("PRICEHOUND_ARCHIVE", "0")
    assert sa.record_store_reading("off.com", "https://off.com/1", price=1, root=root) is False
    assert sa.record_store_result({"domain": "off.com", "outcome": "X", "pages": []}, "run", root=root) == 0
    assert not (root / "off.com").exists()


def test_paths_stay_short(tmp_path):
    root = tmp_path / ("deep" * 12)
    key = sa.product_key(title="word " * 40, url="https://a.com/" + "x" * 300)
    d = sa.product_dir_for("a-very-long-domain-name-" * 3 + ".com", key, root)
    assert len(d.name) <= 37
    assert len(str(d / "readings.jsonl")) < 260


def test_coverage_harness_hook_is_additive_and_switchable(tmp_path, monkeypatch):
    import asyncio
    import importlib.util
    spec = importlib.util.spec_from_file_location("measure_store_coverage_hooktest", Path(__file__).resolve().parent.parent / "scripts" / "measure_store_coverage.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    rec = {"name": "Hook Shop", "domain": "hook-shop.com", "discovery": "pinned", "outcome": "STRUCTURED_OK",
           "pages": [_page("https://hook-shop.com/p/widget-pro-max", 9.5, "Hook Widget Pro Max Edition")]}
    before = json.dumps(rec, sort_keys=True)
    monkeypatch.setattr(sa, "archive_root", lambda: tmp_path / "sa")

    async def go():
        m.archive_row(rec, str(tmp_path / "cov.jsonl"))
        await asyncio.sleep(0.5)
    asyncio.run(go())
    assert json.dumps(rec, sort_keys=True) == before                              # never changes the result
    assert (tmp_path / "sa" / "hook-shop.com" / "readings.jsonl").exists()
    monkeypatch.setenv("PRICEHOUND_ARCHIVE", "0")
    rec2 = {**rec, "domain": "hook-off.com"}
    m.archive_row(rec2, str(tmp_path / "cov.jsonl"))                              # off: returns before touching anything (no running loop needed)
    assert not (tmp_path / "sa" / "hook-off.com").exists()
    m.archive_row(None, "x")                                                      # junk input: swallowed, no exception


async def test_group_key_cannot_climb_out_of_the_groups_folder(client, auth_headers, tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    (tmp_path / "product_groups").mkdir()
    (tmp_path / "group.json").write_text(json.dumps({"key": "outside", "members": []}), "utf-8")   # a file beside the groups folder
    for bad in ("..", "%2e%2e", ".hidden", "-x"):
        r = await client.get(f"/api/v1/archive/groups/{bad}", headers=auth_headers)
        assert r.status_code in (400, 404), (bad, r.status_code, r.text[:120])
