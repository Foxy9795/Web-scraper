"""A converted price that gets STORED needs live rates fetched within 48 h (advisor finding 2026-11-01); display conversion keeps working with the labelled built-in table."""
import time

from app.services import currency as cur


def test_stale_or_builtin_rates_do_not_convert_for_storage(monkeypatch):
    monkeypatch.setattr(cur, "_FX_IS_LIVE", False)
    assert cur.convert_for_storage(100.0, "GBP", "INR") is None
    assert cur.convert_currency(100.0, "GBP", "INR")            # display conversion still answers


def test_fresh_live_rates_convert_for_storage(monkeypatch):
    monkeypatch.setattr(cur, "_FX_IS_LIVE", True)
    monkeypatch.setattr(cur, "_FX_CACHE_TIMESTAMP", time.time() - 3600)
    assert cur.convert_for_storage(100.0, "GBP", "INR") > 0


def test_week_old_rates_do_not_convert_for_storage(monkeypatch):
    monkeypatch.setattr(cur, "_FX_IS_LIVE", True)
    monkeypatch.setattr(cur, "_FX_CACHE_TIMESTAMP", time.time() - 7 * 86400)
    assert cur.convert_for_storage(100.0, "GBP", "INR") is None


def test_same_currency_needs_no_rate(monkeypatch):
    monkeypatch.setattr(cur, "_FX_IS_LIVE", False)
    assert cur.convert_for_storage(100.0, "INR", "INR") == 100.0
