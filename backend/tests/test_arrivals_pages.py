"""New arrivals from stores without an open catalog: parsing, path order, caps, walls, robots, rechecks. Offline: the fetch is mocked, no store is contacted."""
import asyncio
import json

import pytest

from app.services import arrivals_pages as pages
from app.services import arrivals_sweep as sweep


def _jsonld_page(host: str, n: int = 6) -> str:
    items = [
        {"@type": "Product", "name": f"Leather Boots Pair {i}", "url": f"https://{host}/products/boot-{i}", "image": f"https://{host}/img/{i}.jpg",
         "offers": {"@type": "Offer", "price": str(40 + i), "priceCurrency": "EUR", "availability": "https://schema.org/InStock"}}
        for i in range(n)
    ]
    body = json.dumps({"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": k + 1, "item": it} for k, it in enumerate(items)]})
    return f"<html><head><title>New in</title><script type='application/ld+json'>{body}</script></head><body>{'<p>padding text for a realistic page. ' * 30}</body></html>"


def _cards_page(host: str, n: int = 5) -> str:
    cards = "".join(
        f"<div class='card'><a href='/products/shirt-{i}'><img src='/i/{i}.jpg' alt='Linen Shirt {i}'></a><h3><a href='/products/shirt-{i}'>Linen Shirt Number {i}</a></h3>"
        f"<span class='price'>${20 + i}.00</span></div>"
        for i in range(n)
    )
    return f"<html><head><title>New arrivals</title></head><body><main>{cards}{'<p>padding text. ' * 40}</main></body></html>"


CHALLENGE = "<html><head><title>Just a moment...</title></head><body><div id='cf-challenge'>Checking your browser before accessing the site. Enable JavaScript and cookies to continue. cf-chl-bypass</div>" + "<p>x</p>" * 100 + "</body></html>"


def test_parse_reads_jsonld_products_with_prices_only():
    got = pages.parse_listing_page(_jsonld_page("shop.example"), "https://shop.example/new-arrivals", "shop.example")
    assert len(got) == 6
    first = got[0]
    assert first["store_domain"] == "shop.example" and first["currency"] == "EUR" and first["price"] == 40.0
    assert first["published_at"] is None and first["source"] == "new_arrivals_page" and first["category"] == "fashion"


def test_parse_drops_products_without_a_price_and_other_sites():
    html = _jsonld_page("shop.example", 3).replace('"price": "41"', '"price": ""')
    got = pages.parse_listing_page(html, "https://shop.example/new", "shop.example")
    assert all(i["price"] > 0 for i in got)
    foreign = _jsonld_page("other.example", 6)
    assert pages.parse_listing_page(foreign, "https://shop.example/new", "shop.example") == []


def _mock(monkeypatch, by_path, robots=""):
    calls = []

    async def fake_get(session, url):
        calls.append(url)
        for path, html in by_path.items():
            if url.endswith(path):
                return html
        return None

    async def fake_robots(session, host):
        return robots

    monkeypatch.setattr(sweep, "_get", fake_get)
    monkeypatch.setattr(sweep, "_robots_text", fake_robots)
    return calls


def test_first_good_path_wins_and_at_most_three_paths_are_tried(monkeypatch):
    calls = _mock(monkeypatch, {"/whats-new": _jsonld_page("a.example")})
    res = asyncio.run(pages.read_page_store("a.example", object()))
    assert res["kind"] == "none" and len(calls) == 4                      # the home page, then /new-arrivals, /new-in, /new: three tries, then it stops
    calls = _mock(monkeypatch, {"/new-in": _cards_page("a.example")})
    res = asyncio.run(pages.read_page_store("a.example", object()))
    assert res["kind"] == "page" and res["path"] == "/new-in" and len(res["items"]) >= 4 and len(calls) == 3


def test_robots_disallow_skips_a_path_without_counting_it(monkeypatch):
    calls = _mock(monkeypatch, {"/new": _jsonld_page("a.example")}, robots="User-agent: *\nDisallow: /new-arrivals\nDisallow: /new-in\n")
    res = asyncio.run(pages.read_page_store("a.example", object()))
    assert res["kind"] == "page" and res["path"] == "/new"
    assert not any(u.endswith("/new-arrivals") or u.endswith("/new-in") for u in calls)


def test_a_challenge_page_is_a_wall_and_stops_the_store(monkeypatch):
    calls = _mock(monkeypatch, {"/new-arrivals": CHALLENGE, "/new-in": _jsonld_page("a.example")})
    res = asyncio.run(pages.read_page_store("a.example", object()))
    assert res["kind"] == "walled" and res["items"] == [] and len(calls) == 2      # the home page, then the first path (a wall stops the store)


def test_due_rules():
    now = 10_000_000.0
    assert pages.due({"kind": "shopify"}, now) is False                     # has an open catalog
    assert pages.due({"kind": "none"}, now) is True                         # never read for a listing page
    assert pages.due({"kind": "page", "pages_kind": "page", "pages_checked": now - 3600}, now) is False
    assert pages.due({"kind": "page", "pages_kind": "page", "pages_checked": now - 25 * 3600}, now) is True
    assert pages.due({"kind": "none", "pages_kind": "none", "pages_v": pages.READER_VERSION, "pages_checked": now - 3 * 24 * 3600}, now) is False
    assert pages.due({"kind": "none", "pages_kind": "walled", "pages_checked": now - 8 * 24 * 3600}, now) is True
    assert pages.due({"kind": "none", "pages_kind": "none", "pages_checked": now - 60}, now) is True                         # found nothing under the older reader
    assert pages.due({"kind": "none", "pages_kind": "none", "pages_v": pages.READER_VERSION, "pages_checked": now - 60}, now) is False


def test_a_tick_reads_at_most_the_per_tick_cap_and_saves_items(monkeypatch):
    async def fake_read(host, session=None):
        return {"kind": "page", "items": pages.parse_listing_page(_jsonld_page(host), f"https://{host}/new", host), "path": "/new"}

    monkeypatch.setattr(pages, "read_page_store", fake_read)
    hosts = [f"s{n}.example" for n in range(8)]
    state = {"items": {}, "stores": {h: {"kind": "none", "checked": 1.0} for h in hosts}}
    read = asyncio.run(pages.read_due_pages(state, hosts, 5_000_000.0))
    n = pages.STORES_PER_TICK
    assert read == n == 4
    done = [h for h in hosts if state["stores"][h].get("pages_kind") == "page"]
    assert len(done) == n and state["stores"][done[0]]["kind"] == "page" and len(state["items"]) == 6 * n
    again = asyncio.run(pages.read_due_pages(state, hosts, 5_000_100.0))      # the next ones, never the same
    assert again == n and len([h for h in hosts if state["stores"][h].get("pages_kind") == "page"]) == 2 * n


def test_the_stores_own_new_menu_link_is_tried_first(monkeypatch):
    home = "<html><body><nav><a href='/pages/about'>About</a><a href='/collections/just-landed-now'>New</a><a href='/blog/new-things'>New in the blog</a></nav>" + "<p>filler text for a realistic page. " * 30 + "</body></html>"
    calls = _mock(monkeypatch, {"/collections/just-landed-now": _jsonld_page("a.example"), "/": home})
    res = asyncio.run(pages.read_page_store("a.example", object()))
    assert res["kind"] == "page" and res["path"] == "/collections/just-landed-now"
    assert calls[0].endswith("a.example/") and calls[1].endswith("/collections/just-landed-now")
    links = pages.home_links(home, "https://a.example/", "a.example")
    assert links == ["https://a.example/collections/just-landed-now"]                # no blog or about page, no other site
