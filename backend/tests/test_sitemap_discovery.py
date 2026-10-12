"""usp over our Chrome-impersonating client: reads a real sitemap index from a local server, refuses non-public hosts."""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.scraper import sitemap_discovery as sd

pytestmark = pytest.mark.skipif(not sd.AVAILABLE, reason="ultimate-sitemap-parser is not installed")

INDEX = '<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>{base}/sitemap-products.xml</loc></sitemap></sitemapindex>'
PRODUCTS = ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            '<url><loc>{base}/p/blue-kettle-123456</loc></url><url><loc>{base}/p/red-kettle-654321</loc></url></urlset>')


def _server():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            base = f"http://127.0.0.1:{self.server.server_port}"
            body = {"/robots.txt": f"Sitemap: {base}/sitemap.xml\n", "/sitemap.xml": INDEX.format(base=base),
                    "/sitemap-products.xml": PRODUCTS.format(base=base)}.get(self.path)
            if body is None:
                self.send_response(404); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Type", "text/plain" if self.path == "/robots.txt" else "application/xml"); self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_non_public_hosts_are_refused_before_any_request():
    assert sd.sitemap_page_urls("http://127.0.0.1:9/") == []
    resp = sd.ImpersonatingWebClient().get("http://169.254.169.254/latest/meta-data/")
    assert resp.__class__.__name__ == "WebClientErrorResponse"


def test_pages_come_out_of_a_nested_sitemap_index(monkeypatch):
    srv = _server()
    try:
        monkeypatch.setattr(sd, "is_safe_url_host", lambda url: True)   # the local test server is loopback by design
        urls = sd.sitemap_page_urls(f"http://127.0.0.1:{srv.server_port}/")
        assert sorted(u.rsplit("/", 1)[-1] for u in urls) == ["blue-kettle-123456", "red-kettle-654321"]
    finally:
        srv.shutdown()
