"""Scout (our own CDP driver) against a real Chrome and a local server: JS-rendered price, captured XHR JSON, attach to a running browser."""
import asyncio
import json
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.scraper import browser_setup
from app.scraper.cascade import is_challenge_page
from app.scraper.scout_engine import Scout

CHROME = browser_setup.real_chrome_executable()
pytestmark = pytest.mark.skipif(CHROME is None, reason="a real Chrome/Edge is not installed")

PAGE = b"""<!doctype html><html><head><title>Widget</title></head><body><h1>Widget</h1><div id="p">loading</div>
<script>fetch('/api/price').then(r => r.json()).then(j => { document.getElementById('p').textContent = '$' + j.price; });</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/api/price"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"sku": "W-1", "price": 49.99}).encode())
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


@pytest.fixture
def site():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/p/widget"
    server.shutdown()
    thread.join(timeout=5)


@pytest.mark.asyncio
async def test_scout_returns_the_rendered_price_and_the_pages_own_json(site):
    async with Scout(CHROME) as scout:
        html, final_url = await asyncio.wait_for(scout.fetch(site, is_challenge_page), 90)
        bodies = await scout.captured_json("127.0.0.1")
    assert "$49.99" in html and "loading" not in html
    assert final_url.startswith("http://127.0.0.1")
    assert any('"price": 49.99' in b or '"price":49.99' in b for b in bodies)


@pytest.mark.asyncio
async def test_scout_sends_client_hints_like_a_real_chrome(site):
    async with Scout(CHROME) as scout:
        await scout._send("Page.navigate", {"url": site})
        await asyncio.sleep(1.5)
        out = await scout._send("Runtime.evaluate", {"expression": "JSON.stringify(navigator.userAgentData.brands)", "returnByValue": True})
    brands = json.loads(out["result"]["value"])
    assert any(b["brand"] == "Google Chrome" for b in brands)   # headless Chrome alone reports an empty list
    assert not any("Headless" in b["brand"] for b in brands)


@pytest.mark.asyncio
async def test_scout_attaches_to_a_running_browser_and_leaves_it_running(site):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    profile = tempfile.mkdtemp(prefix="scout_remote_")
    proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={profile}", "--no-first-run", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except Exception:
                time.sleep(0.2)
        async with Scout(CHROME, endpoint=f"http://127.0.0.1:{port}") as scout:
            html, _final = await asyncio.wait_for(scout.fetch(site, is_challenge_page), 90)
        assert "$49.99" in html
        assert proc.poll() is None, "closing Scout must not shut down a browser it did not start"
    finally:
        proc.terminate()
