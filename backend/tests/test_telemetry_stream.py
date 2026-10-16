"""Optional loopback feed to the Scraper Warfare Monitor (services/telemetry_stream.py)."""
import json
import socket
import threading
import time

import pytest

from app.core.config import settings
from app.services import telemetry_stream as ts


def _listener():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    srv.settimeout(5)
    received = []

    def run():
        try:
            conn, _ = srv.accept()
            conn.settimeout(3)
            buf = b""
            while b"\n" not in buf:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
            received.append(buf)
            conn.close()
        except OSError:
            pass

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return srv, t, received


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    ts._drop_socket()
    monkeypatch.setattr(ts, "_down_until", 0.0)
    yield
    ts._drop_socket()


def test_disabled_by_default_sends_nothing(monkeypatch):
    monkeypatch.setattr(settings, "WARFARE_MONITOR_PORT", 0)
    assert ts.enabled() is False
    assert ts.emit_scrape_event(domain="a.com", url="https://a.com/p", success=True) is False


def test_event_contains_only_observed_values():
    ok = ts.build_event("a.com", "https://a.com/p", True, layer="L2_CURL", latency_ms=812.34)
    assert "status_code" not in ok            # not observed on a success: omitted, not defaulted
    assert ok["latency_ms"] == 812.3 and ok["layer"] == "L2_CURL" and ok["is_blocked"] is False

    bad = ts.build_event("b.com", "https://b.com/p", False, status_code=403, blocked=True,
                         reason="WAF_CHALLENGE_BLOCKED", waf="akamai")
    assert bad["status_code"] == 403 and bad["is_blocked"] is True and bad["is_challenge"] is True
    assert "akamai" in bad["error_reason"]    # the monitor's own classifier reads the vendor name from here


def test_event_reaches_a_listening_monitor_as_one_json_line(monkeypatch):
    srv, t, received = _listener()
    monkeypatch.setattr(settings, "WARFARE_MONITOR_PORT", srv.getsockname()[1])
    assert ts.emit_scrape_event(domain="shop.example", url="https://shop.example/p/1", success=True,
                                layer="L1_HTTPX", latency_ms=120) is True
    t.join(6)
    srv.close()
    assert received, "monitor received nothing"
    payload = json.loads(received[0].decode().strip())
    assert payload["domain"] == "shop.example" and payload["success"] is True


def test_monitor_not_running_never_raises_and_backs_off(monkeypatch):
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()                                   # nothing listens on this port now
    monkeypatch.setattr(settings, "WARFARE_MONITOR_PORT", port)
    assert ts.emit_scrape_event(domain="a.com", url="https://a.com/p", success=False) is True   # queued, no error
    deadline = time.time() + 3
    while ts._down_until == 0.0 and time.time() < deadline:
        time.sleep(0.05)
    assert ts._down_until > time.monotonic()        # failed connect starts the back-off window
