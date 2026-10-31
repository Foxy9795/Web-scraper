from app.services.alert_rules import PERCENT_DROP, drop_threshold, hits_drop


def test_percent_alert_uses_its_own_threshold():
    assert drop_threshold(PERCENT_DROP, 15, 5.0) == 15.0
    assert drop_threshold("percent_drop", 15, 5.0) == 15.0


def test_other_alerts_and_missing_threshold_use_the_global_setting():
    assert drop_threshold("TARGET_PRICE", 15, 5.0) == 5.0
    assert drop_threshold(PERCENT_DROP, None, 5.0) == 5.0
    assert drop_threshold(None, None, 7.5) == 7.5


def test_threshold_is_clamped():
    assert drop_threshold(PERCENT_DROP, 0.2, 5.0) == 1.0
    assert drop_threshold(PERCENT_DROP, 500, 5.0) == 90.0


def test_hits_drop_needs_a_real_fall_of_enough_percent():
    assert hits_drop(100, 85, 15) is True
    assert hits_drop(100, 86, 15) is False
    assert hits_drop(100, 100, 1) is False      # no change
    assert hits_drop(100, 110, 1) is False      # a rise
    assert hits_drop(None, 80, 5) is False      # no previous price
    assert hits_drop(100, 0, 5) is False        # no new price
