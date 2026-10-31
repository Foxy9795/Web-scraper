"""Stops PriceHound's own servers when its last browser tab has been closed (the person's setting, on by default).

Every open dashboard tab sends a heartbeat (`POST /app/heartbeat`) every 10 s and a closing note when the tab is closed. When the setting is on, the backend was started by the
launcher (`PRICEHOUND_LAUNCHER=1`), at least one tab has been seen and none has been heard from for `GRACE_SECONDS`, the backend ends the dashboard server (port 3010) and itself.
The grace period covers a reload, a computer that sleeps for a moment and a browser that throttles background tabs. A backend that was NOT started by the launcher (a scheduled
task, a developer's terminal) never stops itself: it has no launcher to bring it back.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import Dict

logger = logging.getLogger("pricehound.app_runtime")

GRACE_SECONDS = 90
CHECK_EVERY = 5
DASHBOARD_PORT = int(os.getenv("PRICEHOUND_DASHBOARD_PORT", "3010"))

_tabs: Dict[str, float] = {}
_seen_any = False


def launcher_managed() -> bool:
    return os.getenv("PRICEHOUND_LAUNCHER") == "1"


def _settings_path() -> Path:
    from app.core.config import settings
    return Path(settings.data_file("app_runtime.json"))


DEFAULTS = {"stop_when_closed": True, "open_mode": "app", "store_all_data": False}
OPEN_MODES = ("app", "tab")


def load_settings() -> dict:
    """The person's choices, read from `app_runtime.json` (the launcher reads `open_mode` from the same file). Unknown or missing keys fall back to DEFAULTS."""
    try:
        raw = json.loads(_settings_path().read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    out = dict(DEFAULTS)
    if isinstance(raw.get("stop_when_closed"), bool):
        out["stop_when_closed"] = raw["stop_when_closed"]
    if raw.get("open_mode") in OPEN_MODES:
        out["open_mode"] = raw["open_mode"]
    if isinstance(raw.get("store_all_data"), bool):
        out["store_all_data"] = raw["store_all_data"]
    return out


def save_settings(**changes) -> dict:
    data = load_settings()
    for key, value in changes.items():
        if value is None or key not in DEFAULTS:
            continue
        if key == "open_mode" and value not in OPEN_MODES:
            continue
        data[key] = value
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def heartbeat(tab_id: str, closing: bool = False) -> None:
    global _seen_any
    tab_id = (tab_id or "tab")[:64]
    if closing:
        _tabs.pop(tab_id, None)
        return
    _tabs[tab_id] = time.monotonic()
    _seen_any = True


def status() -> dict:
    return {**load_settings(), "launcher_managed": launcher_managed(), "grace_seconds": GRACE_SECONDS, "open_tabs": len(_alive())}


def _alive() -> list:
    now = time.monotonic()
    return [t for t, at in _tabs.items() if now - at < GRACE_SECONDS]


def should_stop() -> bool:
    """Pure decision, unit-tested: launcher-started, setting on, a tab was seen, and none is alive any more."""
    return launcher_managed() and load_settings()["stop_when_closed"] and _seen_any and not _alive()


def _end_dashboard() -> None:
    try:
        import psutil
        for conn in psutil.net_connections(kind="tcp"):
            if conn.status == psutil.CONN_LISTEN and conn.laddr and conn.laddr.port == DASHBOARD_PORT and conn.pid:
                proc = psutil.Process(conn.pid)
                for child in proc.children(recursive=True):
                    child.terminate()
                proc.terminate()
    except Exception:
        logger.warning("could not end the dashboard server", exc_info=True)


async def _watch() -> None:
    while True:
        await asyncio.sleep(CHECK_EVERY)
        try:
            if should_stop():
                logger.info("No dashboard tab for %s s: stopping PriceHound (setting: stop when closed)", GRACE_SECONDS)
                _end_dashboard()
                await asyncio.sleep(1)
                os._exit(0)
        except Exception:
            logger.debug("runtime watch failed", exc_info=True)


def start() -> "asyncio.Task":
    return asyncio.create_task(_watch())
