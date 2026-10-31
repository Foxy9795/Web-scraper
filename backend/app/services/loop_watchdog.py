"""Finds the code that freezes the server for no visible reason.

A heartbeat task on the event loop writes the time every 100 ms; a plain thread checks it. When the loop has not answered for more than `STALL_SECONDS`, the
thread logs what the loop thread is executing right now (its Python stack), once per stall. The next time a page feels stuck for seconds, `app_backend.log` names the
function. It reads nothing but the interpreter's own frames and changes no behaviour.
"""
import asyncio
import logging
import sys
import threading
import time
import traceback

logger = logging.getLogger("pricehound.loop_watchdog")

STALL_SECONDS = 0.8
_beat = [time.monotonic()]
_started = False


async def _heartbeat() -> None:
    while True:
        _beat[0] = time.monotonic()
        await asyncio.sleep(0.1)


def _watch(loop_thread_id: int) -> None:
    reported_for = 0.0
    while True:
        time.sleep(0.2)
        age = time.monotonic() - _beat[0]
        if age > STALL_SECONDS and _beat[0] != reported_for:
            reported_for = _beat[0]
            frame = sys._current_frames().get(loop_thread_id)
            where = "".join(traceback.format_stack(frame, limit=12)) if frame is not None else "(no frame)"
            logger.warning("The event loop has been blocked for %.1f s; it is running:\n%s", age, where)


def start() -> asyncio.Task | None:
    """Call from inside the running loop (lifespan)."""
    global _started
    if _started:
        return None
    _started = True
    task = asyncio.ensure_future(_heartbeat())
    threading.Thread(target=_watch, args=(threading.get_ident(),), daemon=True, name="loop-watchdog").start()
    return task
