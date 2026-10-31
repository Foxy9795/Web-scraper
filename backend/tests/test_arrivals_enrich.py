"""Rating enrichment for the New arrivals feed: what is read from a product page, the per-run and per-store caps, the 24 h rule, robots.txt, the
redirect guard, pacing and the two-hour cadence for the busiest stores. No network: the page fetch is replaced by a dictionary of saved HTML."""
import time
from datetime import datetime, timedelta, timezone

import pytest

from app.services import arrivals_sweep as sweep

AGG = ('<html><head><script type="application/ld+json">{"@type":"Product","name":"x","aggregateRating":'
       '{"@type":"AggregateRating","ratingValue":"4.6","reviewCount":"123"}}</script></head><body></body></html>')
NO_AGG = '<html><head><script type="application/ld+json">{"@type":"Product","name":"x"}</script></head><body>Plain</body></html>'


@pytest.fixture
def fresh(monkeypatch):
    """Empty in-memory state, no pacing memory and no robots cache from another test."""
    state = {"items": {}, "stores": {}}
    monkeypatch.setattr(sweep, "_cache", state)
    monkeypatch.setattr(sweep, "_HOST_LAST", {})
    monkeypatch.setattr(sweep, "_ROBOTS", {})
    return state


def _pages(monkeypatch, pages):
    """Replaces the one fetch function with a lookup in `pages`; returns the list of URLs asked for."""
    asked = []

    async def fake_get(session, url):
        asked.append(url)
        return pages.get(url)

    monkeypatch.setattr(sweep, "_get", fake_get)
    return asked


def _product(host, slug, price=50.0, compare=100.0, days=1, first_seen_days=1):
    now = datetime.now(timezone.utc)
    url = f"https://{host}/products/{slug}"
    return url, {
        "title": slug, "url": url, "store_domain": host, "price": price, "compare_at": compare, "currency": "USD", "in_stock": True,
        "scarcity": 0.0, "published_at": (now - timedelta(days=days)).isoformat(),
        "first_seen": (now - timedelta(days=first_seen_days)).isoformat(), "history": [["t", price]], "category": None,
    }


def _add(state, *products):
    for url, item in products:
        state["items"][url] = item
    return state


def _robots_for(hosts):
    return {f"https://{h}/robots.txt": "" for h in hosts}


def _is_product(url):
    return "/products/" in url


async def test_rating_and_count_are_stored_from_the_page(fresh, monkeypatch):
    url, item = _product("shop.example", "a")
    _add(fresh, (url, item))
    asked = _pages(monkeypatch, {**_robots_for(["shop.example"]), url: AGG})
    n = await sweep.enrich_ratings(fresh, session=object())
    assert n == 1 and asked.count(url) == 1
    saved = fresh["items"][url]
    assert saved["rating"] == 4.6 and saved["review_count"] == 123
    assert saved["rating_checked"] and "rating_error_at" not in saved


async def test_page_without_a_rating_is_checked_but_stays_empty(fresh, monkeypatch):
    url, item = _product("shop.example", "b")
    _add(fresh, (url, item))
    _pages(monkeypatch, {**_robots_for(["shop.example"]), url: NO_AGG})
    await sweep.enrich_ratings(fresh, session=object())
    saved = fresh["items"][url]
    assert saved["rating"] is None and saved["review_count"] is None and saved["rating_checked"]


async def test_at_most_four_pages_per_run(fresh, monkeypatch):
    hosts = [f"s{n}.example" for n in range(6)]
    for h in hosts:
        _add(fresh, _product(h, "p"))
    asked = _pages(monkeypatch, {**_robots_for(hosts), **{u: AGG for u in fresh["items"]}})
    assert await sweep.enrich_ratings(fresh, session=object()) == sweep.RATINGS_PER_RUN == 4
    assert len([u for u in asked if _is_product(u)]) == 4


async def test_one_page_per_store_per_run(fresh, monkeypatch):
    for slug in ("a", "b", "c"):
        _add(fresh, _product("one.example", slug))
    _add(fresh, _product("two.example", "d"))
    asked = _pages(monkeypatch, {**_robots_for(["one.example", "two.example"]), **{u: AGG for u in fresh["items"]}})
    await sweep.enrich_ratings(fresh, session=object())
    product_hosts = [u.split("/")[2] for u in asked if _is_product(u)]
    assert sorted(product_hosts) == ["one.example", "two.example"]


async def test_checked_within_a_day_is_not_fetched_again_but_older_is(fresh, monkeypatch):
    now = datetime.now(timezone.utc)
    recent_url, recent = _product("recent.example", "r")
    recent.update({"rating": 4.0, "review_count": 9, "rating_checked": (now - timedelta(hours=1)).isoformat()})
    old_url, old = _product("old.example", "o")
    old.update({"rating": 3.0, "review_count": 2, "rating_checked": (now - timedelta(hours=25)).isoformat()})
    _add(fresh, (recent_url, recent), (old_url, old))
    asked = _pages(monkeypatch, {**_robots_for(["recent.example", "old.example"]), old_url: AGG})
    await sweep.enrich_ratings(fresh, now=now, session=object())
    assert recent_url not in asked and old_url in asked
    assert fresh["items"][old_url]["rating"] == 4.6
    assert fresh["items"][recent_url]["rating"] == 4.0


async def test_a_failed_read_is_retried_only_after_six_hours(fresh, monkeypatch):
    now = datetime.now(timezone.utc)
    url, item = _product("flaky.example", "f")
    item["rating_error_at"] = (now - timedelta(hours=1)).isoformat()
    _add(fresh, (url, item))
    asked = _pages(monkeypatch, {**_robots_for(["flaky.example"]), url: AGG})
    await sweep.enrich_ratings(fresh, now=now, session=object())
    assert url not in asked
    await sweep.enrich_ratings(fresh, now=now + timedelta(hours=6), session=object())
    assert url in asked


async def test_a_failed_page_read_is_recorded_not_checked(fresh, monkeypatch):
    url, item = _product("gone.example", "g")
    _add(fresh, (url, item))
    _pages(monkeypatch, {**_robots_for(["gone.example"])})      # the product page answers nothing
    await sweep.enrich_ratings(fresh, session=object())
    saved = fresh["items"][url]
    assert "rating_checked" not in saved and saved["rating_error_at"]


async def test_disallowed_product_path_is_skipped(fresh, monkeypatch):
    blocked_url, blocked = _product("strict.example", "x")
    open_url, open_item = _product("open.example", "y")
    _add(fresh, (blocked_url, blocked), (open_url, open_item))
    robots = {"https://strict.example/robots.txt": "User-agent: *\nDisallow: /products/"}
    asked = _pages(monkeypatch, {**robots, **_robots_for(["open.example"]), blocked_url: AGG, open_url: AGG})
    await sweep.enrich_ratings(fresh, session=object())
    assert blocked_url not in asked
    assert open_url in asked
    assert "rating_checked" not in fresh["items"][blocked_url]


async def test_the_run_gate_is_five_minutes(fresh, monkeypatch):
    now = datetime.now(timezone.utc)
    url, item = _product("gate.example", "g")
    _add(fresh, (url, item))
    asked = _pages(monkeypatch, {**_robots_for(["gate.example"]), url: AGG})
    assert await sweep.enrich_ratings(fresh, now=now, session=object()) == 1
    assert await sweep.enrich_ratings(fresh, now=now + timedelta(minutes=4), session=object()) == 0
    assert len([u for u in asked if _is_product(u)]) == 1
    fresh["items"][url]["rating_checked"] = (now - timedelta(days=2)).isoformat()   # checked long ago: due again once the gate allows
    assert await sweep.enrich_ratings(fresh, now=now + timedelta(minutes=6), session=object()) == 1


async def test_redirect_to_an_unsafe_host_is_not_followed(monkeypatch):
    class Resp:
        def __init__(self, status, location=None, text=""):
            self.status_code, self.headers, self.text = status, ({"location": location} if location else {}), text

    class Session:
        def __init__(self):
            self.calls = []

        async def get(self, url, **kwargs):
            self.calls.append(url)
            return Resp(302, "http://169.254.169.254/latest/") if "start" in url else Resp(200, text="x")

    async def guard(url):
        return "169.254" not in url

    async def no_pace(host):
        return None

    monkeypatch.setattr(sweep, "is_safe_url_host_async", guard)
    monkeypatch.setattr(sweep, "_pace", no_pace)
    session = Session()
    assert await sweep._get(session, "https://shop.example/start") is None
    assert session.calls == ["https://shop.example/start"]


async def test_requests_to_one_host_are_paced(monkeypatch):
    waits = []

    async def record_sleep(seconds):
        waits.append(round(seconds, 2))

    monkeypatch.setattr(sweep, "_HOST_LAST", {"h.example": 10.0})
    monkeypatch.setattr(sweep, "_clock", lambda: 10.5)
    monkeypatch.setattr(sweep, "_sleep", record_sleep)
    await sweep._pace("h.example")
    assert waits == [1.0]
    monkeypatch.setattr(sweep, "_clock", lambda: 20.0)
    await sweep._pace("h.example")
    assert waits == [1.0]          # a long gap needs no wait


def test_busiest_stores_are_read_every_hour(fresh):
    now = datetime.now(timezone.utc)
    _add(fresh, _product("new.example", "n", first_seen_days=0.5), _product("old.example", "o", first_seen_days=3))
    hosts = sweep._fast_hosts(fresh, now)
    assert "new.example" in hosts and "old.example" not in hosts
    assert sweep.FAST_RECHECK_SECONDS == 3600 and sweep.RECHECK_SECONDS == 6 * 3600 and sweep.HOT_RECHECK_SECONDS == 10 * 60


def test_fast_set_is_capped_at_one_hundred(fresh):
    now = datetime.now(timezone.utc)
    for n in range(120):
        _add(fresh, _product(f"s{n}.example", "p", first_seen_days=0.01 + n * 0.0001))
    assert len(sweep._fast_hosts(fresh, now)) == sweep.FAST_STORE_COUNT == 100


async def test_a_tick_with_no_due_store_still_reads_ratings_and_saves(fresh, monkeypatch):
    saved = []
    url, item = _product("tick.example", "t")
    _add(fresh, (url, item))
    _pages(monkeypatch, {**_robots_for(["tick.example"]), url: AGG})
    monkeypatch.setattr(sweep, "_registry_hosts", lambda: ["tick.example"])
    monkeypatch.setattr(sweep, "_save", lambda payload: saved.append(payload))
    fresh["stores"]["tick.example"] = {"kind": "shopify", "checked": time.time()}   # read a moment ago: not due
    await sweep.sweep_tick()
    assert fresh["items"][url]["rating"] == 4.6
    assert len(saved) == 1 and "ratings_run_at" in saved[0]
    assert "last_tick" not in fresh          # no store was read, so the sweep time is not moved
