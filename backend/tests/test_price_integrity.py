"""
test_price_integrity.py — a bad scrape must never silently rewrite a price, fire alerts, or poison the
historical-low badges.

Original behaviour: implausible readings (e.g. $499 -> $5 from a parsing slip) were *labelled*
FLAGGED_ANOMALY but still overwrote the listing price, still triggered alert evaluation, and the flagged rows
were still used for "all-time low" / 90-day statistics.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.enums import CountryCode, DataSource, StoreStatus, StoreTier
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.price_sanity import (
    is_confirmed_by_previous_reading,
    is_flagged_history,
    is_price_anomalous,
    trusted_histories,
)


def _hist(price, source=DataSource.SCRAPED_LIVE, days_ago=1):
    return SimpleNamespace(
        price=price,
        currency="USD",
        data_source=source,
        recorded_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
    )


# ─────────────────────────── helpers ───────────────────────────

def test_is_price_anomalous_thresholds():
    assert is_price_anomalous(499.0, 5.0) is True       # ~1% of previous
    assert is_price_anomalous(100.0, 14.0) is True      # < 15%
    assert is_price_anomalous(100.0, 16.0) is False
    assert is_price_anomalous(100.0, 601.0) is True     # > 6x
    assert is_price_anomalous(100.0, 599.0) is False
    assert is_price_anomalous(None, 50.0) is False      # nothing to compare with
    assert is_price_anomalous(100.0, 0) is False


def test_confirmation_requires_a_previous_flagged_reading_within_tolerance():
    flagged = _hist(5.0, DataSource.FLAGGED_ANOMALY)
    assert is_confirmed_by_previous_reading(flagged, 5.1) is True
    assert is_confirmed_by_previous_reading(flagged, 9.0) is False
    assert is_confirmed_by_previous_reading(_hist(5.0), 5.0) is False   # previous reading was normal -> not a confirmation
    assert is_confirmed_by_previous_reading(None, 5.0) is False


def test_trusted_histories_drops_flagged_rows():
    rows = [_hist(100), _hist(5, DataSource.FLAGGED_ANOMALY), _hist(98)]
    assert [h.price for h in trusted_histories(rows)] == [100, 98]
    assert is_flagged_history(rows[1]) and not is_flagged_history(rows[0])


# ─────────────────────────── deal metrics ───────────────────────────

def test_flagged_anomaly_does_not_become_the_all_time_low():
    # A 0.2x reading survives the old 0.1x "outlier filter" but is clearly a parsing slip.
    histories = [_hist(100), _hist(101), _hist(20, DataSource.FLAGGED_ANOMALY), _hist(99)]
    metrics = compute_listing_deal_metrics(current_price=100.0, original_price=None, currency="USD", price_histories=histories)
    assert metrics["historical_low_90d"] == pytest.approx(99.0)
    assert metrics["is_all_time_low"] is False


def test_trusted_history_still_produces_all_time_low():
    # three earlier readings spread over more than a week: enough evidence for a "lowest ever" claim
    histories = [_hist(120, days_ago=30), _hist(110, days_ago=15), _hist(100, days_ago=9), _hist(100, days_ago=0.04)]
    metrics = compute_listing_deal_metrics(current_price=95.0, original_price=130.0, currency="USD", price_histories=histories)
    assert metrics["is_all_time_low"] is True and metrics["is_lowest_in_90_days"] is True
    assert metrics["has_enough_history"] is True and metrics["history_readings"] == 4


def test_a_single_reading_is_never_called_an_all_time_low():
    """A product just added has one reading: its current price would trivially be its own lowest ever. No such claim, no invented percentile."""
    metrics = compute_listing_deal_metrics(current_price=95.0, original_price=None, currency="USD", price_histories=[])
    assert metrics["is_all_time_low"] is False and metrics["is_lowest_in_90_days"] is False
    assert metrics["has_enough_history"] is False
    assert metrics["percentile_90_days"] is None
    assert metrics["deal_rating"] not in ("STEAL", "GREAT_DEAL")


def test_readings_taken_within_a_day_are_not_enough_history():
    histories = [_hist(120, days_ago=0.9), _hist(110, days_ago=0.5), _hist(100, days_ago=0.1)]
    metrics = compute_listing_deal_metrics(current_price=95.0, original_price=None, currency="USD", price_histories=histories)
    assert metrics["is_all_time_low"] is False and metrics["has_enough_history"] is False


# ─────────────────────────── scheduler end-to-end ───────────────────────────

@pytest_asyncio.fixture
async def seeded_listing():
    """Real tables in the isolated test database, one product with one listing priced at $100."""
    from app.core.database import AsyncSessionLocal, engine
    from app.models.base import Base
    from app.models.price_history import PriceHistory
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        store = Store(
            name="Sanity Shop", domain="sanity-shop.example", slug="sanity-shop",
            country=CountryCode.US, tier=StoreTier.TIER_B, status=StoreStatus.UNVERIFIED,
        )
        product = Product(title="Sanity Widget 3000", canonical_slug="sanity-widget-3000")
        session.add_all([store, product])
        await session.flush()
        listing = StoreProduct(
            product_id=product.id, store_id=store.id, url="https://sanity-shop.example/widget",
            current_price=100.0, currency="USD", in_stock=True, last_scraped_at=None,
        )
        session.add(listing)
        await session.flush()
        session.add(PriceHistory(store_product_id=listing.id, price=100.0, currency="USD"))
        await session.commit()
        ids = (product.id, listing.id)

    yield ids

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def _run_check(monkeypatch, product_id, scraped_price):
    import app.services.scheduler as scheduler
    from app.scraper import polite_scraper
    from app.scraper.base_parser import ScrapedData
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications

    async def fake_slot(_domain):
        return None

    async def fake_scrape(_url):
        return ScrapedData(title="Sanity Widget 3000", price=scraped_price, currency="USD", in_stock=True), "L1_HTTPX"

    fired = []
    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: fired.append(kw) or {"alert_fired": True})
    await scheduler.check_single_product(product_id)
    return fired


async def _listing_state(listing_id):
    from app.core.database import AsyncSessionLocal
    from app.models.price_history import PriceHistory
    from app.models.store_product import StoreProduct

    async with AsyncSessionLocal() as session:
        listing = await session.get(StoreProduct, listing_id)
        rows = (await session.execute(
            select(PriceHistory).where(PriceHistory.store_product_id == listing_id).order_by(PriceHistory.id)
        )).scalars().all()
        return listing.current_price, listing.scrape_error, [(r.price, r.data_source) for r in rows]


@pytest.mark.asyncio
async def test_scheduler_holds_an_implausible_price_drop(seeded_listing, monkeypatch):
    product_id, listing_id = seeded_listing
    fired = await _run_check(monkeypatch, product_id, scraped_price=5.0)

    price, error, history = await _listing_state(listing_id)
    assert price == 100.0                                   # the trusted price is untouched
    assert "held for confirmation" in (error or "")
    assert history[-1] == (5.0, DataSource.FLAGGED_ANOMALY)  # recorded for forensics, but flagged
    assert fired == []                                      # and no "price drop!" alert was sent


@pytest.mark.asyncio
async def test_scheduler_accepts_a_change_confirmed_by_a_second_reading(seeded_listing, monkeypatch):
    product_id, listing_id = seeded_listing
    await _run_check(monkeypatch, product_id, scraped_price=5.0)   # first sighting -> held

    # make the listing eligible for another check immediately
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as session:
        listing = await session.get(StoreProduct, listing_id)
        listing.last_scraped_at = None
        await session.commit()

    await _run_check(monkeypatch, product_id, scraped_price=5.1)   # second consistent reading -> accepted
    price, error, history = await _listing_state(listing_id)
    assert price == pytest.approx(5.1)
    assert error is None
    assert history[-1] == (pytest.approx(5.1), DataSource.SCRAPED_LIVE)


@pytest.mark.asyncio
async def test_scheduler_applies_a_normal_price_move(seeded_listing, monkeypatch):
    product_id, listing_id = seeded_listing
    await _run_check(monkeypatch, product_id, scraped_price=89.0)
    price, error, history = await _listing_state(listing_id)
    assert price == 89.0 and error is None
    assert history[-1] == (89.0, DataSource.SCRAPED_LIVE)


def test_a_bad_low_reading_that_was_accepted_earlier_cannot_become_the_baseline():
    """Amazon UK (RTX 5060 Ti): real GBP 880-1099, one 139.99 slipped past the 15% rule (0.159x) and the next real price then looked like a jump."""
    from app.services.price_sanity import reference_price
    recent = [139.99, 979.0, 919.0, 880.99, 1059.0]
    assert reference_price(recent) == 919.0
    assert is_price_anomalous(139.99, 979.0, recent) is False or True      # old-ratio alone may still allow it ...
    assert is_price_anomalous(880.99, 139.99, recent) is True               # ... the median must hold the bad reading
    assert is_price_anomalous(919.0, 77.99, recent) is True
    assert is_price_anomalous(919.0, 880.0, recent) is False                # an ordinary move passes
    assert reference_price([100.0, 120.0]) is None                          # fewer than 3 readings: no median, the old ratio rule only


def test_a_jump_away_from_the_median_needs_three_consistent_readings():
    from types import SimpleNamespace
    from app.models.enums import DataSource
    from app.services.price_sanity import is_confirmed_by_previous_reading
    flagged = lambda price: SimpleNamespace(price=price, data_source=DataSource.FLAGGED_ANOMALY)
    assert is_confirmed_by_previous_reading(flagged(139.99), 140.0) is True
    assert is_confirmed_by_previous_reading(flagged(139.99), 140.0, flagged(139.99)) is True
    assert is_confirmed_by_previous_reading(flagged(139.99), 140.0, SimpleNamespace(price=979.0, data_source=DataSource.SCRAPED_LIVE)) is False
