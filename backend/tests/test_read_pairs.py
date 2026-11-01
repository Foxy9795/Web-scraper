"""Server-vs-browser accuracy record (services/read_pairs.py): pairs are saved only when the server read is recent, and the summary carries honest intervals."""
from datetime import datetime, timedelta, timezone

from app.services import read_pairs as rp


def test_agreement_needs_the_same_currency_and_one_percent(tmp_path, monkeypatch):
    assert rp.agrees(100.0, 100.5, "USD", "USD")
    assert not rp.agrees(100.0, 110.0, "USD", "USD")
    assert not rp.agrees(100.0, 100.0, "USD", "INR")


def test_a_pair_is_saved_only_when_the_server_read_is_recent(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "_folder", lambda: tmp_path)
    now = datetime.now(timezone.utc)
    assert rp.note_pair("shop.com", "u", 50.0, "USD", "L1_HTTPX", now - timedelta(hours=3), 50.0, "USD", now)["agree"] is True
    assert rp.note_pair("shop.com", "u", 50.0, "USD", "L1_HTTPX", now - timedelta(hours=100), 50.0, "USD", now) is None        # too old to compare
    assert rp.note_pair("shop.com", "u", None, "USD", "L1_HTTPX", now, 50.0, "USD", now) is None                             # nothing to compare
    assert len(rp.load_pairs(tmp_path)) == 1


def test_summary_counts_per_store_with_an_interval(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "_folder", lambda: tmp_path)
    now = datetime.now(timezone.utc)
    for server in (10.0, 10.0, 10.0, 10.0, 7.0):
        rp.note_pair("a.com", "u", server, "USD", "L2_CURL", now - timedelta(hours=1), 10.0, "USD", now)
    s = rp.summarize(rp.load_pairs(tmp_path))
    assert s["pairs"] == 5 and s["agree"] == 4 and s["agree_pct"] == 80.0
    lo, hi = s["ci95_pct"]
    assert lo < 80.0 < hi and s["stores"]["a.com"]["too_few"] is False
    assert rp.wilson(0, 0) == [0.0, 0.0]
