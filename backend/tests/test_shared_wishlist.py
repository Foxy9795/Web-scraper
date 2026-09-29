import pytest
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.store import Store
from app.models.enums import DataSource


@pytest.mark.asyncio
async def test_shared_wishlist_flow(client, db_session):
    # Setup product
    p = Product(title="AirPods Pro 2", canonical_name="airpods-pro-2", category="Audio")
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)

    # 1. Add to wishlist
    add_res = await client.post("/api/v1/wishlist", json={"product_id": p.id})
    assert add_res.status_code == 200

    # 2. Generate share link
    share_res = await client.post("/api/v1/wishlist/share")
    assert share_res.status_code == 200
    share_data = share_res.json()
    token = share_data["share_token"]
    assert token.startswith("wl_")

    # 3. Public guest views shared wishlist
    public_res = await client.get(f"/api/v1/wishlist/shared/{token}")
    assert public_res.status_code == 200
    public_data = public_res.json()
    assert public_data["items_count"] == 1
    assert public_data["items"][0]["is_claimed"] is False

    # 4. Guest claims the item
    claim_res = await client.post(
        f"/api/v1/wishlist/shared/{token}/claim/{p.id}",
        json={"claimed_by_name": "Uncle Bob"}
    )
    assert claim_res.status_code == 200
    assert claim_res.json()["is_claimed"] is True

    # 5. Second guest attempts to double-claim the same item -> 409 Conflict
    double_claim = await client.post(
        f"/api/v1/wishlist/shared/{token}/claim/{p.id}",
        json={"claimed_by_name": "Aunt Lisa"}
    )
    assert double_claim.status_code == 409

    # 6. Guest unclaims the item
    unclaim_res = await client.post(f"/api/v1/wishlist/shared/{token}/unclaim/{p.id}")
    assert unclaim_res.status_code == 200
    assert unclaim_res.json()["is_claimed"] is False

    # 7. Verify item is unclimed in public view
    verify_res = await client.get(f"/api/v1/wishlist/shared/{token}")
    assert verify_res.json()["items"][0]["is_claimed"] is False


@pytest.mark.asyncio
async def test_wishlist_optimize_cart(client, db_session):
    from sqlalchemy import select
    stmt_a = select(Store).where(Store.domain == "amazon.com")
    store_amz = (await db_session.execute(stmt_a)).scalar_one_or_none()
    if not store_amz:
        store_amz = Store(name="Amazon", domain="amazon.com", slug="amazon-us")
        db_session.add(store_amz)
        await db_session.flush()

    stmt_t = select(Store).where(Store.domain == "target.com")
    store_tgt = (await db_session.execute(stmt_t)).scalar_one_or_none()
    if not store_tgt:
        store_tgt = Store(name="Target", domain="target.com", slug="target")
        db_session.add(store_tgt)
        await db_session.flush()


    p1 = Product(title="Echo Dot", canonical_name="echo-dot", category="Audio")
    p2 = Product(title="Kindle Paperwhite", canonical_name="kindle-paperwhite", category="Electronics")
    db_session.add_all([p1, p2])
    await db_session.flush()

    sp1 = StoreProduct(
        store_id=store_amz.id,
        product_id=p1.id,
        url="https://amazon.com/echo",
        current_price=25.0,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    sp2 = StoreProduct(
        store_id=store_amz.id,
        product_id=p2.id,
        url="https://amazon.com/kindle",
        current_price=120.0,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    db_session.add_all([sp1, sp2])
    await db_session.commit()

    # Add both to wishlist
    await client.post("/api/v1/wishlist", json={"product_id": p1.id})
    await client.post("/api/v1/wishlist", json={"product_id": p2.id})

    # Run optimizer
    opt_res = await client.post("/api/v1/wishlist/optimize-cart")
    assert opt_res.status_code == 200
    opt_data = opt_res.json()
    assert opt_data["total_landed_cost"] == 145.0  # 25 + 120, $35 threshold cleared so $0 shipping!
    assert opt_data["total_shipping_cost"] == 0.0
