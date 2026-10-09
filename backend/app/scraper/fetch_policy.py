"""
fetch_policy.py — retry/backoff, Retry-After and redirect sanity for the HTTP fetch layers.

Pure helpers (no network) so the behaviour is unit-testable:
  * `parse_retry_after`     — Retry-After header (delta-seconds or HTTP-date) -> seconds
  * `backoff_delay`         — exponential backoff with full jitter
  * `retry_fetch`           — retries transient failures (timeouts, connection errors, 5xx) of a `(body, status)` fetcher
  * `retry_after_registry`  — per-domain "do not call before" memory fed by 429/503 responses
  * `redirect_is_suspicious`— a product URL that ended on a homepage or another site is not the product page

A genuine 429 is never retried (the cascade stops escalating on it); it only records how long to stay away.
"""
from __future__ import annotations

import asyncio
import email.utils
import logging
import random
import time
from typing import Awaitable, Callable, Dict, Optional, Tuple
from urllib.parse import urlparse

from app.scraper.trust import is_homepage_url

logger = logging.getLogger("pricehound.fetch_policy")

TRANSIENT_STATUSES = frozenset({500, 502, 503, 504, 522, 524})
MAX_RETRY_AFTER_SECONDS = 15 * 60  # never obey a header that asks us to disappear for hours


def parse_retry_after(value: Optional[str], now: Optional[float] = None) -> Optional[float]:
    """Seconds to wait from a Retry-After header, or None if absent/unparseable. Clamped to [0, 15 min]."""
    if not value:
        return None
    value = str(value).strip()
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        seconds = when.timestamp() - (now if now is not None else time.time())
    return max(0.0, min(seconds, float(MAX_RETRY_AFTER_SECONDS)))


def backoff_delay(attempt: int, base: float = 0.5, cap: float = 8.0, rng: Callable[[], float] = random.random) -> float:
    """Full-jitter exponential backoff: uniform(0, min(cap, base * 2**attempt)). attempt is 0-based."""
    return rng() * min(cap, base * (2 ** max(0, attempt)))


class RetryAfterRegistry:
    """Remembers 'do not hit this domain before T' (from Retry-After on 429/503) so the next scrape can skip it."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._until: Dict[str, float] = {}
        self._clock = clock

    def record(self, domain: str, seconds: Optional[float]) -> None:
        if domain and seconds and seconds > 0:
            self._until[domain] = self._clock() + min(seconds, MAX_RETRY_AFTER_SECONDS)

    def remaining(self, domain: str) -> float:
        left = self._until.get(domain, 0.0) - self._clock()
        if left <= 0:
            self._until.pop(domain, None)
            return 0.0
        return left


retry_after_registry = RetryAfterRegistry()


async def retry_fetch(
    fetch: Callable[[], Awaitable[Tuple[Optional[str], int]]],
    *,
    retries: int = 2,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: Callable[[], float] = random.random,
    label: str = "",
) -> Tuple[Optional[str], int]:
    """
    Calls `fetch()` -> (body, status). Retries on an exception or a transient 5xx status (not 4xx, not 429), at most
    `retries` extra times with jittered backoff. The last exception is re-raised so callers keep their error handling.
    """
    last_exc: Optional[BaseException] = None
    for attempt in range(retries + 1):
        try:
            body, status = await fetch()
            last_exc = None
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — transport errors are the whole point
            last_exc, body, status = exc, None, 0
        transient = last_exc is not None or status in TRANSIENT_STATUSES
        if not transient or attempt == retries:
            break
        delay = backoff_delay(attempt, rng=rng)
        logger.debug(f"[retry_fetch {label}] attempt {attempt + 1} transient ({status or type(last_exc).__name__}); retry in {delay:.2f}s")
        await sleep(delay)
    if last_exc is not None:
        raise last_exc
    return body, status


def redirect_is_suspicious(requested_url: str, final_url: str) -> bool:
    """
    True when following redirects took us somewhere that cannot be the requested product page:
    a different registrable site, or the store/locale homepage when a deeper path was requested.
    """
    if not final_url or final_url == requested_url:
        return False
    req, fin = urlparse(requested_url), urlparse(final_url)

    def site(host: str) -> str:
        parts = (host or "").lower().removeprefix("www.").split(".")
        return ".".join(parts[-3:] if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "org", "net"} else parts[-2:])

    if is_homepage_url(final_url) and not is_homepage_url(requested_url):
        return True
    if site(req.netloc) != site(fin.netloc):
        # A store that moved domains keeps the product path (fastandup.in -> in.fastandup.com); anything else is another page.
        return req.path.rstrip("/").lower() != fin.path.rstrip("/").lower()
    return False


async def get_with_retry(session, url: str, *, retries: int = 1, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                         rng: Callable[[], float] = random.random, **kwargs):
    """
    `await session.get(url, **kwargs)` with the same policy as `retry_fetch`: retry exceptions and transient 5xx with
    jittered backoff (never 4xx / 429), and remember `Retry-After` on 429/503 for the domain. Returns the last response;
    re-raises the last exception if every attempt raised.
    """
    domain = (urlparse(url).netloc or "").lower().removeprefix("www.")
    resp = None
    last_exc: Optional[BaseException] = None
    for attempt in range(retries + 1):
        try:
            resp = await session.get(url, **kwargs)
            last_exc = None
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            resp, last_exc = None, exc
        status = getattr(resp, "status_code", 0) if resp is not None else 0
        if resp is not None and status in (429, 503):
            retry_after_registry.record(domain, parse_retry_after((getattr(resp, "headers", None) or {}).get("retry-after")))
        if (last_exc is None and status not in TRANSIENT_STATUSES) or attempt == retries:
            break
        await sleep(backoff_delay(attempt, rng=rng))
    if last_exc is not None:
        raise last_exc
    return resp


async def retry_optional(
    call: Callable[[], Awaitable[Optional[str]]],
    *,
    retries: int = 1,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rng: Callable[[], float] = random.random,
    label: str = "",
) -> Optional[str]:
    """
    For browser layers: they return the page HTML, or None when launching/navigating failed (the failure is swallowed inside).
    None is therefore retried (with jittered backoff); any HTML, including a challenge page, is returned as is and never retried.
    """
    result: Optional[str] = None
    for attempt in range(retries + 1):
        try:
            result = await call()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"[retry_optional {label}] raised {type(exc).__name__}: {exc}")
            result = None
        if result or attempt == retries:
            break
        await sleep(backoff_delay(attempt, base=1.0, rng=rng))
    return result
