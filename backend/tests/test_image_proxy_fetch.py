"""
image_proxy against a real local HTTP server: what it must serve, and what it must refuse (private hosts, redirects into them, non-images, oversize).

The SSRF guard blocks loopback, which is exactly what a local test server is, so the success-path tests swap the guard for one that allows only
the test server's own port. The refusal tests run against the real guard.
"""
import io
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image

from app.api import image_proxy

PROXY = "/api/v1/images/proxy"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), (200, 30, 30)).save(buf, "PNG")
    return buf.getvalue()


class _Origin:
    """A tiny web server whose behaviour per path is configured by the test."""

    def __init__(self):
        self.hits = []
        self.routes = {}
        origin = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                origin.hits.append(self.path)
                status, headers, body = origin.routes.get(self.path, (404, {}, b"nope"))
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self):
        self.server.shutdown()


@pytest.fixture
def origin():
    o = _Origin()
    image_proxy._PROCESSED_IMAGE_CACHE.clear()
    yield o
    o.close()
    image_proxy._PROCESSED_IMAGE_CACHE.clear()


@pytest.fixture
def allow_only_origin(monkeypatch, origin):
    """Loopback is normally blocked; allow just this test server so the success paths can run."""
    async def guard(url):
        return f":{origin.port}/" in url

    monkeypatch.setattr(image_proxy, "is_safe_url_host_async", guard)
    monkeypatch.setattr(image_proxy, "is_valid_product_image_url", lambda url: f":{origin.port}/" in url)


# ── refusals (real guard) ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8010/a.jpg",
    "http://localhost/a.jpg",
    "http://169.254.169.254/latest/meta-data/a.jpg",
    "http://10.0.0.5/a.jpg",
    "http://[::1]/a.jpg",
    "file:///etc/passwd.jpg",
    "ftp://example.com/a.jpg",
    "javascript:alert(1)//a.jpg",
])
async def test_private_and_non_http_targets_are_refused(client, url):
    response = await client.get(PROXY, params={"url": url})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_missing_url_is_a_validation_error(client):
    assert (await client.get(PROXY)).status_code == 422


# ── success path ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_serves_a_real_image_then_answers_repeats_from_cache(client, origin, allow_only_origin):
    origin.routes["/p/shoe.png"] = (200, {"Content-Type": "image/png"}, _png())
    first = await client.get(PROXY, params={"url": origin.url("/p/shoe.png")})
    assert first.status_code == 200 and first.content.startswith(b"\x89PNG") and first.headers["content-type"] == "image/png"
    assert first.headers["x-content-type-options"] == "nosniff"
    second = await client.get(PROXY, params={"url": origin.url("/p/shoe.png")})
    assert second.status_code == 200 and second.content == first.content
    assert origin.hits.count("/p/shoe.png") == 1, "the repeat request must not hit the origin again"
    cached = await client.get(PROXY, params={"url": origin.url("/p/shoe.png")}, headers={"If-None-Match": first.headers["etag"]})
    assert cached.status_code == 304


@pytest.mark.asyncio
async def test_follows_a_redirect_to_an_allowed_image(client, origin, allow_only_origin):
    origin.routes["/old.png"] = (302, {"Location": "/new.png"}, b"")
    origin.routes["/new.png"] = (200, {"Content-Type": "image/png"}, _png())
    response = await client.get(PROXY, params={"url": origin.url("/old.png")})
    assert response.status_code == 200 and response.content.startswith(b"\x89PNG")


@pytest.mark.asyncio
async def test_sniffs_the_type_when_the_server_mislabels_an_image(client, origin, allow_only_origin):
    origin.routes["/mislabelled.jpg"] = (200, {"Content-Type": "application/octet-stream"}, _png())
    response = await client.get(PROXY, params={"url": origin.url("/mislabelled.jpg")})
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"


# ── refusals on content ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_html_pretending_to_be_an_image_is_rejected(client, origin, allow_only_origin):
    origin.routes["/fake.jpg"] = (200, {"Content-Type": "text/html"}, b"<html><body>" + b"x" * 200 + b"</body></html>")
    response = await client.get(PROXY, params={"url": origin.url("/fake.jpg")})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_svg_is_rejected(client, origin, allow_only_origin):
    origin.routes["/a.png"] = (200, {"Content-Type": "image/svg+xml"}, b"<svg xmlns='http://www.w3.org/2000/svg'>" + b" " * 100 + b"</svg>")
    assert (await client.get(PROXY, params={"url": origin.url("/a.png")})).status_code == 400


@pytest.mark.asyncio
async def test_oversize_image_is_refused(client, origin, allow_only_origin, monkeypatch):
    monkeypatch.setattr(image_proxy, "_MAX_IMAGE_BYTES", 1024)
    origin.routes["/big.png"] = (200, {"Content-Type": "image/png"}, _png() + b"\0" * 4096)
    assert (await client.get(PROXY, params={"url": origin.url("/big.png")})).status_code == 413


@pytest.mark.asyncio
async def test_redirect_loop_is_cut_off(client, origin, allow_only_origin):
    origin.routes["/a.png"] = (302, {"Location": "/b.png"}, b"")
    origin.routes["/b.png"] = (302, {"Location": "/a.png"}, b"")
    assert (await client.get(PROXY, params={"url": origin.url("/a.png")})).status_code == 400


@pytest.mark.asyncio
async def test_redirect_into_a_blocked_host_is_refused(client, origin, allow_only_origin):
    origin.routes["/r.png"] = (302, {"Location": "http://169.254.169.254/latest/meta-data/x.png"}, b"")
    response = await client.get(PROXY, params={"url": origin.url("/r.png")})
    assert response.status_code == 400
    assert not any("169.254" in hit for hit in origin.hits)


@pytest.mark.asyncio
async def test_upstream_404_is_passed_on_and_never_cached(client, origin, allow_only_origin):
    response = await client.get(PROXY, params={"url": origin.url("/missing.png")})
    assert response.status_code == 404
    origin.routes["/missing.png"] = (200, {"Content-Type": "image/png"}, _png())
    assert (await client.get(PROXY, params={"url": origin.url("/missing.png")})).status_code == 200
