"""Listings read by the user's browser extension are not re-scraped by the server for 24 hours (the store refuses the server)."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.scheduler import _owned_by_browser

NOW = datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc)


def _listing(layer, hours_ago):
    return SimpleNamespace(scrape_layer_used=layer, last_scraped_at=NOW - timedelta(hours=hours_ago) if hours_ago is not None else None)


def test_fresh_browser_reading_is_left_to_the_extension():
    assert _owned_by_browser(_listing("BROWSER_EXTENSION", 3), NOW)


def test_old_browser_reading_is_retried_by_the_server():
    assert not _owned_by_browser(_listing("BROWSER_EXTENSION", 30), NOW)


def test_server_read_listings_are_unaffected():
    assert not _owned_by_browser(_listing("L1_HTTPX", 1), NOW)
    assert not _owned_by_browser(_listing("BROWSER_EXTENSION", None), NOW)


def test_naive_database_datetimes_are_handled():
    naive = SimpleNamespace(scrape_layer_used="BROWSER_EXTENSION", last_scraped_at=(NOW - timedelta(hours=2)).replace(tzinfo=None))
    assert _owned_by_browser(naive, NOW)
