import pytest
from app.models import Product, StoreListing, PriceHistory, Store


@pytest.mark.asyncio
async def test_audit_health_endpoint(client):
    res = await client.get("/api/v1/audit/health")
    assert res.status_code == 200
    data = res.json()
    assert "is_healthy" in data
    assert "provenance_issues" in data
    assert "guardrail_issues" in data
    assert "currency_mismatches" in data


@pytest.mark.asyncio
async def test_stores_directory_endpoints(client):
    res = await client.get("/api/v1/stores/")
    assert res.status_code == 200
    data = res.json()
    assert "stores" in data
    assert data["total_count"] >= 10

    # Filter by US
    res_us = await client.get("/api/v1/stores/?country=US")
    assert res_us.status_code == 200
    assert len(res_us.json()["stores"]) > 0


@pytest.mark.asyncio
async def test_deals_feed_endpoint(client, db_session):
    # Add a sample product with deal
    p = Product(canonical_name="Deals Test Item", category="Electronics", brand="TestBrand")
    db_session.add(p)
    await db_session.flush()

    listing = StoreListing(
        product_id=p.id,
        store_domain="bestbuy.com",
        url="https://bestbuy.com/deal",
        price=150.0,
        original_price=200.0,
        currency="USD",
        in_stock=True
    )
    db_session.add(listing)
    await db_session.commit()

    res = await client.get("/api/v1/deals/?currency=USD")
    assert res.status_code == 200
    data = res.json()
    assert "deals" in data
    assert "total_deals_found" in data
    assert len(data["deals"]) > 0
    assert data["deals"][0]["discount_percent"] == 25.0


@pytest.mark.asyncio
async def test_export_catalog_csv(client, db_session, auth_headers):
    p = Product(title="Export Test Item", canonical_slug="export-test-item", category="Electronics")
    db_session.add(p)
    await db_session.commit()

    res = await client.get("/api/v1/export/products/csv", headers=auth_headers)
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "Export Test Item" in res.text or "Product" in res.text


@pytest.mark.asyncio
async def test_integrations_scheduler_status(client, auth_headers):
    res = await client.get("/api/v1/integrations/scheduler/status", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "running" in data or "active_jobs_count" in data
