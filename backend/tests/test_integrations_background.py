"""Background jobs started from the API: strong references (asyncio only keeps a weak one) and who may start a whole-catalog scrape."""
import asyncio
import gc
import logging

import pytest

from app.api import integrations
from app.core.config import settings


@pytest.fixture
def guest_off(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_GUEST_ACCESS", False)


@pytest.mark.asyncio
async def test_background_task_is_not_garbage_collected_before_it_finishes():
    done = asyncio.Event()
    result = []

    async def job():
        await asyncio.sleep(0.05)
        result.append("ran")
        done.set()

    integrations._spawn_background(job())
    gc.collect()                                   # a dropped task with no strong reference could vanish here
    await asyncio.wait_for(done.wait(), 2)
    assert result == ["ran"]
    await asyncio.sleep(0)                         # let the done-callback run
    assert not integrations._BACKGROUND_TASKS, "finished tasks must be released"


@pytest.mark.asyncio
async def test_background_failure_is_logged_not_lost(caplog):
    async def boom():
        raise RuntimeError("scrape exploded")

    with caplog.at_level(logging.ERROR, logger=integrations.logger.name):
        task = integrations._spawn_background(boom())
        await asyncio.wait([task])
        await asyncio.sleep(0)
    assert any("Background job failed" in r.getMessage() and r.exc_info for r in caplog.records)


async def _register(client, email):
    r = await client.post("/api/v1/auth/register", json={"email": email, "password": "SecurePassword123!", "full_name": "T", "preferred_currency": "USD"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio
async def test_whole_catalog_scrape_is_admin_only(client, guest_off, monkeypatch):
    calls = []

    async def fake_catalog_scrape():
        calls.append("catalog")

    monkeypatch.setattr(integrations, "scrape_all_active_catalog", fake_catalog_scrape)
    admin = await _register(client, "first-user-is-admin@example.com")      # the first real user becomes the admin
    ordinary = await _register(client, "ordinary-user@example.com")

    assert (await client.post("/api/v1/integrations/scheduler/trigger-all")).status_code == 401
    assert (await client.post("/api/v1/integrations/scheduler/trigger-all", headers=ordinary)).status_code == 403
    assert calls == []
    response = await client.post("/api/v1/integrations/scheduler/trigger-all", headers=admin)
    assert response.status_code == 200 and response.json()["status"] == "dispatched"
    await asyncio.sleep(0.05)
    assert calls == ["catalog"]
