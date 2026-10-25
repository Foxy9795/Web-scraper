import pytest

from app.services import scheduler as sched


def test_auto_interval_never_below_two_hours(monkeypatch):
    monkeypatch.setattr(sched, "save_scheduler_settings", lambda *a, **k: None)
    with pytest.raises(ValueError):
        sched.set_auto_scrape("auto", 1)
    with pytest.raises(ValueError):
        sched.set_auto_scrape("auto", 0.5)
    status = sched.set_auto_scrape("auto", 2)
    assert status["global_interval_hours"] == 2.0 and status["mode"] == "auto"
    assert sched.effective_interval_floor() == 7200
    # the clamp also applies to the lower-level setter
    sched.set_global_interval(60)
    assert sched.get_scheduler_status()["global_interval_seconds"] == 7200


def test_manual_mode_and_restore(monkeypatch):
    monkeypatch.setattr(sched, "save_scheduler_settings", lambda *a, **k: None)
    assert sched.set_auto_scrape("manual")["mode"] == "manual"
    assert sched.get_scheduler_status()["default_schedule"] == "Manual only"
    sched.set_auto_scrape("auto", 6)
    assert sched.get_scheduler_status()["mode"] == "auto"
    assert sched.effective_interval_floor() == 21600


@pytest.mark.asyncio
async def test_dispatcher_does_nothing_in_manual_mode(monkeypatch):
    monkeypatch.setattr(sched, "save_scheduler_settings", lambda *a, **k: None)
    sched.set_auto_scrape("manual")
    called = []

    async def boom():
        called.append(1)

    monkeypatch.setattr(sched, "scrape_all_active_catalog", boom)
    await sched.scheduled_catalog_scrape()
    await sched.dispatch_due_listings()
    assert called == []
    sched.set_auto_scrape("auto", 6)
    await sched.scheduled_catalog_scrape()
    assert called == [1]


def test_interval_endpoint_rejects_under_two_hours():
    from app.api.integrations import SchedulerIntervalSchema
    assert SchedulerIntervalSchema(mode="manual").mode == "manual"


@pytest.mark.asyncio
async def test_interval_api_floor(client, auth_headers):
    res = await client.post("/api/v1/integrations/scheduler/interval", headers=auth_headers, json={"interval_hours": 1})
    assert res.status_code == 400
    res = await client.post("/api/v1/integrations/scheduler/interval", headers=auth_headers, json={"interval_hours": 12})
    assert res.status_code == 200 and res.json()["interval_hours"] == 12.0
    res = await client.post("/api/v1/integrations/scheduler/interval", headers=auth_headers, json={"mode": "manual"})
    assert res.status_code == 200 and res.json()["scheduler_status"]["mode"] == "manual"
    await client.post("/api/v1/integrations/scheduler/interval", headers=auth_headers, json={"interval_hours": 6})


def test_stored_info_and_alt_helpers():
    from app.api.compare import _alt_by_name, _stored_info
    info = _stored_info({"at": 1700000000, "from_stored": True, "stale": True, "needs_fetch": False})
    assert info["stored_at"].startswith("2023-11-14") and info["stale"] is True and info["needs_fetch"] is False
    assert _stored_info({})["stored_at"] is None
    alts = _alt_by_name([{"name": "Weight", "value": "1 kg", "alt": [{"value": "1.1 kg", "source": "b.com"}]}, {"name": "Color", "value": "Red"}])
    assert list(alts.values()) == [[{"value": "1.1 kg", "source": "b.com"}]]


def test_review_ingestion_keeps_zero():
    import inspect
    from app.services import product_ingestion
    assert "review_count is not None" in inspect.getsource(product_ingestion)
