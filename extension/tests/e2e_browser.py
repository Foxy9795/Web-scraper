"""
End-to-end check of the extension in REAL Chromium-family browsers (Chrome-engine Chromium and Microsoft Edge).

    python extension/tests/e2e_browser.py [chromium|msedge|chrome ...]     (default: chromium msedge)

It loads the unpacked extension into a fresh browser profile, serves two pages from a local server that the browser believes are www.bestbuy.com
(--host-resolver-rules), and stands up a STUB of the PriceHound backend on 127.0.0.1:8000 (so nothing touches the real database), then checks:
  1. the extension loads with no errors (service worker starts, manifest accepted),
  2. the content script asks the backend about the page (quick-price) and shows the overlay,
  3. auto-capture is OFF by default (a product page is NOT sent),
  4. after the popup switch is turned on, a product page IS sent (once), and a category page is NOT,
  5. the popup loads and its switch persists.
Needs: playwright (+ its chromium: `playwright install chromium`) and, for Edge, an installed Microsoft Edge. Run it with the machine otherwise idle.
"""
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

EXT = Path(__file__).resolve().parents[1]
PAGE_PORT = 8765
RECEIVED = []   # (method, path, json body) seen by the stub backend

PRODUCT = """<html><head><title>Acme Headphones</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Acme Headphones",
"offers":{"@type":"Offer","price":"89.99","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script></head>
<body><h1>Acme Headphones</h1><p>$89.99</p></body></html>"""
CATEGORY = "<html><head><title>Headphones</title></head><body><h1>All headphones</h1><a href='/product/x'>Acme</a></body></html>"


class Pages(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = (PRODUCT if "/product/" in self.path else CATEGORY).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class StubBackend(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, status=200):
        raw = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        self._send({})

    def do_GET(self):
        RECEIVED.append(("GET", self.path, None))
        self._send({"is_tracked": False, "needs_browser_refresh": False})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        RECEIVED.append(("POST", self.path, body))
        self._send({"success": True, "price": 89.99, "currency": "USD"})


def serve(handler, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ingests():
    return [r for r in RECEIVED if r[0] == "POST" and r[1].endswith("/extension/ingest")]


def run(browser_name: str) -> list:
    problems = []
    RECEIVED.clear()
    with sync_playwright() as p, tempfile.TemporaryDirectory() as profile:
        kwargs = dict(
            user_data_dir=profile, headless=False,
            args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}", f"--host-resolver-rules=MAP *.bestbuy.com 127.0.0.1", "--no-first-run",
                  "--disable-features=DisableLoadExtensionCommandLineSwitch", "--enable-unsafe-extension-debugging"],   # branded Chrome 137+ ignores --load-extension without this
        )
        if browser_name != "chromium":
            kwargs["channel"] = browser_name
        ctx = p.chromium.launch_persistent_context(**kwargs)
        try:
            ext_id = None
            if ctx.service_workers:
                ext_id = ctx.service_workers[0].url.split("/")[2]
            else:
                try:
                    ext_id = ctx.wait_for_event("serviceworker", timeout=8000).url.split("/")[2]
                except Exception:
                    # Branded Chrome 139+ no longer honours --load-extension: install through the DevTools protocol instead (what "Load unpacked" does).
                    ext_id = ctx.browser.new_browser_cdp_session().send("Extensions.loadUnpacked", {"path": str(EXT)})["id"]
            print(f"  [{browser_name}] {ctx.browser.version if ctx.browser else ''} extension id {ext_id}")

            page = ctx.new_page()
            page.goto(f"http://www.bestbuy.com:{PAGE_PORT}/product/acme-headphones", wait_until="load")
            page.wait_for_selector("#pricehound-overlay-root", timeout=15000)
            if not any(r[0] == "GET" and "quick-price" in r[1] for r in RECEIVED):
                problems.append("the content script never asked the backend about the page")
            if ingests():
                problems.append("a product page was sent with auto-capture OFF")

            popup = ctx.new_page()
            popup.goto(f"chrome-extension://{ext_id}/popup.html")
            switch = popup.locator("#autoCapture")
            if switch.is_checked():
                problems.append("the auto-capture switch is on by default")
            switch.check()
            time.sleep(0.5)
            stored = popup.evaluate("() => chrome.storage.local.get('ph_auto_capture')")
            if not stored.get("ph_auto_capture"):
                problems.append("the popup switch did not persist")
            popup.close()

            RECEIVED.clear()
            page2 = ctx.new_page()
            page2.goto(f"http://www.bestbuy.com:{PAGE_PORT}/product/acme-headphones-2", wait_until="load")
            for _ in range(40):
                if ingests():
                    break
                time.sleep(0.25)
            sent = ingests()
            if len(sent) != 1:
                problems.append(f"auto-capture sent {len(sent)} product pages (expected 1)")
            elif "Acme Headphones" not in sent[0][2].get("html", ""):
                problems.append("the sent page did not contain the product")

            RECEIVED.clear()
            page3 = ctx.new_page()
            page3.goto(f"http://www.bestbuy.com:{PAGE_PORT}/browse/headphones", wait_until="load")
            time.sleep(3)
            if ingests():
                problems.append("a category page was sent by auto-capture")
        except Exception as exc:
            problems.append(f"{type(exc).__name__}: {str(exc)[:200]}")
        finally:
            ctx.close()
    return problems


if __name__ == "__main__":
    serve(Pages, PAGE_PORT)
    serve(StubBackend, 8000)
    names = sys.argv[1:] or ["chromium", "msedge"]
    failed = False
    for name in names:
        print(f"== {name}")
        issues = run(name)
        for issue in issues:
            print("  FAIL:", issue)
        print("  PASS" if not issues else "  FAILED")
        failed = failed or bool(issues)
    sys.exit(1 if failed else 0)
