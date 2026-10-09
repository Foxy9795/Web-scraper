"""Phase 2: price corroboration — structured price vs the page's other independent price signals."""
import json

import pytest

from app.models.enums import DataSource
from app.scraper.cascade import ScraperCascade
from app.scraper.corroboration import AGREE, CONFLICT, SINGLE, assess, independent_price_signals
from app.scraper.stores import get_parser_for_url
# fixtures/helpers shared with the price-integrity suite
from tests.test_price_integrity import _listing_state, seeded_listing  # noqa: F401

URL = "https://www.example-shop.com/p/linen-shirt-navy"


def _page(ld_price, meta_price=None, micro_price=None, ld_extra=None):
    offer = {"@type": "Offer", "price": ld_price, "priceCurrency": "USD", "availability": "https://schema.org/InStock"}
    offer.update(ld_extra or {})
    head = f'<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@type": "Product", "name": "Linen Shirt Navy", "offers": offer})}</script>'
    if meta_price is not None:
        head += f'<meta property="og:price:amount" content="{meta_price}">'
    body = f'<span itemprop="price" content="{micro_price}"></span>' if micro_price is not None else ""
    return f"<html><head>{head}</head><body><h1>Linen Shirt Navy</h1>{body}</body></html>"


def test_signals_are_read_from_meta_and_microdata():
    assert independent_price_signals(_page("49.00", meta_price="49.00", micro_price="49.00")) == [49.0, 49.0]
    assert independent_price_signals(_page("49.00")) == []


def test_assessment_agree_single_conflict():
    assert assess(49.0, _page("49.00", meta_price="49.00")) == AGREE
    assert assess(49.0, _page("49.00", meta_price="49.30")) == AGREE          # within 1 %
    assert assess(49.0, _page("49.00")) == SINGLE                              # nothing to compare with
    assert assess(49.0, _page("49.00", meta_price="79.00")) == CONFLICT
    assert assess(None, _page("49.00", meta_price="79.00")) == SINGLE
    # a meta price equal to the explained list price is not a conflict
    assert assess(49.0, _page("49.00", meta_price="79.00"), also_ok=[79.0]) == SINGLE


def test_cascade_marks_a_conflicting_structured_price():
    c = ScraperCascade()
    data, _ = c._extract_product_from_html(_page("49.00", meta_price="89.00"), URL, "example-shop.com", get_parser_for_url(URL), "L1_HTTPX")
    assert data is not None and data.price == 49.0          # the reading is still returned (never invented away) ...
    assert data.price_corroboration == "conflict"           # ... but flagged


def test_cascade_confirms_an_agreeing_price():
    c = ScraperCascade()
    data, _ = c._extract_product_from_html(_page("49.00", meta_price="49.00"), URL, "example-shop.com", get_parser_for_url(URL), "L1_HTTPX")
    assert data.price == 49.0 and data.price_corroboration == "agree"


# ── scheduler: a conflicting reading that CHANGES the price is held until a second reading confirms it ─────────────
async def _check(monkeypatch, product_id, price, corroboration):
    import app.services.scheduler as scheduler
    from app.scraper import polite_scraper
    from app.scraper.base_parser import ScrapedData
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications

    async def fake_slot(_domain):
        return None

    async def fake_scrape(_url):
        d = ScrapedData(title="Sanity Widget 3000", price=price, currency="USD", in_stock=True)
        d.price_corroboration = corroboration
        return d, "L1_HTTPX"

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: {"alert_fired": True})
    await scheduler.check_single_product(product_id)


async def _make_due(listing_id):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as session:
        (await session.get(StoreProduct, listing_id)).last_scraped_at = None
        await session.commit()


@pytest.mark.asyncio
async def test_scheduler_holds_a_conflicting_price_change_then_accepts_a_confirmation(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _check(monkeypatch, product_id, 80.0, "conflict")        # 100 -> 80 but the page's own meta disagrees
    price, error, history = await _listing_state(listing_id)
    assert price == 100.0 and "held" in (error or "") and history[-1] == (80.0, DataSource.FLAGGED_ANOMALY)

    await _make_due(listing_id)
    await _check(monkeypatch, product_id, 80.0, "conflict")        # same reading twice -> real change
    price, error, _ = await _listing_state(listing_id)
    assert price == 80.0 and error is None


@pytest.mark.asyncio
async def test_scheduler_does_not_hold_an_agreeing_or_unchanged_price(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _check(monkeypatch, product_id, 80.0, "agree")
    assert (await _listing_state(listing_id))[0] == 80.0
    await _make_due(listing_id)
    await _check(monkeypatch, product_id, 80.0, "conflict")        # conflict, but the price did not change -> nothing to hold
    price, error, _ = await _listing_state(listing_id)
    assert price == 80.0 and error is None


@pytest.mark.asyncio
async def test_scheduler_rechecks_a_listing_scraped_before_sqlite_returns_naive_datetimes(seeded_listing, monkeypatch):  # noqa: F811
    """Regression: `now(utc) - listing.last_scraped_at` raised TypeError (naive vs aware) for every listing that had
    been scraped before, and the scheduler's broad except hid it, so such listings were never re-scraped."""
    from datetime import datetime, timedelta, timezone
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct

    product_id, listing_id = seeded_listing
    async with AsyncSessionLocal() as session:
        (await session.get(StoreProduct, listing_id)).last_scraped_at = datetime.now(timezone.utc) - timedelta(days=2)
        await session.commit()
    await _check(monkeypatch, product_id, 95.0, "single")
    assert (await _listing_state(listing_id))[0] == 95.0


@pytest.mark.asyncio
async def test_scheduler_persists_price_provenance(seeded_listing, monkeypatch):  # noqa: F811
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct

    product_id, listing_id = seeded_listing
    await _check(monkeypatch, product_id, 90.0, "agree")
    async with AsyncSessionLocal() as session:
        row = await session.get(StoreProduct, listing_id)
        assert row.price_corroboration == "agree"
        assert row.price_source is None or isinstance(row.price_source, str)


@pytest.mark.asyncio
async def test_existing_sqlite_databases_get_the_new_columns(tmp_path, monkeypatch):
    """init_database must ALTER an old store_products table (via the Alembic migrations in backend/migrations)."""
    import sqlite3
    from sqlalchemy.ext.asyncio import create_async_engine
    import app.main as main_module

    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE store_products (id INTEGER PRIMARY KEY, product_id INTEGER, store_id INTEGER, url TEXT)")
    con.commit(); con.close()

    eng = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    monkeypatch.setattr(main_module, "engine", eng)
    try:
        await main_module.init_database()
    except Exception:
        pass  # later seeding steps may need other tables; only the column migration matters here
    await eng.dispose()
    cols = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(store_products)")}
    assert {"discount_percent", "price_source", "price_corroboration"} <= cols
