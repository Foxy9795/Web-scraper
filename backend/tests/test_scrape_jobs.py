"""Re-scrape and discovery run as background jobs: they answer at once, record real events as they happen, survive the page closing, and are not started twice."""
import asyncio

import pytest

from app.models.product import Product
from app.services import scrape_jobs


@pytest.fixture(autouse=True)
def _clean_jobs():
    scrape_jobs.JOBS.clear()
    yield
    scrape_jobs.JOBS.clear()


async def _wait_for(job, timeout=15.0):
    for _ in range(int(timeout / 0.02)):
        if job.status != "running":
            return
        await asyncio.sleep(0.02)
    raise AssertionError("job did not finish")


@pytest.mark.asyncio
async def test_a_discover_job_answers_at_once_and_reports_stores_as_they_are_found(client, db_session, monkeypatch):
    db_session.add(Product(canonical_name="Test Gadget 9000", category="Electronics"))
    await db_session.commit()

    release = asyncio.Event()      # the job stays "running" until the test has looked at it (a fixed sleep raced with a loaded machine)

    async def fake_discover(db, product_id, on_event=None):
        on_event({"type": "searching", "source": "Walmart"})
        await release.wait()
        on_event({"type": "store_found", "store_name": "Walmart", "price": 19.99, "currency": "USD"})
        return {"new_listings": [{"store_name": "Walmart"}], "telemetry": {}}

    monkeypatch.setattr("app.services.cross_store_discovery.auto_discover_competitors_for_product", fake_discover)

    started = await client.post("/api/v1/products/1/jobs", json={"kind": "discover"})
    assert started.status_code == 202 and started.json()["status"] == "running"
    job_id = started.json()["id"]

    again = await client.post("/api/v1/products/1/jobs", json={"kind": "discover"})
    assert again.json()["id"] == job_id                                       # pressing the button twice does not scan twice

    active = (await client.get("/api/v1/products/1/jobs/active")).json()
    assert [j["id"] for j in active["running"]] == [job_id]                   # coming back to the page finds the running job

    release.set()
    await _wait_for(scrape_jobs.JOBS[job_id])
    final = (await client.get(f"/api/v1/jobs/{job_id}")).json()
    kinds = [e["type"] for e in final["events"]]
    assert kinds[0] == "started" and "store_found" in kinds and kinds[-1] == "finished"
    assert final["status"] == "done" and final["result"]["new_listings"][0]["store_name"] == "Walmart"

    later = (await client.get(f"/api/v1/jobs/{job_id}", params={"since": final["last_seq"] - 1})).json()
    assert [e["type"] for e in later["events"]] == ["finished"]               # the cursor returns only what is new
    assert (await client.get("/api/v1/products/1/jobs/active")).json()["latest"]["discover"]["id"] == job_id


@pytest.mark.asyncio
async def test_a_failing_job_reports_its_error_and_an_unknown_product_is_a_404(client, db_session, monkeypatch):
    db_session.add(Product(canonical_name="Another Gadget", category="Electronics"))
    await db_session.commit()

    async def broken(db, product_id, on_event=None):
        raise RuntimeError("store search exploded")

    monkeypatch.setattr("app.services.rescrape.rescrape_product", broken)
    job_id = (await client.post("/api/v1/products/1/jobs", json={"kind": "rescrape"})).json()["id"]
    await _wait_for(scrape_jobs.JOBS[job_id])
    body = (await client.get(f"/api/v1/jobs/{job_id}")).json()
    assert body["status"] == "failed" and "exploded" in body["error"]
    assert (await client.post("/api/v1/products/999/jobs", json={"kind": "rescrape"})).status_code == 404


@pytest.mark.asyncio
async def test_a_job_can_be_cancelled(client, db_session, monkeypatch):
    db_session.add(Product(canonical_name="Slow Gadget", category="Electronics"))
    await db_session.commit()

    async def slow(db, product_id, on_event=None):
        await asyncio.sleep(30)

    monkeypatch.setattr("app.services.cross_store_discovery.auto_discover_competitors_for_product", slow)
    job_id = (await client.post("/api/v1/products/1/jobs", json={"kind": "discover"})).json()["id"]
    assert (await client.delete(f"/api/v1/jobs/{job_id}")).status_code == 200
    await _wait_for(scrape_jobs.JOBS[job_id])
    assert scrape_jobs.JOBS[job_id].status == "cancelled"
