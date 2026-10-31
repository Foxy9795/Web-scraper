import pytest

from app.services import app_runtime as rt


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setattr(rt, "_settings_path", lambda: tmp_path / "app_runtime.json")
    monkeypatch.setattr(rt, "_tabs", {})
    monkeypatch.setattr(rt, "_seen_any", False)
    monkeypatch.setenv("PRICEHOUND_LAUNCHER", "1")


def test_never_stops_before_a_tab_was_seen():
    assert rt.should_stop() is False


def test_stops_after_the_last_tab_closes_and_not_before():
    rt.heartbeat("a")
    rt.heartbeat("b")
    assert rt.should_stop() is False
    rt.heartbeat("a", closing=True)
    assert rt.should_stop() is False          # b is still open
    rt.heartbeat("b", closing=True)
    assert rt.should_stop() is True


def test_silent_tab_counts_as_closed_after_the_grace_period(monkeypatch):
    rt.heartbeat("a")
    rt._tabs["a"] -= rt.GRACE_SECONDS + 1
    assert rt.should_stop() is True


def test_setting_off_or_not_launcher_started_never_stops(monkeypatch):
    rt.heartbeat("a", closing=True)
    rt.heartbeat("a")
    rt.heartbeat("a", closing=True)
    rt.save_settings(stop_when_closed=False)
    assert rt.should_stop() is False
    rt.save_settings(stop_when_closed=True)
    monkeypatch.delenv("PRICEHOUND_LAUNCHER")
    assert rt.should_stop() is False


def test_default_is_on():
    assert rt.load_settings()["stop_when_closed"] is True


def test_new_settings_default_and_validate():
    assert rt.load_settings() == {"stop_when_closed": True, "open_mode": "app", "store_all_data": False}
    rt.save_settings(open_mode="tab", store_all_data=True)
    assert rt.load_settings()["open_mode"] == "tab" and rt.load_settings()["store_all_data"] is True
    rt.save_settings(open_mode="nonsense", unknown_key=1)
    assert rt.load_settings()["open_mode"] == "tab"
