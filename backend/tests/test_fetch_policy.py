"""Phase 2: retry/backoff, Retry-After and redirect sanity (scraper/fetch_policy.py)."""
import pytest

from app.scraper.fetch_policy import (
    MAX_RETRY_AFTER_SECONDS, RetryAfterRegistry, backoff_delay, parse_retry_after, redirect_is_suspicious, retry_fetch,
)


def test_parse_retry_after_seconds_date_and_junk():
    assert parse_retry_after("30") == 30.0
    assert parse_retry_after(" 2.5 ") == 2.5
    assert parse_retry_after("-5") == 0.0
    assert parse_retry_after("999999") == MAX_RETRY_AFTER_SECONDS  # never obey an hours-long ban header
    assert parse_retry_after(None) is None and parse_retry_after("soon") is None
    assert parse_retry_after("Wed, 21 Oct 2015 07:28:30 GMT", now=1445412500.0) == 10.0  # HTTP-date 07:28:30 GMT = 1445412510, i.e. 10 s ahead


def test_backoff_is_bounded_full_jitter():
    assert backoff_delay(0, rng=lambda: 1.0) == 0.5
    assert backoff_delay(3, rng=lambda: 1.0) == 4.0
    assert backoff_delay(10, rng=lambda: 1.0) == 8.0   # capped
    assert backoff_delay(2, rng=lambda: 0.0) == 0.0    # jitter can be zero
    assert all(0 <= backoff_delay(a) <= 8.0 for a in range(12))


def test_registry_remembers_then_forgets():
    now = [100.0]
    reg = RetryAfterRegistry(clock=lambda: now[0])
    reg.record("shop.com", 30)
    assert reg.remaining("shop.com") == 30 and reg.remaining("other.com") == 0
    now[0] = 120.0
    assert reg.remaining("shop.com") == 10
    now[0] = 131.0
    assert reg.remaining("shop.com") == 0
    reg.record("shop.com", None)
    assert reg.remaining("shop.com") == 0


async def _no_sleep(_):
    return None


@pytest.mark.asyncio
async def test_retries_transient_5xx_then_succeeds():
    seq = iter([(None, 503), (None, 502), ("<html>ok</html>", 200)])
    calls = []

    async def fetch():
        calls.append(1)
        return next(seq)

    body, status = await retry_fetch(fetch, retries=2, sleep=_no_sleep)
    assert (body, status) == ("<html>ok</html>", 200) and len(calls) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 404, 429, 200])
async def test_never_retries_client_errors_or_429(status):
    calls = []

    async def fetch():
        calls.append(1)
        return (None, status)

    assert await retry_fetch(fetch, retries=3, sleep=_no_sleep) == (None, status)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_retries_exceptions_and_reraises_last():
    calls = []

    async def fetch():
        calls.append(1)
        raise ConnectionError("reset")

    with pytest.raises(ConnectionError):
        await retry_fetch(fetch, retries=2, sleep=_no_sleep)
    assert len(calls) == 3

    seq = iter([ConnectionError("x"), ("body", 200)])

    async def flaky():
        item = next(seq)
        if isinstance(item, Exception):
            raise item
        return item

    assert await retry_fetch(flaky, retries=2, sleep=_no_sleep) == ("body", 200)


@pytest.mark.asyncio
async def test_gives_up_after_retries_on_persistent_5xx():
    calls = []

    async def fetch():
        calls.append(1)
        return (None, 503)

    assert await retry_fetch(fetch, retries=2, sleep=_no_sleep) == (None, 503)
    assert len(calls) == 3


def test_redirect_sanity():
    p = "https://www.shop.com/p/linen-shirt-123"
    assert not redirect_is_suspicious(p, p)
    assert not redirect_is_suspicious(p, "https://www.shop.com/p/linen-shirt-123?color=navy")
    assert not redirect_is_suspicious(p, "https://shop.com/p/linen-shirt-123")                 # www drop
    assert redirect_is_suspicious(p, "https://www.shop.com/")                                   # sent to homepage
    assert redirect_is_suspicious(p, "https://www.shop.com/en-gb/")                             # locale homepage
    assert redirect_is_suspicious(p, "https://tracker.example.net/landing")                     # different site
    assert not redirect_is_suspicious("https://shop.in/products/yeast-1kg", "https://in.shop.com/products/yeast-1kg")  # domain move, same path
    assert redirect_is_suspicious("https://shop.in/products/yeast-1kg", "https://in.shop.com/collections/all")
    assert not redirect_is_suspicious("https://shop.co.uk/a/b-1", "https://www.shop.co.uk/a/b-1")
    assert redirect_is_suspicious("https://shop.co.uk/a/b-1", "https://other.co.uk/landing")      # 2-level TLD: different site AND path
    assert not redirect_is_suspicious("https://shop.com/", "https://shop.com/en/")              # root asked for -> root is fine


# ── get_with_retry (resolver GETs) ───────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status, headers=None):
        self.status_code, self.headers = status, headers or {}


class _Session:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    async def get(self, url, **kw):
        self.calls += 1
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


@pytest.mark.asyncio
async def test_get_with_retry_retries_5xx_and_exceptions_once():
    from app.scraper.fetch_policy import get_with_retry
    s = _Session(_Resp(503), _Resp(200))
    assert (await get_with_retry(s, "https://shop.com/x", sleep=_no_sleep)).status_code == 200 and s.calls == 2
    s = _Session(TimeoutError("t"), _Resp(200))
    assert (await get_with_retry(s, "https://shop.com/x", sleep=_no_sleep)).status_code == 200 and s.calls == 2
    s = _Session(_Resp(503), _Resp(502))
    assert (await get_with_retry(s, "https://shop.com/x", sleep=_no_sleep)).status_code == 502 and s.calls == 2   # gives up after 1 retry
    s = _Session(TimeoutError("a"), TimeoutError("b"))
    with pytest.raises(TimeoutError):
        await get_with_retry(s, "https://shop.com/x", sleep=_no_sleep)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [200, 403, 404, 429])
async def test_get_with_retry_does_not_retry_other_statuses(status):
    from app.scraper.fetch_policy import get_with_retry
    s = _Session(_Resp(status), _Resp(200))
    assert (await get_with_retry(s, "https://shop.com/x", sleep=_no_sleep)).status_code == status and s.calls == 1


@pytest.mark.asyncio
async def test_get_with_retry_records_retry_after():
    from app.scraper.fetch_policy import get_with_retry, retry_after_registry
    s = _Session(_Resp(429, {"retry-after": "120"}))
    await get_with_retry(s, "https://www.ratelimited-shop.example/x", sleep=_no_sleep)
    assert 100 < retry_after_registry.remaining("ratelimited-shop.example") <= 120


# ── retry_optional (browser layers) ──────────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_retry_optional_retries_none_and_exceptions_but_not_html():
    from app.scraper.fetch_policy import retry_optional
    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            return None
        return "<html>page</html>"

    assert await retry_optional(flaky, retries=1, sleep=_no_sleep) == "<html>page</html>" and len(calls) == 2

    calls.clear()

    async def challenge():
        calls.append(1)
        return "<html>Just a moment...</html>"          # a blocked page is HTML: returned, never retried

    assert (await retry_optional(challenge, retries=3, sleep=_no_sleep)).startswith("<html>Just") and len(calls) == 1

    calls.clear()

    async def boom():
        calls.append(1)
        raise RuntimeError("browser crashed")

    assert await retry_optional(boom, retries=2, sleep=_no_sleep) is None and len(calls) == 3


def test_browser_layer_never_returns_a_search_results_page():
    """The Camoufox layer used to switch to the store's search page when the product page had no price."""
    import inspect
    from app.scraper.cascade import ScraperCascade
    src = inspect.getsource(ScraperCascade._layer_4_camoufox)
    assert "STORE_SEARCH_ENDPOINTS" not in src and "search_url" not in src
