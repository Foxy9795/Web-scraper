import pytest
from app.services.scheduler import (
    start_scheduler,
    stop_scheduler,
    get_scheduler_status,
    set_global_interval,
    DEFAULT_INTERVAL_SECONDS
)


@pytest.mark.asyncio
async def test_scheduler_6_hour_defaults():
    assert DEFAULT_INTERVAL_SECONDS == 21600  # 6 Hours * 3600

    start_scheduler()
    status = get_scheduler_status()
    assert status["running"] is True
    assert status["global_interval_seconds"] == 21600
    assert status["global_interval_hours"] == 6.0

    # Test dynamic rescheduling
    set_global_interval(3600 * 3)  # 3 hours
    updated = get_scheduler_status()
    assert updated["global_interval_hours"] == 3.0

    # Reset back to 6 hours
    set_global_interval(21600)
    assert get_scheduler_status()["global_interval_hours"] == 6.0
    stop_scheduler()


@pytest.mark.asyncio
async def test_scheduler_api_endpoints(client, auth_headers):
    # 0. Unauthenticated access granted
    assert (await client.get("/api/v1/integrations/scheduler/status")).status_code == 200

    # 1. Get status authenticated
    res = await client.get("/api/v1/integrations/scheduler/status", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "running" in data
    assert "global_interval_hours" in data

    # 2. Update interval to 6 hours
    res_post = await client.post(
        "/api/v1/integrations/scheduler/interval",
        headers=auth_headers,
        json={"interval_hours": 6.0}
    )
    assert res_post.status_code == 200
    assert res_post.json()["interval_hours"] == 6.0

    # 3. Trigger all scrape cycle
    res_trigger = await client.post("/api/v1/integrations/scheduler/trigger-all", headers=auth_headers)
    assert res_trigger.status_code == 200
    assert res_trigger.json()["status"] == "dispatched"
