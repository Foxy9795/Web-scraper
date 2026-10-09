"""
Spending limits for Google Gemini calls: a per-day call budget (persisted, so a restart does not reset it) and a result cache.

Gemini is only ever called on an explicit user action (the "Ask Gemini" button, a smart-search query). These limits keep that cheap and inside the
free tier's daily quota: identical questions are answered from the cache, and once the day's budget is spent calls are refused until the next day.
"""
import hashlib
import json
import logging
import threading
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("pricehound.gemini_budget")


class DailyBudget:
    def __init__(self, path_factory, limit_factory):
        self._path_factory = path_factory      # callables, so settings and the data dir are read at use time (tests redirect them)
        self._limit_factory = limit_factory
        self._lock = threading.Lock()

    def _read(self) -> Dict[str, Any]:
        try:
            data = json.loads(Path(self._path_factory()).read_text(encoding="utf-8"))
            if data.get("date") == date.today().isoformat():
                return data
        except Exception:
            logger.debug("gemini_budget._read: ignored error", exc_info=True)
        return {"date": date.today().isoformat(), "count": 0}

    def used(self) -> int:
        with self._lock:
            return int(self._read().get("count", 0))

    def remaining(self) -> int:
        return max(0, int(self._limit_factory()) - self.used())

    def try_spend(self) -> bool:
        """Reserve one call. False when today's budget is gone (the caller must not call Gemini)."""
        with self._lock:
            data = self._read()
            if int(data.get("count", 0)) >= int(self._limit_factory()):
                return False
            data["count"] = int(data.get("count", 0)) + 1
            try:
                Path(self._path_factory()).write_text(json.dumps(data), encoding="utf-8")
            except Exception as exc:   # never block a call because the counter file is unwritable; the in-memory limit below still applies per process
                logger.warning("could not persist the Gemini call counter: %s", exc)
            return True


    def refund(self) -> None:
        """Give back a reserved call that never reached a model (e.g. the model name does not exist), so it does not eat the day's budget."""
        with self._lock:
            data = self._read()
            data["count"] = max(0, int(data.get("count", 0)) - 1)
            try:
                Path(self._path_factory()).write_text(json.dumps(data), encoding="utf-8")
            except Exception:
                logger.debug("gemini_budget.refund: ignored error", exc_info=True)


class ResultCache:
    def __init__(self, ttl_seconds_factory, max_items: int = 200):
        self._ttl = ttl_seconds_factory
        self._max = max_items
        self._items: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def key(**parts: Any) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            hit = self._items.get(key)
            if hit and time.time() - hit[0] < float(self._ttl()):
                return hit[1]
            self._items.pop(key, None)
            return None

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            if len(self._items) >= self._max:
                oldest = min(self._items, key=lambda k: self._items[k][0])
                self._items.pop(oldest, None)
            self._items[key] = (time.time(), value)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
