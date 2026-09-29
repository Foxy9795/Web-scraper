import pytest
from sqlalchemy import select
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.enums import DataSource, StoreTier, StoreStatus, CountryCode


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_groups_and_bundles_full_lifecycle(client, test_db, auth_headers):
    # 0. Verify unauthenticated requests return 200 with root admin fallback
    unauth_resp = await client.get("/api/v1/groups/")
    assert unauth_resp.status_code == 200

    # 1. Fetch or create stores
    stmt_a = select(Store).where(Store.domain == "newegg.com")
    store_a = (await test_db.execute(stmt_a)).scalar_one_or_none()
    if not store_a:
        store_a = Store(name="Newegg", domain="newegg.com", slug="newegg", country=CountryCode.US, tier=StoreTier.TIER_A, status=StoreStatus.SUPPORTED)
        test_db.add(store_a)
        await test_db.commit()
        await test_db.refresh(store_a)

    stmt_b = select(Store).where(Store.domain == "amazon.com")
    store_b = (await test_db.execute(stmt_b)).scalar_one_or_none()
    if not store_b:
        store_b = Store(name="Amazon US", domain="amazon.com", slug="amazon-us", country=CountryCode.US, tier=StoreTier.TIER_A, status=StoreStatus.SUPPORTED)
        test_db.add(store_b)
        await test_db.commit()
        await test_db.refresh(store_b)

    # 2. Create products
    prod1 = Product(title="V-COLOR Manta XSky DDR5 32GB 6000MHz", canonical_slug="v-color-manta-xsky-32gb", category="Computers", brand="V-Color")
    prod2 = Product(title="Samsung 990 Pro SSD 2TB", canonical_slug="samsung-990-pro-2tb", category="Computers", brand="Samsung")
    test_db.add_all([prod1, prod2])
    await test_db.commit()
    await test_db.refresh(prod1)
    await test_db.refresh(prod2)

    # Product 1: Cheaper on Newegg ($419 vs $439 on Amazon)
    sp1_newegg = StoreProduct(product_id=prod1.id, store_id=store_a.id, url="https://newegg.com/p1", current_price=419.99, original_price=474.99, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE)
    sp1_amazon = StoreProduct(product_id=prod1.id, store_id=store_b.id, url="https://amazon.com/p1", current_price=439.99, original_price=474.99, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE)

    # Product 2: Cheaper on Amazon ($169 vs $189 on Newegg)
    sp2_newegg = StoreProduct(product_id=prod2.id, store_id=store_a.id, url="https://newegg.com/p2", current_price=189.99, original_price=219.99, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE)
    sp2_amazon = StoreProduct(product_id=prod2.id, store_id=store_b.id, url="https://amazon.com/p2", current_price=169.99, original_price=219.99, currency="USD", in_stock=True, data_source=DataSource.SCRAPED_LIVE)

    test_db.add_all([sp1_newegg, sp1_amazon, sp2_newegg, sp2_amazon])
    await test_db.commit()

    # 3. Test Smart Group Suggestions Endpoint
    sug_resp = await client.get("/api/v1/groups/suggestions", headers=auth_headers)
    assert sug_resp.status_code == 200
    sug_data = sug_resp.json()
    assert sug_data["count"] >= 1
    assert any("Computer" in s["name"] or s["is_smart"] for s in sug_data["suggestions"])

    # 4. Create a Custom Project Bundle ("Gaming PC Build 2026")
    create_resp = await client.post("/api/v1/groups/", headers=auth_headers, json={
        "name": "Gaming PC Build 2026",
        "description": "High performance DDR5 & NVMe setup",
        "icon": "🎮",
        "color": "#10b981",
        "target_budget": 700.0,
        "product_ids": [prod1.id]
    })
    assert create_resp.status_code == 201
    group_data = create_resp.json()
    group_id = group_data["group_id"]
    assert group_data["name"] == "Gaming PC Build 2026"
    assert group_data["item_count"] == 1
    assert group_data["best_split_total"] == 419.99
    assert group_data["budget_analysis"]["status"] == "UNDER_BUDGET"

    # 5. Add second product to group
    add_resp = await client.post(f"/api/v1/groups/{group_id}/items", headers=auth_headers, json={
        "product_id": prod2.id,
        "quantity": 1,
        "notes": "Primary boot drive"
    })
    assert add_resp.status_code == 200
    updated_bundle = add_resp.json()
    assert updated_bundle["item_count"] == 2
    # Best split: 419.99 (RAM @ Newegg) + 169.99 (SSD @ Amazon) = 589.98
    assert updated_bundle["best_split_total"] == 589.98
    assert updated_bundle["total_msrp"] == round(474.99 + 219.99, 2)
    assert updated_bundle["total_savings"] > 100.0

    # Verify Single-Store Basket Optimization
    baskets = updated_bundle["single_store_baskets"]
    assert len(baskets) == 2
    # Both stores carry both products (full coverage)
    assert all(b["has_full_coverage"] for b in baskets)
    for b in baskets:
        assert b["total_cost"] == 609.98
        assert b["price_difference_vs_split"] == 20.0

    # 6. List all groups for authenticated user
    list_resp = await client.get("/api/v1/groups/?currency=USD", headers=auth_headers)
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["count"] == 1
    assert list_data["groups"][0]["name"] == "Gaming PC Build 2026"

    # 7. Cross-user isolation check: register second user and verify they cannot access group
    user2_resp = await client.post("/api/v1/auth/register", json={
        "email": "second-user@example.com",
        "password": "Password456!",
        "full_name": "Second User"
    })
    user2_headers = {"Authorization": f"Bearer {user2_resp.json()['access_token']}"}

    # User 2 list should be empty
    user2_list = await client.get("/api/v1/groups/", headers=user2_headers)
    assert user2_list.status_code == 200
    assert user2_list.json()["count"] == 0

    # User 2 cannot get, update, or delete User 1's group (returns 404)
    assert (await client.get(f"/api/v1/groups/{group_id}", headers=user2_headers)).status_code == 404
    assert (await client.patch(f"/api/v1/groups/{group_id}", headers=user2_headers, json={"name": "Hacked"})).status_code == 404
    assert (await client.delete(f"/api/v1/groups/{group_id}", headers=user2_headers)).status_code == 404

    # 8. Update Group Budget and Metadata as owner
    patch_resp = await client.patch(f"/api/v1/groups/{group_id}", headers=auth_headers, json={
        "name": "Dream Gaming PC Rig",
        "target_budget": 500.0
    })
    assert patch_resp.status_code == 200
    patched_data = patch_resp.json()
    assert patched_data["name"] == "Dream Gaming PC Rig"
    # Total is 589.98 > 500.0, so should be OVER_BUDGET
    assert patched_data["budget_analysis"]["status"] == "OVER_BUDGET"

    # 9. Remove product 1 from group
    del_item_resp = await client.delete(f"/api/v1/groups/{group_id}/items/{prod1.id}", headers=auth_headers)
    assert del_item_resp.status_code == 200
    after_del = del_item_resp.json()
    assert after_del["item_count"] == 1
    assert after_del["items"][0]["product_id"] == prod2.id

    # 10. Delete Group as owner
    del_group_resp = await client.delete(f"/api/v1/groups/{group_id}", headers=auth_headers)
    assert del_group_resp.status_code == 200
    assert del_group_resp.json()["status"] == "success"

    # Verify group is gone
    get_gone = await client.get(f"/api/v1/groups/{group_id}", headers=auth_headers)
    assert get_gone.status_code == 404
