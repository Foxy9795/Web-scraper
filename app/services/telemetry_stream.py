"""
Optional live feed of scrape outcomes to a local monitor (the Terminal "Scraper Warfare Monitor").

Off by default (`WARFARE_MONITOR_PORT=0`). When a port is set, every finished scrape sends ONE line of JSON to
127.0.0.1:<port> (loopback only; nothing leaves the machine and the host is not configurable). The line carries
only what the cascade really observed: domain, URL, whether a price came out, the layer that answered, how long
it took, and for a failure the reason / HTTP status / bot-protection name the detectors reported. Nothing is
invented: an unknown status is omitted rather than defaulted, and the monitor fills its own display defaults.

Sending never blocks or breaks a scrape: events go through a small bounded queue to a daemon thread, a monitor
that is not running is retried at most every `RETRY_SECONDS`, and every error is swallowed.
"""

from __future__ import annotations

import json
import logging
import queue
import socket
import threading
import time
from typing import Optional

from app.core.config import settings

logger = logging.getLogger("pricehound.telemetry_stream")

RETRY_SECONDS = 30.0
SEND_TIMEOUT = 0.5
QUEUE_SIZE = 500

_queue: "queue.Queue[bytes]" = queue.Queue(maxsize=QUEUE_SIZE)
_lock = threading.Lock()
_thread: Optional[threading.Thread] = None
_sock: Optional[socket.socket] = None
_down_until = 0.0


def enabled() -> bool:
    return int(getattr(settings, "WARFARE_MONITOR_PORT", 0) or 0) > 0


def build_event(
    domain: str,
    url: str,
    success: bool,
    layer: Optional[str] = None,
    latency_ms: Optional[float] = None,
    status_code: Optional[int] = None,
    blocked: bool = False,
    reason: str = "",
    waf: Optional[str] = None,
) -> dict:
    """The JSON payload. Keys the monitor does not know (`layer`, `success`) are ignored by it."""
    status = status_code   # only what was observed: the cascade answers with parsed data, so a success usually has none
    err = reason or ""
    if waf:
        err = f"{err} waf={waf}".strip()
    event = {
        "timestamp": time.time(),
        "domain": domain,
        "url": url,
        "method": "GET",
        "is_blocked": bool(blocked),
        "is_challenge": bool(blocked and waf),
        "error_reason": err,
        "success": bool(success),
        "layer": layer,
    }
    if status is not None:
        event["status_code"] = int(status)
    if latency_ms is not None:
        event["latency_ms"] = round(float(latency_ms), 1)
    return event


def _connect() -> Optional[socket.socket]:
    global _sock, _down_until
    if _sock is not None:
        return _sock
    if time.monotonic() < _down_until:
        return None
    try:
        s = socket.create_connection(("127.0.0.1", int(settings.WARFARE_MONITOR_PORT)), timeout=SEND_TIMEOUT)
        s.settimeout(SEND_TIMEOUT)
        _sock = s
        return s
    except OSError:
        _down_until = time.monotonic() + RETRY_SECONDS
        return None


def _drop_socket() -> None:
    global _sock
    if _sock is not None:
        try:
            _sock.close()
        except OSError:
            pass
    _sock = None


def _worker() -> None:
    global _down_until
    while True:
        line = _queue.get()
        try:
            s = _connect()
            if s is None:
                continue
            try:
                s.sendall(line)
            except OSError:
                _drop_socket()
                _down_until = time.monotonic() + RETRY_SECONDS
        except Exception as exc:   # never let telemetry take the thread down
            logger.debug("telemetry send skipped: %s", exc)


def _ensure_thread() -> None:
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_worker, name="WarfareMonitorFeed", daemon=True)
            _thread.start()


def emit_scrape_event(**kwargs) -> bool:
    """Queue one event. Returns True if it was queued; False when disabled, full, or on any error."""
    if not enabled():
        return False
    try:
        line = (json.dumps(build_event(**kwargs), ensure_ascii=False) + "\n").encode("utf-8")
        _ensure_thread()
        _queue.put_nowait(line)
        return True
    except Exception:   # queue full or bad input: telemetry must never affect a scrape
        return False
