"""L2C (rnet, a second TLS stack) against a real local server, and the header consistency that layer and L2 rely on."""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.scraper import browser_identity as bi
from app.scraper import browser_setup
from app.scraper import cascade as cascade_module
from app.scraper.cascade import ScraperCascade
from app.scraper.smart_header_generator import SmartHeaderGenerator

pytestmark = pytest.mark.skipif(not browser_setup.rnet_available(), reason="rnet is not installed")


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append({"path": self.path, "ua": self.headers.get("User-Agent"), "sec_ch_ua": self.headers.get("sec-ch-ua")})
        if self.path == "/old":
            self.send_response(302); self.send_header("Location", "/new"); self.send_header("Content-Length", "0")
            self.end_headers(); return
        if self.path == "/to-metadata":
            self.send_response(302); self.send_header("Location", "http://169.254.169.254/latest/meta-data/"); self.send_header("Content-Length", "0")
            self.end_headers(); return
        body = b"<html><title>Widget</title><body>$19.99</body></html>"
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def origin(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    server.requests = []
    threading.Thread(target=server.serve_forever, daemon=True).start()

    async def guard(url):
        return f"127.0.0.1:{server.server_port}" in url

    monkeypatch.setattr(cascade_module, "is_safe_url_host_async", guard)
    yield server
    server.shutdown()


def _url(server, path):
    return f"http://127.0.0.1:{server.server_port}{path}"


@pytest.mark.asyncio
async def test_rnet_layer_fetches_a_page(origin):
    html, status = await ScraperCascade()._layer_2_rnet(_url(origin, "/p"), None)
    assert status == 200 and "$19.99" in html


@pytest.mark.asyncio
async def test_rnet_layer_follows_redirects_by_hand(origin):
    html, status = await ScraperCascade()._layer_2_rnet(_url(origin, "/old"), None)
    assert status == 200 and "Widget" in html
    assert [r["path"] for r in origin.requests] == ["/old", "/new"]


@pytest.mark.asyncio
async def test_rnet_layer_never_follows_a_redirect_into_a_blocked_host(origin):
    html, status = await ScraperCascade()._layer_2_rnet(_url(origin, "/to-metadata"), None)
    assert html is None
    assert [r["path"] for r in origin.requests] == ["/to-metadata"]


@pytest.mark.asyncio
async def test_rnet_layer_returns_nothing_for_an_unreachable_host(monkeypatch):
    async def allow(url):
        return True
    monkeypatch.setattr(cascade_module, "is_safe_url_host_async", allow)
    html, status = await ScraperCascade()._layer_2_rnet("http://127.0.0.1:9/never", None)
    assert html is None and status == 0


@pytest.mark.asyncio
async def test_rnet_sends_the_client_hints_our_generator_derives(origin):
    """Independent confirmation of browser_identity.sec_ch_ua: rnet builds its Chrome headers from its own tables."""
    await ScraperCascade()._layer_2_rnet(_url(origin, "/p"), None)
    sent = origin.requests[0]
    major = int(browser_setup.rnet_chrome_profile()[6:])
    assert f"Chrome/{major}.0.0.0" in sent["ua"]
    assert sent["sec_ch_ua"] == bi.sec_ch_ua(major)


def test_default_headers_match_the_tls_identity_not_a_random_chrome():
    """A header library used to pick a random Chrome version here, contradicting the CHROME_TARGET handshake."""
    seen = {SmartHeaderGenerator.get_browser_headers(domain="example.com", platform="windows")["User-Agent"] for _ in range(20)}
    assert seen == {bi.CHROME_WIN_UA}
    assert SmartHeaderGenerator.get_browser_headers(domain="example.com", platform="windows")["sec-ch-ua"] == bi.CHROME_SEC_CH_UA
