"""Alert gates in the scheduler (second advisor review, 2026-11-01): a sold-out page, a currency change and an unchanged price must not fire price alerts; overlapping checks run one at a time."""
import asyncio

import pytest

from app.scraper.base_parser import ScrapedData
from tests.test_price_integrity import seeded_listing  # noqa: F401  (a product with one listing at $100)


async def _add_alert(product_id: int, target: float):
    from app.core.database import AsyncSessionLocal
    from app.models.alert import PriceAlert
    from app.models.user import User
    async with AsyncSessionLocal() as session:
        user = User(email="alert-gate@example.com", hashed_password="x", full_name="Gate")
        session.add(user)
        await session.flush()
        alert = PriceAlert(user_id=user.id, product_id=product_id, target_price=target, currency="USD")
        session.add(alert)
        await session.commit()
        return alert.id


async def _alert_fired(alert_id: int) -> bool:
    from app.core.database import AsyncSessionLocal
    from app.models.alert import PriceAlert
    async with AsyncSessionLocal() as session:
        return (await session.get(PriceAlert, alert_id)).last_triggered_at is not None


async def _run(monkeypatch, product_id, scraped, toasts):
    import app.services.scheduler as scheduler
    from app.scraper import polite_scraper
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications

    async def fake_slot(_domain):
        return None

    async def fake_scrape(_url):
        return scraped, "L1_HTTPX"

    async def no_mail(*_a, **_k):
        return None

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: toasts.append(kw) or {"alert_fired": True})
    monkeypatch.setattr(notifications, "trigger_restock_alert", lambda **kw: None)
    from app.services.email import email_service
    monkeypatch.setattr(email_service, "send_price_alert", no_mail, raising=False)
    await scheduler.check_single_product(product_id)


async def _set_last_scraped_none(listing_id):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as session:
        row = await session.get(StoreProduct, listing_id)
        row.last_scraped_at = None
        await session.commit()


@pytest.mark.asyncio
async def test_a_sold_out_page_does_not_fire_a_price_alert_at_the_old_price(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    alert_id = await _add_alert(product_id, target=150.0)            # the listing's $100 is already below the target
    toasts = []
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", in_stock=False, currency="USD"), toasts)     # sold out: no price stated
    assert toasts == [] and not await _alert_fired(alert_id)


@pytest.mark.asyncio
async def test_a_price_below_target_alerts_once_not_on_every_refresh(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    alert_id = await _add_alert(product_id, target=150.0)
    toasts = []
    page = lambda: ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD", in_stock=True, in_stock_known=True)  # noqa: E731
    await _run(monkeypatch, product_id, page(), toasts)
    assert len(toasts) == 1 and await _alert_fired(alert_id)         # the alert's first evaluation fires
    await _set_last_scraped_none(listing_id)
    from app.core.database import AsyncSessionLocal
    from app.models.alert import PriceAlert
    async with AsyncSessionLocal() as session:                       # the cooldown has passed; the price is unchanged and still below the target
        row = await session.get(PriceAlert, alert_id)
        row.last_triggered_at = row.last_triggered_at.replace(year=row.last_triggered_at.year - 1)
        await session.commit()
    await _run(monkeypatch, product_id, page(), toasts)
    assert len(toasts) == 1                                          # no second toast: the price did not cross the target again


@pytest.mark.asyncio
async def test_a_currency_change_is_a_new_baseline_not_a_drop(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    alert_id = await _add_alert(product_id, target=50.0)
    toasts = []
    # the same product re-read in another currency: 100 USD -> 8,300 INR is not a price rise, and 100 USD -> 5 EUR-like numbers are not a 95% drop
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", price=5.0, currency="EUR", in_stock=True, in_stock_known=True), toasts)
    assert toasts == [] and not await _alert_fired(alert_id)


@pytest.mark.asyncio
async def test_overlapping_checks_of_one_product_run_one_at_a_time(monkeypatch):
    import app.services.scheduler as scheduler
    running, peak, calls = 0, 0, []

    async def slow(product_id):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        calls.append(product_id)
        await asyncio.sleep(0.05)
        running -= 1

    monkeypatch.setattr(scheduler, "_check_single_product_unlocked", slow)
    scheduler._PRODUCT_LOCKS.clear()
    await asyncio.gather(scheduler.check_single_product(7), scheduler.check_single_product(7), scheduler.check_single_product(8))
    assert peak <= 2 and calls.count(7) == 1 and calls.count(8) == 1     # the second call for product 7 was skipped while the first ran


@pytest.mark.asyncio
async def test_a_failing_alert_step_does_not_erase_the_reading(seeded_listing, monkeypatch):  # noqa: F811
    """Critic round 5 (2026-11-01): an exception in the alert step left the scheduler's reading uncommitted, so that product's price never updated."""
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    from app.services import alert_dispatch
    product_id, listing_id = seeded_listing
    await _add_alert(product_id, target=150.0)

    async def boom(*_a, **_k):
        raise RuntimeError("mail server down")

    monkeypatch.setattr(alert_dispatch, "evaluate_alerts", boom)
    await _run(monkeypatch, product_id, ScrapedData(title="Sanity Widget 3000", price=95.0, currency="USD", in_stock=True, in_stock_known=True), [])
    async with AsyncSessionLocal() as session:
        assert (await session.get(StoreProduct, listing_id)).current_price == 95.0         # the reading stands


@pytest.mark.asyncio
async def test_a_recross_inside_the_cooldown_fires_when_the_cooldown_ends(seeded_listing, monkeypatch):  # noqa: F811
    from datetime import datetime, timedelta, timezone

    from app.core.database import AsyncSessionLocal
    from app.models.alert import PriceAlert
    from app.models.price_history import PriceHistory
    product_id, listing_id = seeded_listing
    alert_id = await _add_alert(product_id, target=105.0)
    toasts = []
    page = lambda price: ScrapedData(title="Sanity Widget 3000", price=price, currency="USD", in_stock=True, in_stock_known=True)  # noqa: E731
    await _run(monkeypatch, product_id, page(100.0), toasts)
    assert len(toasts) == 1                                    # 100 is below the target of 105: the first evaluation fires
    async with AsyncSessionLocal() as session:                 # the price went up to 110 and came back to 102 while the cooldown was running; the cooldown has now ended
        row = await session.get(PriceAlert, alert_id)
        row.last_triggered_at = datetime.now(timezone.utc) - timedelta(hours=10)
        session.add(PriceHistory(store_product_id=listing_id, price=110.0, currency="USD", recorded_at=datetime.now(timezone.utc) - timedelta(hours=5)))
        await session.commit()
    await _set_last_scraped_none(listing_id)
    await _run(monkeypatch, product_id, page(102.0), toasts)
    assert len(toasts) == 2                                    # the re-cross is a new crossing: it fires now
