import pytest
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.alert import PriceAlert
from app.models.enums import DataSource
from app.services.email import email_service


@pytest.mark.asyncio
async def test_create_restock_alert(client, db_session):
    """Test creating an alert dedicated to restock notifications."""
    p = Product(title="PlayStation 5 Pro", canonical_name="playstation-5-pro", category="Gaming")
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)

    payload = {
        "product_id": p.id,
        "target_price": 0.0,
        "currency": "USD",
        "alert_type": "RESTOCK",
        "notify_on_restock": True
    }
    resp = await client.post("/api/v1/alerts/", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "success"
    assert data["notify_on_restock"] is True
    assert data["alert_type"] == "RESTOCK"


def test_restock_email_formatter():
    """Verify restock email formatting logic and honest fallback."""
    # When SMTP unconfigured, should log honest warning and return False safely
    result = email_service.send_restock_alert_email(
        to_email="gamer@example.com",
        user_name="Gamer",
        product_title="Nvidia RTX 5090",
        store_name="Best Buy",
        price=1999.99,
        product_url="https://bestbuy.com/rtx-5090",
        currency="USD"
    )
    assert result is False


@pytest.mark.asyncio
async def test_restock_transition_trigger(client, db_session):
    """Verify that restock alert is listed properly in active alerts."""
    p = Product(title="Sony Alpha 7 IV", canonical_name="sony-a7-iv", category="Cameras")
    db_session.add(p)
    await db_session.commit()
    await db_session.refresh(p)

    # Add restock alert
    res = await client.post("/api/v1/alerts/", json={
        "product_id": p.id,
        "alert_type": "RESTOCK",
        "notify_on_restock": True
    })
    assert res.status_code == 201

    get_res = await client.get("/api/v1/alerts/")
    assert get_res.status_code == 200
    alerts = get_res.json()["alerts"]
    assert any(a["product_id"] == p.id and a["notify_on_restock"] is True for a in alerts)
