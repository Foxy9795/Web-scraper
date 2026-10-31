import pytest
from app.services.notifications import (
    load_alert_settings,
    save_alert_settings,
    trigger_price_alert,
    send_webhook_alert
)


def test_alert_settings_lifecycle():
    settings = load_alert_settings()
    assert "min_drop_pct" in settings
    assert "desktop_notifications" in settings

    updated = save_alert_settings({"min_drop_pct": 5.0})
    assert updated["min_drop_pct"] == 5.0


def test_price_drop_threshold_evaluation():
    # Set threshold to 5.0%
    save_alert_settings({"min_drop_pct": 5.0})

    # 1. Price drop from 100 to 95 = 5% drop (meets 5% threshold)
    res = trigger_price_alert(
        product_title="Sony WH-1000XM5",
        current_price=95.0,
        old_price=100.0,
        mrp=120.0,
        discount_pct=20.8,
        currency_code="USD",
        store_name="Best Buy"
    )
    assert res["alert_fired"] is True

    # 2. Negligible drop (from 100 to 99 = 1% drop with 5% min threshold)
    res_small = trigger_price_alert(
        product_title="Sony WH-1000XM5",
        current_price=99.0,
        old_price=100.0,
        mrp=120.0,
        currency_code="USD",
        store_name="Best Buy"
    )
    assert res_small["alert_fired"] is False


@pytest.mark.asyncio
async def test_alerts_api_endpoints(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.alerts.send_desktop_toast", lambda **kwargs: True)
    monkeypatch.setattr("app.api.alerts.send_webhook_alert", lambda **kwargs: True)

    # Test GET settings
    get_res = await client.get(
        "/api/v1/alerts/settings/config",
        headers=auth_headers,
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert "min_drop_pct" in data

    # Test POST settings
    post_res = await client.post(
        "/api/v1/alerts/settings/config",
        headers=auth_headers,
        json={
            "desktop_notifications": True,
            "webhook_url": "https://example.invalid/webhook",
            "min_drop_pct": 7.5,
            "alert_cooldown_hours": 4,
            "notify_on_target": True,
            "notify_on_back_in_stock": True,
        },
    )
    assert post_res.status_code == 200
    assert post_res.json()["settings"]["min_drop_pct"] == 7.5

    # Test trigger test alert
    test_res = await client.post(
        "/api/v1/alerts/test",
        headers=auth_headers,
    )
    assert test_res.status_code == 200
    # the test goes to the webhook saved on the account; with none saved it says so instead of reporting a success
    assert test_res.json()["status"] == "error" and test_res.json()["webhook_dispatched"] is False
    assert "No webhook address" in test_res.json()["message"]
