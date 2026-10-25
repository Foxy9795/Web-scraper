"""A Vercel "Security Checkpoint" 429 is a bot challenge (TLS/UA mismatch), not throttling: layer 1 must report a block so browser-grade TLS layers run."""
import httpx
import pytest

from app.scraper import cascade as cascade_module
from app.scraper.cascade import ScraperCascade


def _client_returning(status, headers):
    class _Client:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, headers=None):
            return httpx.Response(status, headers=_Client.h, content=b"<html>checkpoint</html>", request=httpx.Request("GET", url))
    _Client.h = headers
    return _Client


@pytest.mark.asyncio
async def test_vercel_challenge_429_is_reported_as_a_block_not_a_rate_limit(monkeypatch):
    monkeypatch.setattr(cascade_module.httpx, "AsyncClient", _client_returning(429, {"x-vercel-mitigated": "challenge"}))
    text, status = await ScraperCascade()._layer_1_httpx_once("https://example.com/products/x", None)
    assert text is None and status == 403


@pytest.mark.asyncio
async def test_plain_429_stays_a_rate_limit(monkeypatch):
    monkeypatch.setattr(cascade_module.httpx, "AsyncClient", _client_returning(429, {}))
    text, status = await ScraperCascade()._layer_1_httpx_once("https://example.com/products/x", None)
    assert text is None and status == 429
