"""L2D (primp) / L2E (impit): redirects are followed by hand through the SSRF guard; a private host is never fetched."""
import sys
import types

import pytest

from app.scraper import browser_setup
from app.scraper.cascade import ScraperCascade


class _Resp:
    def __init__(self, status, text="", location=None):
        self.status_code = status
        self.text = text
        self.headers = {"location": location} if location else {}


def _fake_primp(monkeypatch, responses, seen):
    class Client:
        def __init__(self, **kw):
            seen["kw"] = kw

        async def get(self, url):
            seen.setdefault("urls", []).append(url)
            return responses.pop(0)

    monkeypatch.setitem(sys.modules, "primp", types.SimpleNamespace(AsyncClient=Client))


@pytest.mark.asyncio
async def test_primp_follows_a_redirect_by_hand_and_returns_the_final_page(monkeypatch):
    seen = {}
    _fake_primp(monkeypatch, [_Resp(302, location="/p/kettle-2"), _Resp(200, "<html>Acme Kettle</html>")], seen)
    html, status = await ScraperCascade()._layer_2_rust_client("primp", "https://8.8.8.8/p/kettle", None)
    assert status == 200 and "Acme Kettle" in html
    assert seen["kw"]["follow_redirects"] is False   # never auto-follow: every hop is checked
    assert seen["urls"] == ["https://8.8.8.8/p/kettle", "https://8.8.8.8/p/kettle-2"]


@pytest.mark.asyncio
async def test_a_redirect_to_a_private_host_is_never_fetched(monkeypatch):
    seen = {}
    _fake_primp(monkeypatch, [_Resp(302, location="http://127.0.0.1/admin"), _Resp(200, "secret")], seen)
    html, status = await ScraperCascade()._layer_2_rust_client("primp", "https://8.8.8.8/p/1", None)
    assert html is None and status in (0, 404)   # dropped either by the SSRF guard or as an off-host redirect
    assert seen["urls"] == ["https://8.8.8.8/p/1"]


def test_rust_client_availability_reflects_the_installed_package(monkeypatch):
    browser_setup.rust_client_available.cache_clear()
    monkeypatch.setitem(sys.modules, "primp", None)   # import raises ImportError
    assert browser_setup.rust_client_available("primp") is False
    assert browser_setup.rust_client_available("nonsense") is False
    browser_setup.rust_client_available.cache_clear()


def test_impit_client_is_built_with_the_arguments_the_installed_version_accepts():
    """The L2E layer once passed `proxy_url`, which impit 0.14 rejects; every call failed and was logged once. Build the real client."""
    impit = pytest.importorskip("impit")
    impit.AsyncClient(browser="chrome", follow_redirects=False, timeout=25, proxy=None)
