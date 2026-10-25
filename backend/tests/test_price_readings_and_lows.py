from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_engine_from_config, create_async_engine

from app.api.intelligence import summarize_history
from app.models.base import Base
from app.models.price_history import PriceHistory
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.price_readings import needs_new_row, record_price_reading

NOW = datetime.now(timezone.utc)


def h(price, days_ago, confirmed_days_ago=None, count=0):
    return SimpleNamespace(
        price=price, currency="USD", recorded_at=NOW - timedelta(days=days_ago), data_source="scraped_live", scrape_layer="L1",
        confirmed_until=(NOW - timedelta(days=confirmed_days_ago)) if confirmed_days_ago is not None else None, confirm_count=count,
    )


def test_needs_new_row_rules():
    last = PriceHistory(store_product_id=1, price=10.0, currency="USD", recorded_at=NOW - timedelta(hours=2))
    assert needs_new_row(None, 10, "USD", False, NOW)
    assert not needs_new_row(last, 10.0, "USD", False, NOW)
    assert needs_new_row(last, 9.5, "USD", False, NOW)
    assert needs_new_row(last, 10.0, "EUR", False, NOW)
    assert needs_new_row(last, 10.0, "USD", True, NOW)
    last.recorded_at = NOW - timedelta(hours=25)
    assert needs_new_row(last, 10.0, "USD", False, NOW)


@pytest.mark.asyncio
async def test_record_price_reading_extends_last_row(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'t.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine) as db:
        from app.models.store import Store
        from app.models.product import Product
        from app.models.store_product import StoreProduct
        store = Store(name="S", domain="s.example", slug="s")
        prod = Product(title="P")
        db.add_all([store, prod]); await db.flush()
        sp = StoreProduct(product_id=prod.id, store_id=store.id, url="https://s.example/p", current_price=10.0, currency="USD")
        db.add(sp); await db.flush()
        await record_price_reading(db, sp.id, 10.0, "USD", now=NOW - timedelta(hours=3)); await db.flush()
        await record_price_reading(db, sp.id, 10.0, "USD", now=NOW - timedelta(hours=2)); await db.flush()
        await record_price_reading(db, sp.id, 10.0, "USD", now=NOW - timedelta(hours=1)); await db.flush()
        rows = (await db.execute(select(PriceHistory))).scalars().all()
        assert len(rows) == 1 and rows[0].confirm_count == 2
        await record_price_reading(db, sp.id, 9.0, "USD", now=NOW); await db.flush()
        assert len((await db.execute(select(PriceHistory))).scalars().all()) == 2
    await engine.dispose()


def test_flat_history_is_never_a_low():
    hist = [h(100, d) for d in (30, 20, 10, 5, 0.1)]
    m = compute_listing_deal_metrics(100, None, "USD", hist)
    assert m["is_lowest_in_90_days"] is False and m["is_all_time_low"] is False


def test_real_low_after_movement_and_fresh_reading():
    hist = [h(120, 40), h(110, 20), h(105, 10), h(100, 0.2)]
    m = compute_listing_deal_metrics(100, None, "USD", hist)
    assert m["is_lowest_in_90_days"] is True and m["is_all_time_low"] is True


def test_stale_current_reading_is_not_a_low():
    hist = [h(120, 40), h(110, 20), h(105, 10), h(100, 5)]
    m = compute_listing_deal_metrics(100, None, "USD", hist)
    assert m["is_lowest_in_90_days"] is False


def test_confirmation_keeps_reading_fresh():
    hist = [h(120, 40), h(110, 20), h(105, 10), h(100, 5, confirmed_days_ago=0.1, count=30)]
    assert compute_listing_deal_metrics(100, None, "USD", hist)["is_lowest_in_90_days"] is True


def test_history_summary_label():
    s = summarize_history([h(120, 20), h(110, 10, confirmed_days_ago=0, count=4)])
    assert s["price_changes"] == 1 and s["checks"] == 6 and s["span_days"] == 20.0
    assert s["label"] == "1 price change, checked 6 times over 20 days"
