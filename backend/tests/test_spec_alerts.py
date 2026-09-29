import pytest
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.store import Store
from app.models.enums import DataSource
from app.services.spec_matcher import evaluate_spec_criteria, extract_specs_from_text


def test_extract_specs():
    title = "ASUS ROG Zephyrus 16-inch Gaming Laptop - 16GB DDR5 RAM - 1TB NVMe SSD - NVIDIA GeForce RTX 4060 8GB GDDR6 - 165Hz Display"
    specs = extract_specs_from_text(title)
    assert specs["ram_gb"] == 16
    assert specs["storage_gb"] == 1024
    assert "RTX 4060" in specs["gpu"]
    assert specs["vram_gb"] == 8
    assert specs["refresh_rate_hz"] == 165


def test_evaluate_spec_criteria_match():
    criteria = {
        "min_ram_gb": 16,
        "gpu_contains": "4060",
        "min_storage_gb": 512,
        "keywords": ["laptop"]
    }
    title = "Lenovo Legion 5 Laptop - 16GB RAM, 512GB SSD, RTX 4060"
    matched, details = evaluate_spec_criteria(
        criteria=criteria,
        title=title,
        price=849.99,
        currency="USD",
        target_price=900.0,
        target_currency="USD"
    )
    assert matched is True
    assert details["normalized_price"] == 849.99


def test_evaluate_spec_criteria_price_fail():
    criteria = {"gpu_contains": "4060"}
    title = "Alienware m16 RTX 4060 Laptop"
    matched, details = evaluate_spec_criteria(
        criteria=criteria,
        title=title,
        price=1299.99,
        currency="USD",
        target_price=900.0,
        target_currency="USD"
    )
    assert matched is False


@pytest.mark.asyncio
async def test_spec_alerts_api(client, db_session):
    # 1. Create a product that matches criteria
    from sqlalchemy import select
    stmt_b = select(Store).where(Store.domain == "bestbuy.com")
    store = (await db_session.execute(stmt_b)).scalar_one_or_none()
    if not store:
        store = Store(name="Best Buy", domain="bestbuy.com", slug="bestbuy")
        db_session.add(store)
        await db_session.flush()


    p = Product(
        title="Dell G15 Gaming Laptop - 16GB RAM - 512GB SSD - RTX 4060",
        canonical_slug="dell-g15-rtx-4060",
        category="Computers"
    )
    db_session.add(p)

    await db_session.flush()

    sp = StoreProduct(
        store_id=store.id,
        product_id=p.id,
        url="https://bestbuy.com/dell-g15",
        current_price=849.00,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    db_session.add(sp)
    await db_session.commit()

    # 2. Create SpecAlert via API
    create_res = await client.post("/api/v1/spec-alerts", json={
        "title": "Sub-$900 RTX 4060 Laptop Radar",
        "category": "Computers",
        "target_price": 900.0,
        "currency": "USD",
        "spec_criteria": {
            "min_ram_gb": 16,
            "gpu_contains": "4060",
            "keywords": ["laptop"]
        }
    })
    assert create_res.status_code == 201
    alert_id = create_res.json()["id"]

    # 3. List spec alerts
    list_res = await client.get("/api/v1/spec-alerts")
    assert list_res.status_code == 200
    assert len(list_res.json()) >= 1

    # 4. Check matches endpoint
    matches_res = await client.get(f"/api/v1/spec-alerts/{alert_id}/matches")
    assert matches_res.status_code == 200
    matches_data = matches_res.json()
    assert matches_data["match_count"] >= 1
    assert matches_data["matches"][0]["product_id"] == p.id

    # 5. Delete spec alert
    del_res = await client.delete(f"/api/v1/spec-alerts/{alert_id}")
    assert del_res.status_code == 200
