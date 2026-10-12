"""Moli (fetch), Katana and GoSpider (discovery crawlers). Moli runs for real against a local server; the crawlers' output parsing is tested on recorded output.
Skipped when a binary is not installed (see scraper/binary_tools.py)."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.scraper import binary_tools as bt

PAGE = b"""<!doctype html><html><head><title>Widget</title></head><body><h1>Widget</h1><div id="p">loading</div>
<script>document.getElementById('p').textContent = '$' + (40 + 9.99).toFixed(2);</script></body></html>"""


@pytest.fixture
def site():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.mark.skipif(not bt.available("moli"), reason="moli is not installed")
@pytest.mark.asyncio
async def test_moli_returns_the_javascript_rendered_page(site, monkeypatch):
    monkeypatch.setattr(bt, "is_safe_url_host", lambda url: True)   # the local server is loopback by design
    res = await bt.moli_fetch(site + "/p/widget", None)
    assert "$49.99" in res.html
    assert ">loading<" not in res.html


@pytest.mark.parametrize("tool,raw", [
    ("katana", b"http://shop.example/\nhttp://shop.example/p/blue-kettle-123456\nhttp://shop.example/p/blue-kettle-123456\nnot a url\n"),
    ("gospider", b"http://shop.example/\n[url] - [code-200] - http://shop.example/p/blue-kettle-123456\n"),
])
@pytest.mark.asyncio
async def test_crawler_output_is_parsed_into_unique_urls(tool, raw, monkeypatch):
    monkeypatch.setattr(bt, "binary", lambda name: "/fake/" + name)
    monkeypatch.setattr(bt, "is_safe_url_host", lambda url: True)

    async def fake_run(args, timeout):
        assert args[0] == "/fake/" + tool and "http://shop.example/" in args
        return raw

    monkeypatch.setattr(bt, "_run", fake_run)
    urls = await bt.crawl_urls(tool, "http://shop.example/", limit=50)
    assert urls == ["http://shop.example/", "http://shop.example/p/blue-kettle-123456"]


@pytest.mark.asyncio
async def test_non_public_start_urls_are_never_crawled_or_fetched():
    assert await bt.crawl_urls("katana", "http://169.254.169.254/") == []
    if bt.available("moli"):
        with pytest.raises(RuntimeError):
            await bt.moli_fetch("http://127.0.0.1:9/", None)
