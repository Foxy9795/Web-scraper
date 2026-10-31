"""Saved store searches: one labelled file per search, an index line, reopening without store contact, and safe ids."""
import json

import pytest

from app.core.config import settings
from app.services import search_archive as sa


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))
    return tmp_path


def _run():
    run = sa.SearchRun("rtx 5060", "relevant_stores", 850, 120)
    run.add("newegg.com", "Newegg", "US", "US", [{"title": "ASUS RTX 5060 8GB", "url": "https://newegg.com/p/1", "image_url": "https://img/1.jpg", "price": 329.99, "currency": "USD", "in_stock": True}])
    run.add("flipkart.com", "Flipkart", "IN", "IN", [{"title": "MSI RTX 5060", "url": "https://flipkart.com/p/2", "price": 51999.0, "currency": "INR"}])
    run.stores_answered = 120
    return run


def test_a_finished_search_is_saved_with_every_label(data_dir):
    run = _run()
    sid = run.finish("complete")
    assert sid == run.search_id and sa.ID_RE.match(sid)
    data = sa.load_run(sid)
    assert data["schema_version"] == sa.SCHEMA_VERSION and data["query"] == "rtx 5060" and data["status"] == "complete"
    assert data["products"] == 2 and data["stores_with_products"] == 2 and data["stores_asked"] == 120 and data["stores_registered"] == 850
    first = data["items"][0]
    assert first["rank"] == 1 and first["source"] == "store_own_search" and first["price_status"] == "search_result_unverified"
    assert first["store_domain"] == "newegg.com" and first["store_region"] == "US" and first["query"] == "rtx 5060" and first["found_at"].endswith("Z")
    assert first["stock"] == "in_stock" and len(first["item_id"]) == 12 and data["items"][1]["stock"] == "not_stated"
    assert data["items"][1]["rank"] == 2 and data["items"][1]["in_stock"] is None and data["items"][1]["image_url"] is None
    assert (data_dir / "search_results" / "README.md").exists()          # the folder explains its own format


def test_the_index_lists_searches_newest_first_and_skips_deleted_files():
    a = _run()
    ida = a.finish("complete")
    b = sa.SearchRun("shoes", "all_stores", 850, 850)
    b.started = a.started.replace(second=(a.started.second + 1) % 60)       # a later start
    idb = b.finish("stopped")
    rows = sa.list_runs()
    assert {r["search_id"] for r in rows} == {ida, idb}
    assert next(r for r in rows if r["search_id"] == idb)["status"] == "stopped"
    assert sa.delete_run(ida) is True
    assert [r["search_id"] for r in sa.list_runs()] == [idb] and sa.load_run(ida) is None


def test_a_search_is_written_once_and_ids_cannot_reach_other_files():
    run = _run()
    run.finish("complete")
    run.finish("stopped")                                               # a second call (the page closing) writes nothing more
    lines = (sa.root() / "index.jsonl").read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["status"] == "complete"
    for bad in ("../../etc/passwd", "20261026T123456Z_zzzzzz", "", "x"):
        assert sa.load_run(bad) is None and sa.delete_run(bad) is False


async def test_the_history_api_lists_opens_exports_and_deletes(client):
    sid = _run().finish("complete")
    listing = (await client.get("/api/v1/search/history")).json()["searches"]
    assert [r["search_id"] for r in listing] == [sid]
    opened = (await client.get(f"/api/v1/search/history/{sid}")).json()
    assert opened["products"] == 2 and opened["items"][0]["title"] == "ASUS RTX 5060 8GB"
    csv_text = (await client.get(f"/api/v1/search/history/{sid}/export.csv")).text
    assert csv_text.splitlines()[0].startswith("rank,title,store_name") and "Newegg" in csv_text and "search_result_unverified" in csv_text
    assert (await client.get("/api/v1/search/history/not-an-id")).status_code == 404
    assert (await client.delete(f"/api/v1/search/history/{sid}")).status_code == 204
    assert (await client.get(f"/api/v1/search/history/{sid}")).status_code == 404


async def test_a_search_runs_on_the_server_by_itself_and_can_be_read_and_stopped(client, monkeypatch):
    import asyncio
    from app.scraper import search_scrapers

    seen = {}

    async def fake(query, domains, concurrency=64, on_progress=None, deadline=0, partial_out=None, already_searched=None, on_hits=None, store_budget=None, start_gap=0.0, **_):
        seen["budget"], seen["deadline"] = store_budget, deadline
        on_hits("newegg.com", [{"title": "ASUS RTX 5060 8GB", "url": "https://newegg.com/p/1", "price": 329.99, "currency": "USD", "in_stock": False}])
        on_progress({"type": "stores_progress", "done": 1, "total": len(domains)})
        await asyncio.sleep(30)          # a slow store: the search is still running when it is read

    monkeypatch.setattr(search_scrapers, "search_platform_stores_live", fake)
    started = (await client.post("/api/v1/search/live/start", params={"q": "rtx 5060"})).json()
    sid = started["search_id"]
    await asyncio.sleep(0.05)
    live = (await client.get(f"/api/v1/search/live/{sid}", params={"since": 0})).json()
    assert live["status"] == "running" and live["products"] == 1 and live["items"][0]["stock"] == "out_of_stock" and live["next"] == 1
    assert (await client.get(f"/api/v1/search/live/{sid}", params={"since": 1})).json()["items"] == []
    assert seen["budget"] == 60.0 and seen["deadline"] > 3600           # one minute for each store, no limit on the whole search
    assert [r["search_id"] for r in (await client.get("/api/v1/search/live")).json()["running"]] == [sid]
    assert (await client.post(f"/api/v1/search/live/{sid}/stop")).status_code == 200
    await asyncio.sleep(0.1)
    assert (await client.get(f"/api/v1/search/live/{sid}")).json()["status"] == "stopped"
    saved = (await client.get(f"/api/v1/search/history/{sid}")).json()
    assert saved["status"] == "stopped" and saved["products"] == 1          # what had arrived is kept
    assert (await client.get("/api/v1/search/live/20260101T000000Z_abcdef")).status_code == 404


async def test_searches_are_paced_one_at_a_time_with_a_pause_and_the_same_words_reuse_the_saved_result(client, monkeypatch):
    import asyncio
    from app.api import search as search_api
    from app.scraper import search_scrapers

    async def fake(query, domains, concurrency=64, on_progress=None, deadline=0, partial_out=None, already_searched=None, on_hits=None, store_budget=None, start_gap=0.0, **_):
        assert concurrency <= 4 and start_gap >= 0.5                       # few stores at once, one started every half second
        on_hits("amazon.nl", [
            {"title": "Apple iPhone 17 256GB", "url": "https://www.amazon.nl/dp/B0FQFQF7SN?ref=a", "price": 1008, "currency": "EUR"},
            {"title": "Apple iPhone 17 256GB", "url": "https://www.amazon.nl/Other-Name/dp/B0FQFQF7SN/ref=b", "price": 1008, "currency": "EUR"},   # same ASIN
            {"title": "Apple iPhone 17 256GB", "url": "https://www.amazon.nl/dp/B0AAAAAAAA", "price": 1008, "currency": "EUR"},                   # same title and price
            {"title": "iPhone 17 Clear Case", "url": "https://www.amazon.nl/dp/B0CASE0001", "price": 5, "currency": "EUR"},
            {"title": "Apple iPhone 17 elsewhere", "url": "https://evil.example/dp/B0ELSEWHER", "price": 900, "currency": "EUR"},      # not on the store's own site: dropped
        ])
        on_progress({"type": "stores_progress", "done": len(domains), "total": len(domains)})

    monkeypatch.setattr(search_scrapers, "search_platform_stores_live", fake)
    first = (await client.post("/api/v1/search/live/start", params={"q": "iphone 17"})).json()
    await asyncio.sleep(0.2)
    done = (await client.get(f"/api/v1/search/live/{first['search_id']}")).json()
    assert done["status"] == "complete" and done["products"] == 2                 # the three spellings of one product became one
    kinds = {i["title"]: (i["kind"], i["kind_reason"]) for i in done["items"]}
    assert kinds["Apple iPhone 17 256GB"] == ("product", None) and kinds["iPhone 17 Clear Case"] == ("accessory", "case")

    again = (await client.post("/api/v1/search/live/start", params={"q": "  IPHONE  17 "})).json()
    assert again["reused"] is True and again["search_id"] == first["search_id"]  # no store is asked again for the same words
    other = await client.post("/api/v1/search/live/start", params={"q": "air fryer"})
    assert other.status_code == 429 and "minutes" in other.json()["detail"] and "Retry-After" in other.headers   # a new search must wait

    monkeypatch.setattr(search_api, "MIN_SECONDS_BETWEEN_SEARCHES", 0.0)
    assert (await client.post("/api/v1/search/live/start", params={"q": "air fryer"})).status_code == 200
    assert (await client.post("/api/v1/search/live/start", params={"q": "toaster"})).status_code in (200, 429)


def test_amazon_cards_are_read_one_by_one_with_lazy_pictures():
    from app.scraper.amazon_search_cards import parse_amazon_search_cards
    html = """
    <div class="carousel"><a href="/dp/B0CAROUSEL1">x</a></div>
    <div data-component-type="s-search-result" data-asin="B0AAAAAAA1"><h2 aria-label="Apple iPhone 17 256GB"><a><span>Apple iPhone 17 256GB</span></a></h2>
      <img class="s-image" src="data:image/gif;base64,R0lGOD" data-src="https://m.media-amazon.com/images/I/aaa.jpg">
      <span class="a-price"><span class="a-offscreen">EUR 1.008,00</span></span></div>
    <div data-component-type="s-search-result" data-asin="B0BBBBBBB2"><h2><a><span>Apple iPhone 17 Pro 256GB</span></a></h2>
      <img class="s-image" src="https://m.media-amazon.com/images/I/bbb.jpg" srcset="https://m.media-amazon.com/images/I/bbb._SX300_.jpg 1x, https://m.media-amazon.com/images/I/bbb._SX600_.jpg 2x">
      <span class="a-price"><span class="a-offscreen">EUR 1.198,00</span></span></div>
    <div data-component-type="s-search-result" data-asin="B0CCCCCCC3"><h2><a><span>No price listed phone</span></a></h2></div>
    """
    items = parse_amazon_search_cards(html, "amazon.nl", lambda d, t: "EUR")
    assert [i["sku"] for i in items] == ["B0AAAAAAA1", "B0BBBBBBB2"]                       # the carousel link and the priced-less card are not results
    assert items[0]["title"] == "Apple iPhone 17 256GB" and items[0]["image_url"].startswith("https://m.media-amazon.com/images/I/aaa")
    assert items[1]["title"] == "Apple iPhone 17 Pro 256GB" and items[1]["image_url"].startswith("https://m.media-amazon.com/images/I/bbb")
    assert items[0]["price"] != items[1]["price"]                                           # each card keeps its own price


def test_accessory_words_never_mark_what_the_person_searched_for():
    from app.services.search_filters import accessory_kind, canonical_url
    assert accessory_kind("Best Days iPhone Case Clear", "iPhone") == "case"
    assert accessory_kind("Apple iPhone 17 (Black, 256 GB)", "iPhone") is None
    assert accessory_kind("Silicone Case for iPhone 15", "iphone case") != "case"
    assert accessory_kind("iPhone Mastery: The Essential Guide", "iphone") == "guide"
    assert accessory_kind("Apple MacBook Air 13", "macbook") is None
    assert canonical_url("https://www.amazon.nl/Some-Title/dp/B0FQFQF7SN/ref=sr_1_3?crid=1") == "amazon.nl/dp/B0FQFQF7SN"


async def test_query_rules_restart_pause_and_partial_searches(client, monkeypatch):
    import asyncio
    from app.services import search_archive as sa
    from app.scraper import search_scrapers

    assert (await client.post("/api/v1/search/live/start", params={"q": "  "})).status_code in (400, 422)
    assert (await client.post("/api/v1/search/live/start", params={"q": "!!"})).status_code == 400

    # a search that was running when the server restarted still counts for the pause between searches
    sa.mark_running("20261026T000000Z_aaaaaa", sa._iso(sa._now()), "black")
    r = await client.post("/api/v1/search/live/start", params={"q": "air fryer"})
    assert r.status_code == 429 and "minutes" in r.json()["detail"]
    sa.clear_running("20261026T000000Z_aaaaaa")

    # a stopped search is not shown again for the same words
    async def fake(query, domains, **kw):
        kw["on_hits"]("amazon.nl", [{"title": "Air fryer 5L", "url": "https://www.amazon.nl/dp/B0AIRFRYER", "price": 50, "currency": "EUR"}])
        await asyncio.sleep(30)

    monkeypatch.setattr(search_scrapers, "search_platform_stores_live", fake)
    from app.api import search as search_api
    monkeypatch.setattr(search_api, "MIN_SECONDS_BETWEEN_SEARCHES", 0.0)
    first = (await client.post("/api/v1/search/live/start", params={"q": "air fryer"})).json()
    await asyncio.sleep(0.1)
    await client.post(f"/api/v1/search/live/{first['search_id']}/stop")
    await asyncio.sleep(0.2)
    again = (await client.post("/api/v1/search/live/start", params={"q": "air fryer"})).json()
    assert not again.get("reused") and again["search_id"] != first["search_id"]
    await client.post(f"/api/v1/search/live/{again['search_id']}/stop")


def test_a_huge_odd_page_cannot_hold_the_parser():
    import time
    from app.scraper.search_page_parser import parse_search_page
    cards = "".join(f"<div><a href='/products/item-{i}-black'>Black item number {i}</a><span class='price'>$1{i}.00</span></div>" for i in range(1500))
    html = "<html><body>" + cards + "<p>" + "1 " * 200000 + "</p></body></html>"
    t = time.time()
    got = parse_search_page(html, "https://s.example/search?q=black", "s.example", "black")
    assert time.time() - t < 6 and len(got) <= 24


def test_short_words_match_whole_words_and_accessory_words_have_exceptions():
    from app.services.search_filters import accessory_kind
    assert accessory_kind("Cable-knit jumper in black", "black jumper") is None
    assert accessory_kind("Long-Sleeve Cotton Shirt", "shirt") is None
    assert accessory_kind("Manual coffee grinder", "coffee grinder") is None


def test_a_rendered_answer_replaces_the_plain_one_for_the_same_store(data_dir):
    from app.services.search_archive import SearchRun
    run = SearchRun("black", "all_stores", 3, 3)
    run.add_store({"domain": "a.test", "status": "needs_javascript", "products": 0})
    run.add_store({"domain": "b.test", "status": "no_matching_products", "products": 0})
    run.add_store({"domain": "a.test", "status": "rendered_products", "products": 4, "replaces": "needs_javascript"})
    by = {o["domain"]: o["status"] for o in run.store_outcomes}
    assert by == {"a.test": "rendered_products", "b.test": "no_matching_products"} and len(run.store_outcomes) == 2


def test_an_interrupted_search_is_recovered_from_its_checkpoint(data_dir):
    run = _run()
    run._checkpoint_at -= 60            # 30 s have passed: the next add() writes a checkpoint
    run.add("amazon.in", "Amazon India", "IN", "IN", [{"title": "Zotac RTX 5060", "url": "https://amazon.in/p/3", "price": 42999.0, "currency": "INR"}])
    assert (sa.root() / "partial" / f"{run.search_id}.json").exists()
    # the server stops here: finish() never runs. At the next start the checkpoint becomes a normal saved search.
    assert sa.recover_partials() == 1
    data = sa.load_run(run.search_id)
    assert data["status"] == "stopped" and data["products"] == 3 and data.get("recovered") is True
    assert not (sa.root() / "partial" / f"{run.search_id}.json").exists()
    assert sa.recover_partials() == 0


def test_a_finished_search_leaves_no_checkpoint(data_dir):
    run = _run()
    run._checkpoint_at -= 60
    run.add("amazon.in", "Amazon India", "IN", "IN", [{"title": "Zotac RTX 5060", "url": "https://amazon.in/p/3", "price": 42999.0, "currency": "INR"}])
    run.finish("complete")
    assert not list((sa.root() / "partial").glob("*.json"))
