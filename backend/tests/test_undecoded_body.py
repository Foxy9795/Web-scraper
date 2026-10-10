"""
Layer 1 must never hand compressed bytes back as "the page".

jdsports.com answered the browser-style `Accept-Encoding: gzip, deflate, br, zstd` with Brotli. httpx only decodes `br` when the `brotli` package is
installed; without it the compressed bytes came back as text, passed layer 1's weak binary check (5 NULs, 31 odd characters) and were returned as the
page. The fixtures are the real 969-byte body (an Akamai behavioural challenge once decoded) and a small product page with its Brotli form.
"""
import importlib.util
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app.scraper import cascade as cascade_module
from app.scraper import cascade_helpers
from app.scraper.cascade import ScraperCascade, is_challenge_page
from app.scraper.cascade_helpers import decodable_accept_encoding, looks_like_undecoded_body

FIX = Path(__file__).parent / "fixtures" / "html"
JD_BROTLI = (FIX / "undecoded" / "jdsports_brotli_challenge.br").read_bytes()
PAGE = (FIX / "undecoded" / "product_page.html").read_bytes()
PAGE_BROTLI = (FIX / "undecoded" / "product_page.html.br").read_bytes()


def _installed(*modules):
    return any(importlib.util.find_spec(m) is not None for m in modules)


def _find_spec_without(monkeypatch, *missing):
    real = importlib.util.find_spec
    monkeypatch.setattr(cascade_helpers.importlib.util, "find_spec", lambda name, *a, **k: None if name in missing else real(name, *a, **k))


def test_only_codings_this_install_can_decode_are_advertised(monkeypatch):
    _find_spec_without(monkeypatch, "brotli", "brotlicffi", "zstandard")
    assert decodable_accept_encoding() == "gzip, deflate"
    monkeypatch.undo()
    _find_spec_without(monkeypatch, "brotlicffi", "zstandard")
    assert decodable_accept_encoding().split(", ")[:2] == ["gzip", "deflate"]
    monkeypatch.undo()
    _find_spec_without(monkeypatch, "brotli", "brotlicffi")
    assert "br" not in decodable_accept_encoding().split(", ")


def test_the_real_undecoded_brotli_body_is_recognised_whatever_the_text_decoding():
    assert looks_like_undecoded_body(JD_BROTLI.decode("latin-1"))
    assert looks_like_undecoded_body(JD_BROTLI.decode("utf-8", "replace"))
    assert looks_like_undecoded_body(JD_BROTLI.decode("cp1252", "replace"))


@pytest.mark.parametrize("name", ["challenges/akamai_behavioral_macys.html", "challenges/baleen_cdiscount.html", "undecoded/product_page.html", "not_product_pages/crucial_catalog_article.html",
                                  "bestbuy.html", "amazon_us.html"])
def test_real_documents_are_never_taken_for_binary(name):
    assert not looks_like_undecoded_body((FIX / name).read_text(encoding="utf-8", errors="replace"))


def test_japanese_and_other_non_latin_pages_are_not_binary():
    assert not looks_like_undecoded_body("<html><body>" + "ユニクロ公式 イージーケアソフトシャツ 価格 2,990円 " * 60 + "</body></html>")
    assert not looks_like_undecoded_body("")


def test_the_decoded_form_of_the_recorded_body_is_the_akamai_wall_the_store_really_sent():
    decoded = (FIX / "undecoded" / "jdsports_challenge_decoded.html").read_text(encoding="utf-8")
    assert "sec-if-cpt-container" in decoded and is_challenge_page(decoded)
    if _installed("brotli"):
        import brotli
        assert brotli.decompress(JD_BROTLI).decode("utf-8") == decoded, "the .br fixture is the body of the decoded page"


class _Handler(BaseHTTPRequestHandler):
    seen_accept_encoding: list = []

    def do_GET(self):
        accepted = self.headers.get("Accept-Encoding", "")
        type(self).seen_accept_encoding.append(accepted)
        if self.path == "/negotiated":          # a CDN that honours Accept-Encoding
            body, encoding = (PAGE_BROTLI, "br") if "br" in [c.strip() for c in accepted.split(",")] else (PAGE, None)
        elif self.path == "/always-brotli":     # a CDN that sends Brotli whatever was asked (jdsports.com)
            body, encoding = JD_BROTLI, "br"
        else:
            body, encoding = JD_BROTLI, None    # the same bytes with no Content-Encoding header: nothing can tell the client they are compressed
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def cdn(monkeypatch):
    _Handler.seen_accept_encoding = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    async def guard(url):
        return f"127.0.0.1:{server.server_port}" in url

    monkeypatch.setattr(cascade_module, "is_safe_url_host_async", guard)
    yield lambda path: f"http://127.0.0.1:{server.server_port}{path}"
    server.shutdown()


@pytest.mark.asyncio
async def test_layer_1_asks_for_an_encoding_it_can_decode_and_gets_the_page(cdn, monkeypatch):
    _find_spec_without(monkeypatch, "brotli", "brotlicffi")   # the install the bug was seen on
    text, status = await ScraperCascade()._layer_1_httpx_once(cdn("/negotiated"), None)
    assert status == 200 and "Acme Trail Shoe" in text and "<script type=\"application/ld+json\">" in text
    assert "br" not in [c.strip() for c in _Handler.seen_accept_encoding[0].split(",")]


@pytest.mark.asyncio
async def test_layer_1_with_brotli_available_still_advertises_and_decodes_it(cdn):
    if not _installed("brotli", "brotlicffi"):
        pytest.skip("no Brotli decoder installed: the previous test covers this install")
    text, status = await ScraperCascade()._layer_1_httpx_once(cdn("/negotiated"), None)
    assert status == 200 and "Acme Trail Shoe" in text
    assert "br" in [c.strip() for c in _Handler.seen_accept_encoding[0].split(",")]


@pytest.mark.asyncio
async def test_layer_1_refuses_compressed_bytes_a_server_sends_unasked(cdn, monkeypatch):
    _find_spec_without(monkeypatch, "brotli", "brotlicffi")
    text, status = await ScraperCascade()._layer_1_httpx_once(cdn("/always-brotli"), None)
    # where httpx cannot decode `br` it either raises or hands the bytes back as text; layer 1 must not return that as the page
    assert text is None or text.lstrip().startswith("<!DOCTYPE html")


@pytest.mark.asyncio
async def test_fetch_html_returns_nothing_for_a_body_that_is_not_text(cdn):
    html, layer = await ScraperCascade().fetch_html(cdn("/mislabelled"))
    assert html is None and layer == "FAILED"
