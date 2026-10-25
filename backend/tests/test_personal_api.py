import pytest
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.enums import DataSource


@pytest.mark.asyncio
async def test_personal_api_key_lifecycle(client, db_session):
    # 1. Generate API key
    gen_res = await client.post("/api/v1/user/api-key")
    assert gen_res.status_code == 200
    data = gen_res.json()
    assert data["success"] is True
    api_key = data["api_key"]
    assert api_key.startswith("ph_live_")

    # 2. Inspect key status (masked)
    status_res = await client.get("/api/v1/user/api-key")
    assert status_res.status_code == 200
    st = status_res.json()
    assert st["has_key"] is True
    assert "ph_live_" in st["masked_key"]
    assert st["masked_key"].startswith("ph_live_")
    assert api_key not in st["masked_key"]  # the raw key is never retrievable after creation

    # 3. Setup tracked product
    from sqlalchemy import select
    stmt = select(Store).where(Store.domain == "bhphotovideo.com")
    store = (await db_session.execute(stmt)).scalar_one_or_none()
    if not store:
        store = Store(name="B&H Photo", domain="bhphotovideo.com", slug="bhphoto")
        db_session.add(store)
        await db_session.flush()


    p = Product(title="Fujifilm X-T5", canonical_slug="fujifilm-x-t5", category="Cameras")
    db_session.add(p)
    await db_session.flush()


    sp = StoreProduct(
        store_id=store.id,
        product_id=p.id,
        url="https://bhphotovideo.com/fuji-xt5",
        current_price=1699.0,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    db_session.add(sp)
    await db_session.flush()

    ph = PriceHistory(
        store_product_id=sp.id,
        price=1699.0,
        currency="USD",
        data_source=DataSource.SCRAPED_LIVE,
        scrape_layer="cascade"
    )
    db_session.add(ph)
    await db_session.commit()

    # Track via alert
    await client.post("/api/v1/alerts/", json={
        "product_id": p.id,
        "target_price": 1600.0
    })

    # 4. Pull data feed using X-API-Key header (JSON)
    feed_res = await client.get("/api/v1/data/history", headers={"X-API-Key": api_key})
    assert feed_res.status_code == 200
    feed_data = feed_res.json()
    assert feed_data["tracked_count"] >= 1
    assert feed_data["products"][0]["title"] == "Fujifilm X-T5"

    # 5. Pull data feed using query param (CSV)
    csv_res = await client.get(f"/api/v1/data/history?api_key={api_key}&format=csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers.get("content-type", "")
    assert "Fujifilm X-T5" in csv_res.text
    assert "1699.0" in csv_res.text

    # 6. Revoke key
    revoke_res = await client.delete("/api/v1/user/api-key")
    assert revoke_res.status_code == 200

    # 7. Verify revoked key is rejected
    rej_res = await client.get("/api/v1/data/history", headers={"X-API-Key": api_key})
    assert rej_res.status_code == 401


@pytest.mark.asyncio
async def test_personal_data_needs_an_explicit_key_or_login_even_in_guest_mode(client):
    res = await client.get("/api/v1/data/history")
    assert res.status_code == 401
