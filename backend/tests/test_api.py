import pytest
from httpx import AsyncClient
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode


@pytest.mark.asyncio
async def test_health_check_endpoint(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "PriceHound" in data["project"]


@pytest.mark.asyncio
async def test_auth_and_alerts_flow(client: AsyncClient, test_db):
    # 1. Register User
    reg_resp = await client.post("/api/v1/auth/register", json={
        "email": "tester@example.com",
        "password": "SecurePassword123!",
        "full_name": "Test User",
        "preferred_currency": "USD"
    })
    assert reg_resp.status_code == 201
    token_data = reg_resp.json()
    assert "access_token" in token_data
    token = token_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Get Profile
    me_resp = await client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "tester@example.com"

    # 3. Create Product in DB
    product = Product(title="Test Headphones Pro", canonical_slug="test-headphones-pro", category="Audio")
    test_db.add(product)
    await test_db.commit()
    await test_db.refresh(product)

    # 4. Create Price Alert
    alert_resp = await client.post("/api/v1/alerts/", json={
        "product_id": product.id,
        "target_price": 199.99,
        "currency": "USD"
    }, headers=headers)
    assert alert_resp.status_code == 201
    assert alert_resp.json()["status"] == "success"

    # 5. List Alerts
    list_alerts_resp = await client.get("/api/v1/alerts/", headers=headers)
    assert list_alerts_resp.status_code == 200
    assert len(list_alerts_resp.json()["alerts"]) == 1


@pytest.mark.asyncio
async def test_products_and_deals_api(client: AsyncClient, test_db, auth_headers):
    # Setup Store & Product
    store = Store(name="MegaStore", domain="megastore.com", slug="megastore", country=CountryCode.US, tier=StoreTier.TIER_A)
    product = Product(title="4K Smart OLED Monitor 32-inch", canonical_slug="4k-smart-oled-monitor-32", category="Electronics")
    test_db.add_all([store, product])
    await test_db.commit()
    await test_db.refresh(store)
    await test_db.refresh(product)

    listing = StoreProduct(
        product_id=product.id,
        store_id=store.id,
        url="https://megastore.com/monitor",
        current_price=749.99,
        original_price=999.99,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE,
        rating=4.8,
        review_count=350
    )
    test_db.add(listing)
    await test_db.commit()
    await test_db.refresh(listing)

    history = PriceHistory(
        store_product_id=listing.id,
        price=749.99,
        currency="USD",
        data_source=DataSource.SCRAPED_LIVE,
        sale_event="Summer Tech Sale"
    )
    test_db.add(history)
    await test_db.commit()

    # 1. List Products
    prod_resp = await client.get("/api/v1/products/?q=Monitor&currency=USD")
    assert prod_resp.status_code == 200
    p_data = prod_resp.json()
    assert len(p_data["products"]) == 1
    assert p_data["products"][0]["best_price"] == 749.99

    # 2. Product Detail
    detail_resp = await client.get(f"/api/v1/products/{product.id}?currency=USD")
    assert detail_resp.status_code == 200
    d_data = detail_resp.json()
    assert len(d_data["listings"]) == 1
    assert d_data["listings"][0]["data_source"] == "scraped_live"
    assert len(d_data["price_history"]) == 1
    assert d_data["price_history"][0]["sale_event"] == "Summer Tech Sale"

    # 3. Deals Endpoint
    deals_resp = await client.get("/api/v1/deals/?currency=USD")
    assert deals_resp.status_code == 200
    deals_data = deals_resp.json()
    assert len(deals_data["deals"]) >= 1
    assert deals_data["deals"][0]["discount_percent"] == 25.0

    # 4. Audit Health Endpoint
    audit_resp = await client.get("/api/v1/audit/health")
    assert audit_resp.status_code == 200
    audit_data = audit_resp.json()
    assert audit_data["is_healthy"] is True

    # 5. Delete Product Endpoint
    del_resp = await client.delete(
        f"/api/v1/products/{product.id}",
        headers=auth_headers,
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "success"

    # Verify product is removed
    get_after_del = await client.get(f"/api/v1/products/{product.id}")
    assert get_after_del.status_code == 404


@pytest.mark.asyncio
async def test_products_cache_concurrency():
    """Verify thread-safe concurrent reads and writes to products API cache under heavy async load."""
    import asyncio
    from app.api.products import (
        async_set_cached_product_response,
        async_get_cached_product_response,
        async_invalidate_products_cache
    )

    await async_invalidate_products_cache()

    async def worker(worker_id: int):
        for i in range(20):
            key = f"key_{worker_id % 5}"
            await async_set_cached_product_response(key, {"worker": worker_id, "i": i})
            res = await async_get_cached_product_response(key)
            assert res is not None

    # Launch 50 concurrent workers executing simultaneous cache writes/reads
    tasks = [worker(w) for w in range(50)]
    await asyncio.gather(*tasks)

    await async_invalidate_products_cache()
    cached = await async_get_cached_product_response("key_0")
    assert cached is None
