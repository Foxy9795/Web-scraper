"""Only PriceHound's own dashboard addresses may read the local API from a browser page; any other website must get no CORS permission."""
import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["https://evil.example", "http://evil.example", "http://localhost.evil.example", "http://127.0.0.1.evil.example:3010", "null"])
async def test_a_foreign_website_gets_no_cors_permission(client, origin):
    res = await client.get("/health", headers={"Origin": origin})
    assert "access-control-allow-origin" not in res.headers
    pre = await client.options("/api/v1/changes", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["http://localhost:3010", "http://127.0.0.1:3010"])
async def test_the_dashboards_own_addresses_are_allowed(client, origin):
    res = await client.get("/health", headers={"Origin": origin})
    assert res.headers.get("access-control-allow-origin") == origin
    assert res.headers.get("access-control-allow-credentials") == "true"
