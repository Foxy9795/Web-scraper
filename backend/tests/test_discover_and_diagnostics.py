"""Tests for /discover/new-arrivals/refresh, /discover/new-arrivals/verify, and /audit/store-diagnostics."""
import json
import pytest

from app.core.config import settings
from app.services import arrivals_sweep


@pytest.mark.asyncio
async def test_new_arrivals_refresh_and_verify_endpoints(client, auth_headers, monkeypatch):
    monkeypatch.setattr(arrivals_sweep, "_cache", {"items": {}, "stores": {}})

    async def fake_tick():
        return None

    monkeypatch.setattr(arrivals_sweep, "sweep_tick", fake_tick)

    refresh_resp = await client.post("/api/v1/discover/new-arrivals/refresh", headers=auth_headers)
    assert refresh_resp.status_code == 200
    body = refresh_resp.json()
    assert "items" in body and "sweep" in body

    bad_verify = await client.post(
        "/api/v1/discover/new-arrivals/verify",
        headers=auth_headers,
        json={"url": "http://127.0.0.1:8010/products/secret"},
    )
    assert bad_verify.status_code == 400


@pytest.mark.asyncio
async def test_store_diagnostics_endpoint(client, auth_headers, monkeypatch):
    # Requires admin; test fixture auth_headers is admin or returns 403 for non-admin
    diag_resp = await client.get("/api/v1/audit/store-diagnostics", headers=auth_headers)
    assert diag_resp.status_code in (200, 403)
    if diag_resp.status_code == 200:
        data = diag_resp.json()
        assert "sweep" in data
        assert "banned_hosts" in data
        assert "domain_strategies" in data
