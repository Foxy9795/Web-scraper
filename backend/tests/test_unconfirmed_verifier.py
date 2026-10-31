"""The headless verifier reads one unconfirmed product page per pass, with the owner's pacing rules. Everything offline: the browser read, the extraction and
the persistence are faked, and the state file lives in a temp directory. No store is contacted."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.scraper import browser_tools, memory_guard
from app.services import unconfirmed_verifier as verifier

PRICE_PAGE = "<html>PRICE</html>"
CHALLENGE_PAGE = "<html>CHALLENGE</html>"
NO_PRICE_PAGE = "<html>a page that states no amount</html>"
T0 = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)


async def _listing(db, n, host=None, last_scraped_at=None, price_source="SEARCH_CARD", scrape_error=None):
    host = host or f"shop{n}.example.com"
    store = (await db.execute(select(Store).where(Store.domain == host))).scalars().first()
    if store is None:
        store = Store(name=f"Store {n}", domain=host, slug=f"store-{n}")
        db.add(store)
    product = Product(title=f"Product {n}", canonical_slug=f"product-{n}")
    db.add(product)
    await db.flush()
    listing = StoreProduct(product_id=product.id, store_id=store.id, url=f"https://{host}/p/item-{n}", current_price=10.0,
                           price_source=price_source, last_scraped_at=last_scraped_at, scrape_error=scrape_error)
    db.add(listing)
    await db.commit()
    return listing


@pytest.fixture
def world(monkeypatch, tmp_path):
    """Browser, extraction, persistence and guards are fakes; `pages` maps a URL to the HTML the fake browser returns."""
    monkeypatch.setattr(verifier, "_state_path", lambda: str(tmp_path / "unconfirmed_verifier.json"))
    monkeypatch.setattr(settings, "ENABLE_BROWSER_FALLBACK", True)
    monkeypatch.setattr(settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(memory_guard, "low_memory", lambda: False)
    monkeypatch.setattr(memory_guard, "cpu_busy", lambda *a, **k: False)
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, *a, **k: ["fake_tool"])
    monkeypatch.setattr(verifier, "is_challenge_page", lambda html, status=200, headers=None: html == CHALLENGE_PAGE)

    pages, fetched = {}, []

    async def fake_fetch(name, url, proxy, is_challenge, timeout=100.0):
        fetched.append(url)
        html = pages.get(url, "")
        if html == "RAISE":
            raise TimeoutError("browser timed out")
        return browser_tools.ToolResult(html=html, final_url=url, status=200)

    monkeypatch.setattr(browser_tools, "fetch", fake_fetch)

    class FakeCascade:
        def extract_from_rendered_html(self, html, url):
            if "PRICE" in html:
                return SimpleNamespace(price=10.0, title="Product"), "BROWSER_EXTENSION"
            return None, "FAILED"

    monkeypatch.setattr(verifier, "ScraperCascade", FakeCascade)

    persisted = []

    async def fake_persist(cls, db, url, domain, data, layer):
        listing = (await db.execute(select(StoreProduct).where(StoreProduct.url == url))).scalar_one()
        listing.price_source = "PAGE_DOM"
        listing.scrape_error = None
        await db.commit()
        persisted.append((url, layer))
        return None, listing, layer

    monkeypatch.setattr(verifier.ProductIngestionService, "persist_scraped", classmethod(fake_persist))
    return SimpleNamespace(pages=pages, fetched=fetched, persisted=persisted)


@pytest.mark.asyncio
async def test_one_listing_per_pass_oldest_reading_first(db_session, world):
    await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    await _listing(db_session, 2, last_scraped_at=None)              # never read: first of all
    world.pages.update({"https://shop1.example.com/p/item-1": NO_PRICE_PAGE, "https://shop2.example.com/p/item-2": NO_PRICE_PAGE})
    assert await verifier.run_once(db_session, now=T0) == "failed"
    assert world.fetched == ["https://shop2.example.com/p/item-2"]   # exactly one page read


@pytest.mark.asyncio
async def test_same_host_waits_thirty_minutes(db_session, world):
    await _listing(db_session, 1, host="same.example.com", last_scraped_at=T0 - timedelta(days=2))
    await _listing(db_session, 2, host="same.example.com", last_scraped_at=T0 - timedelta(days=1))
    world.pages["https://same.example.com/p/item-1"] = NO_PRICE_PAGE
    world.pages["https://same.example.com/p/item-2"] = NO_PRICE_PAGE
    await verifier.run_once(db_session, now=T0)
    assert await verifier.run_once(db_session, now=T0 + timedelta(minutes=10)) == "none_due"   # same host, too soon
    assert len(world.fetched) == 1
    assert await verifier.run_once(db_session, now=T0 + timedelta(minutes=31)) == "failed"    # second listing now allowed
    assert len(world.fetched) == 2


@pytest.mark.asyncio
async def test_twelve_hour_retry_gate_and_two_retries_at_most(db_session, world):
    await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    world.pages["https://shop1.example.com/p/item-1"] = "RAISE"
    await verifier.run_once(db_session, now=T0)
    assert await verifier.run_once(db_session, now=T0 + timedelta(hours=11)) == "none_due"
    assert await verifier.run_once(db_session, now=T0 + timedelta(hours=12, minutes=1)) == "failed"
    assert await verifier.run_once(db_session, now=T0 + timedelta(hours=24, minutes=2)) == "failed"
    # three failures in total (the first read plus two retries): no fourth attempt, however long we wait
    assert await verifier.run_once(db_session, now=T0 + timedelta(days=10)) == "none_due"
    assert len(world.fetched) == 3
    listing = (await db_session.execute(select(StoreProduct))).scalars().one()
    assert "could not load the page" in listing.scrape_error


@pytest.mark.asyncio
async def test_success_confirms_and_leaves_no_unverified_source(db_session, world):
    listing = await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    world.pages["https://shop1.example.com/p/item-1"] = PRICE_PAGE
    assert await verifier.run_once(db_session, now=T0) == "confirmed"
    await db_session.refresh(listing)
    assert listing.price_source == "PAGE_DOM" and listing.scrape_error is None
    assert world.persisted == [("https://shop1.example.com/p/item-1", "VERIFIER_FAKE_TOOL")]
    state = verifier._load()
    assert state["listings"][str(listing.id)]["status"] == "confirmed"


@pytest.mark.asyncio
async def test_challenge_page_is_left_for_the_owner_for_seven_days(db_session, world):
    listing = await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    world.pages["https://shop1.example.com/p/item-1"] = CHALLENGE_PAGE
    assert await verifier.run_once(db_session, now=T0) == "left_for_browser"
    await db_session.refresh(listing)
    assert listing.scrape_error == verifier.WALL_NOTE
    assert await verifier.run_once(db_session, now=T0 + timedelta(days=6)) == "none_due"
    assert len(world.fetched) == 1                                    # no retry inside the hold
    # after the hold it may be read again (the 12 h gate has long passed); the wall does not count as a failure
    assert await verifier.run_once(db_session, now=T0 + timedelta(days=7, minutes=1)) == "left_for_browser"
    assert len(world.fetched) == 2
    assert verifier._load()["listings"][str(listing.id)].get("failures", 0) == 0


@pytest.mark.asyncio
async def test_low_memory_or_busy_cpu_runs_nothing(db_session, world, monkeypatch):
    await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    monkeypatch.setattr(memory_guard, "low_memory", lambda: True)
    assert await verifier.run_once(db_session, now=T0) == "skipped:low_memory"
    monkeypatch.setattr(memory_guard, "low_memory", lambda: False)
    monkeypatch.setattr(memory_guard, "cpu_busy", lambda *a, **k: True)
    assert await verifier.run_once(db_session, now=T0) == "skipped:cpu_busy"
    assert world.fetched == []
    assert verifier._load()["listings"] == {}                          # nothing recorded either


@pytest.mark.asyncio
async def test_nothing_runs_when_the_browser_tier_is_disabled(db_session, world, monkeypatch):
    await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    monkeypatch.setattr(settings, "ENABLE_BROWSER_TOOLS", False)
    assert await verifier.run_once(db_session, now=T0) == "skipped:browser_tier_off"
    monkeypatch.setattr(settings, "ENABLE_BROWSER_TOOLS", True)
    monkeypatch.setattr(settings, "ENABLE_BROWSER_FALLBACK", False)
    assert await verifier.run_once(db_session, now=T0) == "skipped:browser_tier_off"
    assert world.fetched == []


@pytest.mark.asyncio
async def test_nothing_runs_when_no_browser_exists(db_session, world, monkeypatch):
    await _listing(db_session, 1, last_scraped_at=T0 - timedelta(days=2))
    monkeypatch.setattr(browser_tools, "ordered", lambda domain, *a, **k: [])
    assert await verifier.run_once(db_session, now=T0) == "skipped:no_browser"
    assert world.fetched == []


@pytest.mark.asyncio
async def test_status_endpoint_counts(client, db_session, auth_headers, world):
    now = datetime.now(timezone.utc)
    await _listing(db_session, 1, last_scraped_at=now - timedelta(days=5))     # reads and confirms
    await _listing(db_session, 2, last_scraped_at=now - timedelta(days=4))     # challenge page: held
    await _listing(db_session, 3, last_scraped_at=now - timedelta(days=3))     # not touched yet
    await _listing(db_session, 4, last_scraped_at=now - timedelta(days=2), price_source="PAGE_DOM")   # verified: not unconfirmed
    world.pages["https://shop1.example.com/p/item-1"] = PRICE_PAGE
    world.pages["https://shop2.example.com/p/item-2"] = CHALLENGE_PAGE
    assert await verifier.run_once(db_session) == "confirmed"
    assert await verifier.run_once(db_session) == "left_for_browser"

    resp = await client.get("/api/v1/extension/verifier-status", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # listing 1 is confirmed (out of the queue), listing 2 is held for 7 days, listing 3 has not been touched, listing 4 is already verified
    assert body == {"waiting": 1, "tried": 2, "confirmed": 1, "left_for_browser": 1, "next_run_at": None}


def test_the_job_is_registered_every_two_minutes_without_overlap():
    assert verifier.INTERVAL_SECONDS == 120
    assert verifier.JOB_ID == "unconfirmed_verifier"


@pytest.mark.asyncio
async def test_pick_due_uses_oldest_then_skips_held_and_busy_hosts():
    now = T0
    cands = [
        verifier.Candidate(1, "https://a.example.com/p/1", now - timedelta(days=1)),
        verifier.Candidate(2, "https://b.example.com/p/2", None),
    ]
    state = {"listings": {"2": {"status": "left_for_browser", "until": (now + timedelta(days=1)).isoformat()}}, "hosts": {}}
    assert verifier.pick_due(cands, state, now).listing_id == 1
    state["hosts"]["a.example.com"] = now.isoformat()
    assert verifier.pick_due(cands, state, now) is None
