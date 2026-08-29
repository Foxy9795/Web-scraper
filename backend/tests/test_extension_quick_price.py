import pytest


@pytest.mark.asyncio
async def test_extension_quick_price_untracked(client):
    resp = await client.get("/api/v1/extension/quick-price?url=https://example.com/untracked-item")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_tracked"] is False


@pytest.mark.asyncio
async def test_extension_quick_price_empty_param(client):
    resp = await client.get("/api/v1/extension/quick-price?url=")
    assert resp.status_code == 400

