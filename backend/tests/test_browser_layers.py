"""
Functional tests for the browser layers: a real Chromium renders a local page whose price only exists after JavaScript runs.
Nothing is mocked. They are skipped only when the browser itself is not installed (python scripts/install_browsers.py).
"""
import asyncio
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.scraper import browser_setup
from app.scraper import cascade as cascade_module
from app.scraper.cascade import ScraperCascade

PAGE = b"""<!doctype html><html><head><title>Test Widget</title></head><body>
<h1 id="t">Test Widget</h1><div id="price">loading...</div>
<script>setTimeout(function(){document.getElementById('price').textContent='$49.99';}, 400);</script>
</body></html>"""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


@pytest.fixture
def local_product_url():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/product/widget"
    server.shutdown()
    thread.join(timeout=5)


@pytest.mark.skipif(not browser_setup.playwright_ready(), reason="Playwright Chromium not installed: python scripts/install_browsers.py playwright")
@pytest.mark.asyncio
async def test_playwright_layer_returns_the_javascript_rendered_price(local_product_url):
    html = await asyncio.wait_for(ScraperCascade()._layer_4_playwright(local_product_url, None), 90)
    assert html, "the Playwright layer returned nothing for a page that loads fine"
    assert "$49.99" in html, "the price is filled in by JavaScript, so the layer must return the rendered DOM, not the raw response"
    assert "loading..." not in html


@pytest.mark.skipif(not browser_setup.zendriver_ready(), reason="zendriver or a Chromium binary is not available")
@pytest.mark.asyncio
async def test_zendriver_layer_returns_the_javascript_rendered_price(local_product_url):
    html = await asyncio.wait_for(ScraperCascade()._layer_4_zendriver(local_product_url, None), 90)
    assert html and "$49.99" in html and "loading..." not in html


def test_status_reports_every_engine():
    assert set(browser_setup.status()) == {"camoufox", "playwright", "zendriver", "patchright", "rnet"}


def test_chromium_executable_points_at_a_real_file_when_a_browser_is_installed():
    if not browser_setup.playwright_ready():
        pytest.skip("no Chromium installed")
    import os
    assert browser_setup.chromium_executable() and os.path.exists(browser_setup.chromium_executable())


def test_missing_browser_warns_once_with_the_fix_command(caplog):
    browser_setup._warned.discard("camoufox")
    with caplog.at_level(logging.WARNING, logger="pricehound.browsers"):
        browser_setup.warn_once("camoufox")
        browser_setup.warn_once("camoufox")
    warnings = [r for r in caplog.records if "camoufox" in r.getMessage()]
    assert len(warnings) == 1
    assert "python -m camoufox fetch" in warnings[0].getMessage()


def test_layer_errors_are_visible_once_then_quiet(caplog):
    cascade_module._LAYER_ERRORS_SEEN.clear()
    with caplog.at_level(logging.DEBUG, logger="pricehound.cascade"):
        for _ in range(3):
            cascade_module._log_layer_error("L4X", "unit test", RuntimeError("boom"))
    levels = [r.levelno for r in caplog.records if "L4X" in r.getMessage()]
    assert levels == [logging.WARNING, logging.DEBUG, logging.DEBUG]


@pytest.mark.asyncio
async def test_zendriver_retries_without_the_sandbox_when_the_sandboxed_launch_fails(monkeypatch, caplog, local_product_url):
    """CI runners and containers often cannot start a sandboxed Chromium: the layer must retry unsandboxed instead of returning nothing."""
    import os
    import zendriver

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        monkeypatch.setattr(os, "geteuid", lambda: 1000)   # pretend to be a normal user so the sandboxed attempt happens first
    real_start = zendriver.start
    calls = []

    async def flaky_start(*args, **kwargs):
        calls.append(kwargs.get("sandbox"))
        if kwargs.get("sandbox"):
            raise RuntimeError("Failed to connect to browser: no usable sandbox")
        return await real_start(*args, **kwargs)

    monkeypatch.setattr(zendriver, "start", flaky_start)
    html = await asyncio.wait_for(ScraperCascade()._layer_4_zendriver(local_product_url, None), 120)
    assert calls[:2] == [True, False], calls   # a third entry is the single unsandboxed retry on a slow runner
    assert html and "$49.99" in html, [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# -- a product URL the store redirects to its home page is not a product page (plushbeds.com/products/p-rewards served the home page and a tile price was read) --
class _RedirectHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/product/"):
            self.send_response(302)
            self.send_header("Location", "/")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


@pytest.fixture
def redirecting_product_url():
    server = HTTPServer(("127.0.0.1", 0), _RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/product/widget"
    server.shutdown()
    thread.join(timeout=5)


@pytest.mark.skipif(not browser_setup.camoufox_ready(), reason="Camoufox not installed: python scripts/install_browsers.py camoufox")
@pytest.mark.asyncio
async def test_camoufox_layer_rejects_a_product_url_redirected_to_the_home_page(redirecting_product_url):
    assert await asyncio.wait_for(ScraperCascade()._layer_4_camoufox(redirecting_product_url, None), 120) is None


@pytest.mark.skipif(not browser_setup.zendriver_ready(), reason="zendriver or a Chromium binary is not available")
@pytest.mark.asyncio
async def test_zendriver_layer_rejects_a_product_url_redirected_to_the_home_page(redirecting_product_url):
    assert await asyncio.wait_for(ScraperCascade()._layer_4_zendriver(redirecting_product_url, None), 120) is None
