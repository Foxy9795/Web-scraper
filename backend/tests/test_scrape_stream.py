"""POST /products/scrape/stream: real progress events, one terminal event, nothing leaks between scrapes."""
import json
from types import SimpleNamespace

import pytest

from app.api import products as products_api
from app.scraper.progress import SCRAPE_PROGRESS, report
from app.services.product_ingestion import ProductIngestionService


class _FakeSession:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *exc):
        return False


def _patch(monkeypatch, fake_ingest):
    monkeypatch.setattr(products_api, "async_session_factory", lambda: _FakeSession())
    monkeypatch.setattr(ProductIngestionService, "ingest_url", classmethod(lambda cls, db, url: fake_ingest(url)))


async def _events(client, url, headers=None):
    out = []
    async with client.stream("POST", "/api/v1/products/scrape/stream", json={"url": url}, headers=headers or {}) as response:
        assert response.status_code == 200 and response.headers["content-type"].startswith("text/event-stream")
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                out.append(json.loads(line[6:]))
    return out


@pytest.mark.asyncio
async def test_stages_come_from_real_steps_then_one_done(client, monkeypatch):
    async def fake(url):
        report("fetching", "Fetching the page")
        report("reading", "Reading the price and title from the page")
        report("saving", "Saving the first reading")
        return SimpleNamespace(id=7, title="Trail Shoe", image_url="https://img/x.jpg"), SimpleNamespace(id=9, current_price=129.0, currency="INR", in_stock=True), "L2_CURL_CFFI"

    _patch(monkeypatch, fake)
    events = await _events(client, "https://shop.example.in/products/trail-shoe")
    assert [e["event"] for e in events] == ["stage", "stage", "stage", "stage", "done"]
    assert [e["stage"] for e in events[:-1]] == ["started", "fetching", "reading", "saving"]
    done = events[-1]
    assert (done["product_id"], done["title"], done["price"], done["currency"], done["layer_used"]) == (7, "Trail Shoe", 129.0, "INR", "L2_CURL_CFFI")
    assert all("elapsed_ms" in e for e in events)


@pytest.mark.asyncio
async def test_an_unreadable_page_ends_with_one_honest_error(client, monkeypatch):
    async def fake(url):
        report("fetching", "Fetching the page")
        raise ValueError("Scraper was blocked or unable to extract authentic price/title from shop.example.in.")

    _patch(monkeypatch, fake)
    events = await _events(client, "https://shop.example.in/help")
    assert events[-1]["event"] == "error" and events[-1]["status"] == 422
    assert "Nothing was saved" in events[-1]["message"] and "will not guess a price" in events[-1]["message"]
    assert [e["event"] for e in events].count("error") == 1 and "done" not in [e["event"] for e in events]


@pytest.mark.asyncio
async def test_unexpected_failure_is_reported_without_leaking_details(client, monkeypatch):
    async def fake(url):
        raise RuntimeError("secret internal detail: /home/user/db.sqlite")

    _patch(monkeypatch, fake)
    events = await _events(client, "https://shop.example.in/p")
    assert events[-1]["event"] == "error" and events[-1]["status"] == 500
    assert "secret" not in events[-1]["message"] and "db.sqlite" not in events[-1]["message"]


@pytest.mark.asyncio
async def test_bad_protocol_is_refused_before_streaming(client):
    response = await client.post("/api/v1/products/scrape/stream", json={"url": "ftp://shop.example.in/p"})
    assert response.status_code in (400, 422)


def test_report_is_silent_without_a_listener_and_never_raises():
    assert SCRAPE_PROGRESS.get() is None
    report("x", "nothing is listening")                                   # no listener: no effect, no error

    def broken(stage, label):
        raise RuntimeError("cosmetic failure")

    token = SCRAPE_PROGRESS.set(broken)
    try:
        report("x", "a listener that raises must not break the scrape")
    finally:
        SCRAPE_PROGRESS.reset(token)
