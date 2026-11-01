import pytest
from datetime import datetime, timedelta, timezone
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.purchase import UserPurchase
from app.models.enums import DataSource
from app.services.purchase_retrospective import compute_purchase_retrospective


def test_compute_purchase_retrospective_beat_market():
    purchase = UserPurchase(
        user_id=1,
        product_id=1,
        store_name="Best Buy",
        purchase_price=100.0,
        currency="USD",
        purchased_at=datetime.now(timezone.utc) - timedelta(days=10)
    )
    product = Product(title="Test Product")
    store = Store(name="Best Buy", domain="bestbuy.com")
    listing = StoreProduct(
        store=store,
        current_price=130.0,
        currency="USD",
        in_stock=True
    )
    product.listings = [listing]

    res = compute_purchase_retrospective(purchase, product)
    assert res["status"] == "BEAT_THE_MARKET"
    assert res["delta_amount"] == 30.0
    assert res["badge_color"] == "emerald"


def test_compute_purchase_retrospective_price_protection():
    purchase = UserPurchase(
        user_id=1,
        product_id=1,
        store_name="Target",
        purchase_price=150.0,
        currency="USD",
        purchased_at=datetime.now(timezone.utc) - timedelta(days=12)
    )
    product = Product(title="Target Product")
    store = Store(name="Target", domain="target.com")
    listing = StoreProduct(
        store=store,
        current_price=110.0,
        currency="USD",
        in_stock=True,
        return_days=30,         # the window the store's own page states
    )
    product.listings = [listing]

    res = compute_purchase_retrospective(purchase, product)
    assert res["window_days"] == 30
    assert res["status"] == "PRICE_PROTECTION_OPPORTUNITY"
    assert res["delta_amount"] == -40.0
    assert res["badge_color"] == "amber"


@pytest.mark.asyncio
async def test_purchases_api_flow(client, db_session):
    p = Product(title="Sony WH-1000XM5", canonical_name="sony-xm5", category="Audio")
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)

    # 1. Log purchase
    log_res = await client.post("/api/v1/purchases", json={
        "product_id": p.id,
        "purchase_price": 329.99,
        "currency": "USD",
        "store_name": "Amazon",
        "notes": "Bought during Prime Day"
    })
    assert log_res.status_code == 201
    purchase_id = log_res.json()["id"]

    # 2. List purchases with retrospective analysis
    list_res = await client.get("/api/v1/purchases")
    assert list_res.status_code == 200
    purchases = list_res.json()
    assert len(purchases) == 1
    assert purchases[0]["purchase_id"] == purchase_id
    assert purchases[0]["purchase_price"] == 329.99
    assert purchases[0]["status"] in ("FAIR_PRICE", "BEAT_THE_MARKET", "PRICE_PROTECTION_OPPORTUNITY", "PRICE_DROPPED")

    # 3. Delete purchase
    del_res = await client.delete(f"/api/v1/purchases/{purchase_id}")
    assert del_res.status_code == 200

    # 4. Verify empty
    check_empty = await client.get("/api/v1/purchases")
    assert len(check_empty.json()) == 0


def test_no_window_is_assumed_when_the_store_states_none():
    purchase = UserPurchase(id=2, user_id=1, product_id=1, store_name="Target", purchase_price=150.0, currency="USD", purchased_at=datetime.now(timezone.utc) - timedelta(days=12))
    product = Product(title="Target Product")
    product.listings = [StoreProduct(store=Store(name="Target", domain="target.com"), current_price=110.0, currency="USD", in_stock=True)]
    res = compute_purchase_retrospective(purchase, product)
    assert res["window_days"] is None and res["status"] == "PRICE_DROPPED"
    assert "assumed" in res["advice"]
