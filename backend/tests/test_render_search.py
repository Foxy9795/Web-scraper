"""The headless tier for script-drawn search pages, against a LOCAL page (no store is contacted)."""
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.scraper import search_scrapers as ss

SHELL = """<!doctype html><html><head><title>Search</title></head><body>
<div id="root"></div>
<script>
setTimeout(function () {
  var items = [["Black Cotton Shirt", "19.99"], ["Black Leather Belt", "24.50"], ["Black Wool Socks", "7.25"]];
  var html = "<ul>";
  items.forEach(function (it, i) {
    html += '<li class="product"><a href="/p/black-' + i + '"><img src="/img/' + i + '.jpg" alt=""><h3>' + it[0] + '</h3></a><span class="price">$' + it[1] + '</span></li>';
  });
  document.getElementById("root").innerHTML = html + "</ul>" + "<p>" + "padding ".repeat(400) + "</p>";
}, 600);
</script></body></html>"""


class _H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = SHELL.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture()
def local_store():
    srv = HTTPServer(("127.0.0.1", 0), _H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://shop.example.localhost:{srv.server_address[1]}"
    srv.shutdown()


def _browser_ready() -> bool:
    from app.scraper import browser_tools
    return any(browser_tools.is_available(t) for t in ss.RENDER_TOOLS)


def test_plain_fetch_of_the_shell_has_no_products():
    from app.scraper.search_page_parser import parse_search_page
    assert parse_search_page(SHELL, "http://shop.example.localhost/search?q=black", "shop.example.localhost", "black", 24) == []


@pytest.mark.skipif(not _browser_ready(), reason="no headless browser installed")
def test_rendered_page_gives_the_products(local_store, monkeypatch):
    monkeypatch.setattr(ss, "_render_hint", lambda d: "/search?q={q}")
    monkeypatch.setattr("app.scraper.memory_guard.low_memory", lambda: False)
    hits = asyncio.run(ss._render_search_one(local_store.split("//")[1], "black", 24, None, 60.0, base_url=local_store))
    assert hits is not None
    assert {h["title"] for h in hits} >= {"Black Cotton Shirt", "Black Leather Belt", "Black Wool Socks"}
    assert sorted(h["price"] for h in hits)[:1] == [7.25]


def test_no_render_without_a_hint_or_when_memory_is_low(monkeypatch):
    monkeypatch.setattr(ss, "_render_hint", lambda d: None)
    assert asyncio.run(ss._render_search_one("example.test", "black", 24, None, 5.0)) is None
    monkeypatch.setattr(ss, "_render_hint", lambda d: "/search?q={q}")
    monkeypatch.setattr("app.scraper.memory_guard.low_memory", lambda: True)
    assert asyncio.run(ss._render_search_one("example.test", "black", 24, None, 5.0)) is None


def test_render_pass_skips_stores_without_hint_and_keeps_plain_answer(monkeypatch):
    calls = []

    async def fake(domain, query, max_hits, sink, timeout, base_url=None):
        calls.append(domain)
        return None if domain == "norender.test" else [{"title": "X", "price": 1.0, "currency": "USD", "url": "https://a.test/p", "image_url": None, "domain": domain, "store_name": domain, "in_stock": None}]

    monkeypatch.setattr(ss, "_render_search_one", fake)
    monkeypatch.setattr(ss, "_render_hint", lambda d: "/s?q={q}" if d != "nohint.test" else None)
    outcomes, results = {}, []
    answers = {"a.test": "needs_javascript", "norender.test": "no_matching_products", "nohint.test": "no_matching_products", "blocked.test": "blocked"}
    asyncio.run(ss._render_pass("black", answers, results, 24, None, None, lambda d, o: outcomes.__setitem__(d, o), 5.0, 0.0))
    assert sorted(calls) == ["a.test", "norender.test"]            # no hint / blocked: never rendered
    assert outcomes["a.test"]["status"] == "rendered_products" and outcomes["a.test"]["replaces"] == "needs_javascript"
    assert "norender.test" not in outcomes                           # not rendered: the plain answer stands
    assert len(results) == 1
