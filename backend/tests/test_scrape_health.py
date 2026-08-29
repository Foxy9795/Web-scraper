import pytest


@pytest.mark.asyncio
async def test_scrape_health_endpoint(client):
    resp = await client.get("/api/v1/admin/scrape-health")
    assert resp.status_code == 200
    data = resp.json()
    assert "global_summary" in data
    assert "stores" in data
    assert isinstance(data["stores"], list)

    # Verify audit alias
    resp_audit = await client.get("/api/v1/audit/scrape-health")
    assert resp_audit.status_code == 200
    data_audit = resp_audit.json()
    assert data_audit["global_summary"]["total_registered_stores"] >= 0

