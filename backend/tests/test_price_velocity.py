"""Price movement analytics: figures appear only when the history supports them."""
from datetime import datetime, timedelta, timezone

from app.services.price_velocity import analyze_price_movement

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)


def _hist(*pairs):
    return [(NOW - timedelta(hours=h), p) for h, p in pairs]


def test_no_history_gives_no_figures():
    out = analyze_price_movement([], 50.0, NOW)
    assert out["readings"] == 0 and out["change_24h"] is None and out["trend"] is None and "all" in out["reasons"]


def test_24h_change_needs_a_reading_from_a_day_ago():
    recent_only = analyze_price_movement(_hist((2, 100.0), (1, 100.0)), 100.0, NOW)
    assert recent_only["change_24h"] is None and recent_only["trend"] is None and "24 hours" in recent_only["reasons"]["change_24h"]


def test_drop_over_24h_is_measured_from_the_real_earlier_reading():
    out = analyze_price_movement(_hist((30, 100.0), (6, 90.0)), 70.0, NOW)
    change = out["change_24h"]
    assert change["from_price"] == 100.0 and change["amount"] == -30.0 and change["percent"] == -30.0 and change["hours_between"] == 30.0
    assert out["trend"] == "FLASH_DROP"


def test_trend_labels():
    for price, trend in ((100.0, "STABLE"), (97.0, "DECLINING"), (89.0, "RAPID_DROP"), (110.0, "RISING")):
        assert analyze_price_movement(_hist((26, 100.0)), price, NOW)["trend"] == trend


def test_a_reading_older_than_a_week_is_not_a_24h_baseline():
    assert analyze_price_movement(_hist((24 * 10, 100.0)), 60.0, NOW)["change_24h"] is None


def test_volatility_needs_five_readings():
    few = analyze_price_movement(_hist((60, 10.0), (50, 11.0), (40, 10.0)), 10.0, NOW)
    assert few["volatility"] is None and "5" in few["reasons"]["volatility"]
    many = analyze_price_movement(_hist((100, 10.0), (80, 10.0), (60, 10.0), (40, 10.0), (20, 10.0)), 10.0, NOW)
    assert many["volatility"] == 0.0


def test_anomaly_needs_history_and_flags_a_genuinely_unusual_price():
    short = analyze_price_movement(_hist((3, 100.0), (2, 100.0), (1, 99.0)), 20.0, NOW)
    assert short["unusually_low"] is None and short["z_score"] is None
    steady = [(24 * d, 100.0 + (d % 3) * 0.5) for d in range(1, 11)]
    out = analyze_price_movement(_hist(*steady), 40.0, NOW)
    assert out["unusually_low"] is True and out["z_score"] <= -3.0
    ordinary = analyze_price_movement(_hist(*steady), 100.3, NOW)
    assert ordinary["unusually_low"] is False


def test_flat_history_still_scores_a_big_move_but_not_noise():
    flat = _hist(*[(24 * d, 100.0) for d in range(1, 11)])
    assert analyze_price_movement(flat, 50.0, NOW)["unusually_low"] is True
    assert analyze_price_movement(flat, 99.5, NOW)["unusually_low"] is False


def test_naive_datetimes_are_treated_as_utc():
    naive = [(datetime(2026, 10, 2, 6, 0), 100.0)]
    assert analyze_price_movement(naive, 100.0, NOW)["change_24h"]["hours_between"] == 30.0


def test_bad_values_are_ignored():
    out = analyze_price_movement([(NOW - timedelta(hours=30), 0.0), (NOW - timedelta(hours=30), None), (NOW - timedelta(hours=26), 100.0)], 100.0, NOW)
    assert out["readings"] == 1
