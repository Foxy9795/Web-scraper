"""Phase 2: adaptive scrape cadence (services/scrape_cadence.py) and the due-listing dispatcher."""
from datetime import datetime, timedelta, timezone

import pytest

from app.services.scrape_cadence import (
    CEILING_SECONDS, FLOOR_SECONDS, classify_volatility, consecutive_failures, count_price_changes, due, near_alert_target,
    required_interval_seconds, tier_base_seconds,
)
from tests.test_price_integrity import seeded_listing  # noqa: F401

NOW = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)
NO_JITTER = lambda: 0.5  # noqa: E731  (0.9 + 0.2*0.5 = 1.0)


def _hist(*pairs):  # (days_ago, price)
    return [(NOW - timedelta(days=d), p) for d, p in pairs]


def _iv(**kw):
    kw.setdefault("tier", "tier_b")
    kw.setdefault("history", [])
    return required_interval_seconds(now=NOW, rng=NO_JITTER, **kw)


def test_tier_bases():
    assert tier_base_seconds("tier_a") == 3600 and tier_base_seconds("TIER_C") == 86400 and tier_base_seconds("tier_b") == 21600
    assert tier_base_seconds(None) == 21600 and tier_base_seconds("weird") == 21600


def test_price_change_counting_ignores_noise_and_old_moves():
    h = _hist((20, 100.0), (10, 100.0), (8, 90.0), (5, 90.0), (3, 80.0), (1, 80.0))
    assert count_price_changes(h, NOW - timedelta(days=14)) == 2
    assert count_price_changes(h, NOW - timedelta(days=4)) == 1
    assert count_price_changes(_hist((3, 100.0), (2, 100.2), (1, 100.0)), NOW - timedelta(days=14)) == 0   # 0.2 % wobble (< 0.5 %) is not a change


def test_volatility_classes():
    assert classify_volatility(_hist((10, 100.0), (8, 90.0), (5, 95.0), (2, 85.0)), NOW) == "volatile"      # 3 changes in 14 d
    flat = _hist((40, 50.0), (30, 50.0), (20, 50.0), (10, 50.0), (2, 50.0))
    assert classify_volatility(flat, NOW) == "stable"
    assert classify_volatility(_hist((2, 50.0), (1, 50.0)), NOW) == "normal"                                  # too little history to call stable
    assert classify_volatility([], NOW) == "normal"


def test_interval_scales_with_behaviour():
    base = _iv()
    assert base == 21600
    assert _iv(tier="tier_a") == 3600
    assert _iv(history=_hist((10, 100.0), (8, 90.0), (5, 95.0), (2, 85.0))) == base // 2                      # volatile
    assert _iv(history=_hist((40, 50.0), (30, 50.0), (20, 50.0), (10, 50.0), (2, 50.0))) == base * 2          # stable
    assert _iv(current_price=104.0, currency="USD", alert_targets=[(100.0, "USD")]) == base // 2              # within 10 % of target
    assert _iv(current_price=130.0, currency="USD", alert_targets=[(100.0, "USD")]) == base                   # far from target
    assert _iv(current_price=104.0, currency="USD", alert_targets=[(100.0, "EUR")]) == base                   # other currency ignored
    assert _iv(consecutive_failures=2) == base * 4


def test_bounds_and_jitter():
    assert _iv(tier="tier_a", history=_hist((10, 100.0), (8, 90.0), (5, 95.0), (2, 85.0)),
               current_price=90.0, currency="USD", alert_targets=[(100.0, "USD")]) == FLOOR_SECONDS      # 3600*.5*.5=900
    assert _iv(tier="tier_c", consecutive_failures=20) == CEILING_SECONDS
    lo = required_interval_seconds(tier="tier_b", history=[], now=NOW, rng=lambda: 0.0)
    hi = required_interval_seconds(tier="tier_b", history=[], now=NOW, rng=lambda: 1.0)
    assert lo == int(21600 * 0.9) and hi == int(21600 * 1.1)


def test_helpers():
    assert consecutive_failures([False, False, True, False]) == 2 and consecutive_failures([True]) == 0 and consecutive_failures([]) == 0
    assert near_alert_target(100.0, "USD", [(100.0, "USD")]) and not near_alert_target(None, "USD", [(100.0, "USD")])
    assert due(None, 3600, NOW) and not due(NOW - timedelta(seconds=10), 3600, NOW) and due(NOW - timedelta(hours=2), 3600, NOW)
    assert due((NOW - timedelta(hours=2)).replace(tzinfo=None), 3600, NOW)                                   # naive (SQLite) datetimes


# ── scheduler integration ─────────────────────────────────────────────────────────────────────────
async def _scrape_count_after_check(monkeypatch, product_id):
    import app.services.scheduler as scheduler
    from app.scraper import polite_scraper
    from app.scraper.base_parser import ScrapedData
    from app.scraper.cascade import scraper_cascade
    from app.services import notifications

    calls = []

    async def fake_slot(_d):
        return None

    async def fake_scrape(url):
        calls.append(url)
        return ScrapedData(title="Sanity Widget 3000", price=100.0, currency="USD"), "L1_HTTPX"

    monkeypatch.setattr(scheduler.random, "uniform", lambda *_a, **_k: 0)
    monkeypatch.setattr(polite_scraper.rate_limiter, "acquire_slot", fake_slot)
    monkeypatch.setattr(scraper_cascade, "scrape", fake_scrape)
    monkeypatch.setattr(notifications, "trigger_price_alert", lambda **kw: {"alert_fired": True})
    await scheduler.check_single_product(product_id)
    return len(calls)


async def _age(listing_id, hours):
    from app.core.database import AsyncSessionLocal
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as s:
        (await s.get(StoreProduct, listing_id)).last_scraped_at = datetime.now(timezone.utc) - timedelta(hours=hours)
        await s.commit()


async def _add_failures(listing_id, n):
    from app.core.database import AsyncSessionLocal
    from app.models.scrape_attempt import ScrapeAttempt
    from app.models.store_product import StoreProduct
    async with AsyncSessionLocal() as s:
        sp = await s.get(StoreProduct, listing_id)
        for i in range(n):
            s.add(ScrapeAttempt(store_id=sp.store_id, store_product_id=listing_id, url=sp.url, success=False, layer_used="FAILED",
                                attempted_at=datetime.now(timezone.utc) - timedelta(minutes=10 * (n - i))))
        await s.commit()


@pytest.mark.asyncio
async def test_listing_due_after_its_interval_is_rescraped(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _age(listing_id, 30)                      # tier B base 6 h (stable-ish history is too short to change it)
    assert await _scrape_count_after_check(monkeypatch, product_id) == 1


@pytest.mark.asyncio
async def test_recently_scraped_listing_is_skipped(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _age(listing_id, 1)
    assert await _scrape_count_after_check(monkeypatch, product_id) == 0


@pytest.mark.asyncio
async def test_repeated_failures_back_the_listing_off(seeded_listing, monkeypatch):  # noqa: F811
    product_id, listing_id = seeded_listing
    await _add_failures(listing_id, 3)              # 6 h * 2^3 = 48 h
    await _age(listing_id, 12)                      # would be overdue for a healthy listing, not for a failing one
    assert await _scrape_count_after_check(monkeypatch, product_id) == 0
    await _age(listing_id, 80)                      # but it is still probed eventually
    assert await _scrape_count_after_check(monkeypatch, product_id) == 1


@pytest.mark.asyncio
async def test_dispatcher_runs_due_products_only(seeded_listing, monkeypatch):  # noqa: F811
    import app.services.scheduler as scheduler
    product_id, listing_id = seeded_listing
    seen = []

    async def fake_check(pid):
        seen.append(pid)

    monkeypatch.setattr(scheduler, "check_single_product", fake_check)
    await _age(listing_id, 0.1)                     # scraped 6 min ago: nothing is due
    await scheduler.dispatch_due_listings()
    assert seen == []
    # The default interval is 6 h and nothing runs more often than every 2 h: 5 h old is not due at 6 h, 7 h old is.
    monkeypatch.setattr(scheduler, "_global_interval", scheduler.DEFAULT_INTERVAL_SECONDS)
    monkeypatch.setattr(scheduler, "_auto_enabled", True)
    await _age(listing_id, 5)
    await scheduler.dispatch_due_listings()
    assert seen == []
    await _age(listing_id, 7)
    await scheduler.dispatch_due_listings()
    assert seen == [product_id]
    # Selecting the 2 h option makes a 3 h old listing due; a value below the floor is clamped to 2 h, never lower.
    seen.clear()
    monkeypatch.setattr(scheduler, "_global_interval", 3600)
    assert scheduler.effective_interval_floor() == scheduler.MIN_INTERVAL_SECONDS == 7200
    await _age(listing_id, 1.5)
    await scheduler.dispatch_due_listings()
    assert seen == []
    await _age(listing_id, 3)
    await scheduler.dispatch_due_listings()
    assert seen == [product_id]


# ── failure-kind aware retry timing ───────────────────────────────────────────────────────────────────
def _interval(**kw):
    from datetime import datetime, timezone
    from app.services.scrape_cadence import required_interval_seconds
    return required_interval_seconds(tier="b", history=[], now=datetime(2026, 10, 10, tzinfo=timezone.utc), rng=lambda: 0.5, **kw)


def test_failure_kind_classification():
    from app.services.scrape_cadence import failure_kind
    assert failure_kind("CAPTCHA_TRIGGERED") == "wall" and failure_kind("waf_challenge_blocked") == "wall"
    assert failure_kind("TIMEOUT") == "transient" and failure_kind("DNS_OR_NETWORK_ERROR") == "transient"
    assert failure_kind("PRICE_EXTRACTION_FAILED") is None and failure_kind(None) is None


def test_a_transient_failure_is_retried_within_the_hour_then_backs_off():
    assert _interval(consecutive_failures=1, failure_kind="transient") == 3600          # plain rule would wait 12 h
    assert _interval(consecutive_failures=2, failure_kind="transient") == 7200
    assert _interval(consecutive_failures=1) == 43200                                   # unchanged for an ordinary failure
    assert _interval(consecutive_failures=1, failure_kind="transient") <= _interval(consecutive_failures=1)


def test_a_wall_is_not_asked_again_soon():
    from app.services.scrape_cadence import WALL_MIN_SECONDS
    tier_a = lambda **kw: __import__("app.services.scrape_cadence", fromlist=["x"]).required_interval_seconds(  # noqa: E731
        tier="a", history=[], now=__import__("datetime").datetime(2026, 10, 10, tzinfo=__import__("datetime").timezone.utc), rng=lambda: 0.5, **kw)
    assert tier_a(consecutive_failures=1, failure_kind="wall") >= WALL_MIN_SECONDS      # a 1 h store would otherwise retry in 2 h
    assert _interval(consecutive_failures=1, failure_kind="wall") == 43200
