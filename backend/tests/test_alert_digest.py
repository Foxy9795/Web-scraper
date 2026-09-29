import pytest
from app.models.product import Product
from app.models.digest import PendingDigestNotification
from app.services.digest import (
    queue_digest_notification,
    get_pending_user_digest_items,
    build_digest_summary,
    dispatch_user_digest
)


@pytest.mark.asyncio
async def test_alert_digest_flow(client, db_session):
    # 1. Update digest frequency
    pref_res = await client.put("/api/v1/digest/preferences", json={"frequency": "weekly"})
    assert pref_res.status_code == 200
    assert pref_res.json()["digest_frequency"] == "weekly"

    # 2. Add product and queue pending notifications
    p = Product(title="MacBook Air M3", canonical_name="macbook-air-m3", category="Computers")
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)

    # Queue 2 items (price drop and restock)
    from app.api.auth import _get_or_create_root_admin
    user = await _get_or_create_root_admin(db_session)

    await queue_digest_notification(
        session=db_session,
        user_id=user.id,
        product_id=p.id,
        product_title=p.title,
        old_price=1099.0,
        new_price=949.0,
        target_price=999.0,
        currency="USD",
        store_name="Amazon",
        url="https://amazon.com/macbook",
        event_type="price_drop"
    )
    await queue_digest_notification(
        session=db_session,
        user_id=user.id,
        product_id=p.id,
        product_title=p.title,
        new_price=949.0,
        currency="USD",
        store_name="Best Buy",
        url="https://bestbuy.com/macbook",
        event_type="restock"
    )
    await db_session.commit()

    # 3. View pending digest
    pending_res = await client.get("/api/v1/digest/pending")
    assert pending_res.status_code == 200
    p_data = pending_res.json()
    assert p_data["pending_count"] == 2
    assert p_data["summary"]["drops_count"] == 1
    assert p_data["summary"]["restocks_count"] == 1

    # 4. Trigger send-now
    send_res = await client.post("/api/v1/digest/send-now")
    assert send_res.status_code == 200
    assert send_res.json()["items_count"] == 2

    # 5. Verify queue is now cleared
    check_empty = await client.get("/api/v1/digest/pending")
    assert check_empty.json()["pending_count"] == 0
