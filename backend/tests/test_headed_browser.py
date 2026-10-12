"""Headed real-Chrome mode: walls pass a windowed Chrome that they refuse headless (0 of 16 vs 5 of 16 walled stores in a measured trial)."""
import sys
import types

import pytest

from app.core.config import settings
from app.scraper import browser_setup
from app.scraper.cascade import ScraperCascade


def test_headed_needs_the_switch_a_display_and_a_real_chrome(monkeypatch):
    monkeypatch.setattr(browser_setup, "real_chrome_executable", lambda: "C:/chrome.exe")
    monkeypatch.setattr(browser_setup, "display_available", lambda: True)
    assert browser_setup.headed_ready(True) is True
    assert browser_setup.headed_ready(False) is False
    monkeypatch.setattr(browser_setup, "display_available", lambda: False)
    assert browser_setup.headed_ready(True) is False
    monkeypatch.setattr(browser_setup, "display_available", lambda: True)
    monkeypatch.setattr(browser_setup, "real_chrome_executable", lambda: None)
    assert browser_setup.headed_ready(True) is False


def test_a_linux_box_without_a_display_is_not_headed(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert browser_setup.display_available() is False
    monkeypatch.setenv("DISPLAY", ":0")
    assert browser_setup.display_available() is True


async def _launch_args(monkeypatch, headed_enabled):
    seen = {}

    async def fake_start(**kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop after capturing the launch arguments")

    monkeypatch.setitem(sys.modules, "zendriver", types.SimpleNamespace(start=fake_start))
    monkeypatch.setattr(browser_setup, "real_chrome_executable", lambda: "C:/real/chrome.exe")
    monkeypatch.setattr(browser_setup, "display_available", lambda: True)
    monkeypatch.setattr(browser_setup, "chromium_executable", lambda: "C:/pw/chromium.exe")
    monkeypatch.setattr(settings, "BROWSER_HEADED", headed_enabled)
    assert await ScraperCascade()._layer_4_zendriver("https://shop.example/p/1", None) is None
    return seen


@pytest.mark.asyncio
async def test_headed_mode_launches_the_real_chrome_with_a_window_parked_off_screen(monkeypatch):
    seen = await _launch_args(monkeypatch, True)
    assert seen["headless"] is False
    assert seen["browser_executable_path"] == "C:/real/chrome.exe"
    assert any(a.startswith("--window-position=-") for a in seen["browser_args"])


@pytest.mark.asyncio
async def test_headed_mode_off_keeps_the_headless_chromium(monkeypatch):
    seen = await _launch_args(monkeypatch, False)
    assert seen["headless"] is True
    assert seen["browser_executable_path"] == "C:/pw/chromium.exe"
    assert not any(a.startswith("--window-position") for a in seen["browser_args"])
