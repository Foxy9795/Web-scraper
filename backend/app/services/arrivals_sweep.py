"""Always-on sweep of store catalogs for new and discounted products, saved to disk.

A scheduler tick (every minute) reads the product lists of the next few stores out of ALL registered stores, in a round robin, so every store is revisited
about once a day, with at most three requests per store and only when the store's robots.txt does not disallow the catalog. Two public catalog formats are
understood: Shopify (`/products.json`) and WooCommerce (`/wp-json/wc/store/v1/products`); a store that offers neither is remembered as such for a week and
skipped. The twelve best-scoring products of each store read are SAVED with their price history, whether or not anyone tracks them yet, so the data keeps
growing and a later price drop can be recognised.

Each product gets a score from facts the store published: its own list-price discount, a drop against the price we saw before, scarcity (some, not all,
variants are sold out, or the store tags it limited / exclusive / sold out), and freshness. The feed shows the six best-scoring products that nobody tracks.
Prices are the store's own, in the store's own currency (Shopify: the currency of the same session's cart.js; WooCommerce: the response's currency code).
"""
from __future__ import annotations

import asyncio
import json
import re
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

from curl_cffi.requests import AsyncSession

from app.core.config import settings
from app.scraper.browser_identity import CHROME_TARGET
from app.services.arrivals_categories import LABELS, classify, classify_item
from app.services.image_resolver import is_safe_url_host_async

logger = logging.getLogger("pricehound.arrivals_sweep")

STORES_PER_TICK = 10
RECHECK_SECONDS = 6 * 3600           # a catalog store (Shopify / WooCommerce) is re-read every six hours
FAST_RECHECK_SECONDS = 3600          # the stores with a product first seen in the last day are re-read every hour
HOT_RECHECK_SECONDS = 10 * 60        # the stores behind the products on screen in New arrivals are re-read every 20 minutes (one small request each), so the list really moves
FAST_STORE_COUNT = 100
NO_CATALOG_SECONDS = 7 * 24 * 3600   # a store with no open catalog is looked at again after a week
RATINGS_EVERY_SECONDS = 5 * 60       # product pages are read for ratings at most this often
RATINGS_PER_RUN = 4                  # product pages read per run ...
RATINGS_PER_STORE = 1                # ... and at most this many from one store
RATINGS_RECHECK_SECONDS = 24 * 3600  # a product whose rating was checked is not read again for a day
RATINGS_RETRY_SECONDS = 6 * 3600     # a product page that could not be read is tried again after six hours
HOST_GAP_SECONDS = 1.5               # least gap between two requests to one host (robots.txt included)
ROBOTS_TTL_SECONDS = 24 * 3600
MAX_REDIRECTS = 3
KEEP_PER_STORE = 16                  # the best-scoring products saved per store and sweep
MAX_ITEMS = 12000
FEED_SIZE = 6
MAX_PLAUSIBLE_DISCOUNT = 90
FEED_MAX = 24                        # with chosen interests the feed shows more
MAX_AGE_DAYS = 45                    # a product published longer ago than this is not "new"
MAX_STALE_DAYS = 14                  # a saved product not re-seen within two weeks is too stale to quote as current
PER_STORE_IN_FEED = 2
PER_STORE_IN_FEED_LIKED = 3
HTTP_TIMEOUT = 12.0

_SCARCITY_TAGS = {"limited", "limited edition", "exclusive", "last chance", "low stock", "bestseller", "best seller", "almost gone"}

_lock = asyncio.Lock()
_cache: Optional[Dict[str, Any]] = None
_cursor = 0


def _path() -> Path:
    return Path(settings.data_path("new_arrivals.json"))


def _load() -> Dict[str, Any]:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            _cache = {}
        except Exception as exc:      # unreadable: keep the bad file aside (never overwrite it) and start a new one
            logger.warning("arrivals file unreadable (%s): moved aside, starting a new one", exc)
            try:
                os.replace(_path(), _path().with_suffix(f".corrupt-{int(time.time())}"))
            except OSError:
                pass
            _cache = {}
        _cache.setdefault("items", {})
        _cache.setdefault("stores", {})
    return _cache


def _prune(state: Dict[str, Any]) -> None:
    items = state["items"]
    if len(items) > MAX_ITEMS:
        for url in sorted(items, key=lambda u: items[u].get("last_seen", ""))[: len(items) - MAX_ITEMS]:
            items.pop(url, None)


def _save(payload: str) -> None:
    tmp = _path().with_suffix(".tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, _path())
    except OSError as exc:
        logger.warning("could not save the arrivals file: %s", exc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _num(v: Any) -> Optional[float]:
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def score_item(item: Dict[str, Any], now: Optional[datetime] = None) -> float:
    """Higher = more worth showing: real discount, a price drop against what we saw before, scarcity and freshness. Only facts the store published or we recorded."""
    now = now or _now()
    price, compare = item.get("price"), item.get("compare_at")
    discount = max(0.0, (compare - price) / compare) if price and compare and compare > price else 0.0
    if discount * 100 > MAX_PLAUSIBLE_DISCOUNT:
        discount = 0.0        # implausible was-price: no credit
    history = item.get("history") or []
    drop = 0.0
    if len(history) >= 2 and history[-2][1] and history[-1][1] < history[-2][1]:
        drop = (history[-2][1] - history[-1][1]) / history[-2][1]
    scarcity = item.get("scarcity") or 0.0
    published = _parse_dt(item.get("published_at"))
    fresh = 0.0
    if published:
        age_days = max(0.0, (now - published).total_seconds() / 86400)
        fresh = max(0.0, 1.0 - age_days / 21)
    return round(100 * min(discount, 0.9) + 150 * min(drop, 0.9) + 35 * scarcity + 10 * fresh, 2)


def parse_shopify(host: str, payload: Dict[str, Any], currency: str) -> List[Dict[str, Any]]:
    """Products of a `/products.json` payload as saved items (store's own price, list price, scarcity)."""
    out: List[Dict[str, Any]] = []
    for p in (payload or {}).get("products") or []:
        handle, title = p.get("handle"), (p.get("title") or "").strip()
        variants = [v for v in (p.get("variants") or []) if isinstance(v, dict)]
        prices = [x for x in (_num(v.get("price")) for v in variants if v.get("available", True)) if x]
        if not handle or not title or not prices:
            continue
        price = min(prices)
        compares = [x for x in (_num(v.get("compare_at_price")) for v in variants if _num(v.get("price")) == price) if x]
        total, unavailable = len(variants), sum(1 for v in variants if v.get("available") is False)
        raw_tags = p.get("tags") if isinstance(p.get("tags"), list) else str(p.get("tags") or "").split(",")
        tags = {re.sub(r"[^a-z0-9 ]+", " ", str(t).lower()).strip() for t in raw_tags}
        sold_out_share = round(unavailable / total, 2) if total > 1 and 0 < unavailable < total else 0.0
        tagged = bool(tags & _SCARCITY_TAGS)         # whole tags only: "unlimited" is not "limited"
        scarcity = max(sold_out_share, 0.8 if tagged else 0.0)
        images = p.get("images") or []
        ptype = str(p.get("product_type") or "").strip()[:60]
        tag_list = [str(t).strip()[:30] for t in raw_tags if str(t).strip()][:8]
        out.append({
            "product_type": ptype, "vendor": str(p.get("vendor") or "").strip()[:60], "tags": tag_list, "category": classify(title, ptype, tag_list),
            "title": title, "url": f"https://{host}/products/{handle}", "store_domain": host.removeprefix("www."),
            "image_url": images[0].get("src") if images and isinstance(images[0], dict) else None,
            "published_at": p.get("published_at"), "price": price, "compare_at": max(compares) if compares and max(compares) > price else None,
            "currency": currency, "in_stock": True, "scarcity": round(scarcity, 2), "sold_out_share": sold_out_share, "tagged_scarce": tagged,
        })
    return out


def parse_woocommerce(host: str, payload: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for p in payload if isinstance(payload, list) else []:
        prices = p.get("prices") or {}
        try:
            minor = int(prices.get("currency_minor_unit", 2))
            price = int(prices.get("price")) / (10 ** minor)
            regular = int(prices.get("regular_price")) / (10 ** minor) if prices.get("regular_price") else None
        except (TypeError, ValueError):
            continue
        currency, link, title = (prices.get("currency_code") or "").upper(), p.get("permalink"), (p.get("name") or "").strip()
        if not (price > 0 and currency and link and title):
            continue
        images = p.get("images") or []
        cat_names = [str(c.get("name") or "") for c in (p.get("categories") or []) if isinstance(c, dict)]
        try:
            reviews = int(p.get("review_count") or 0)
            average = float(p.get("average_rating") or 0)
        except (TypeError, ValueError):
            reviews, average = 0, 0.0
        has_rating = reviews > 0 and 0 < average <= 5            # the store's own rating, only when it has reviews
        out.append({
            "rating": round(average, 2) if has_rating else None, "review_count": reviews if has_rating else None,
            "product_type": cat_names[0][:60] if cat_names else "", "tags": [], "category": classify(title, " ".join(cat_names), []),
            "title": title, "url": link, "store_domain": host.removeprefix("www."),
            "image_url": images[0].get("src") if images and isinstance(images[0], dict) else None,
            "published_at": None, "price": price, "compare_at": regular if regular and regular > price else None,
            "currency": currency, "in_stock": bool(p.get("is_in_stock", True)), "scarcity": 0.0,
        })
    return out


async def _json(session: AsyncSession, url: str) -> Any:
    try:
        resp = await session.get(url, timeout=HTTP_TIMEOUT, allow_redirects=True, headers={"Accept": "application/json"})
        if resp.status_code == 200 and resp.text.lstrip()[:1] in "{[":
            return resp.json()
    except Exception as exc:
        logger.debug("arrivals: %s -> %s", url, type(exc).__name__)
    return None


_SM_BLOCK = re.compile(r"<(url|sitemap)\b[^>]*>(.*?)</\1>", re.S | re.I)
_SM_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>", re.S | re.I)
_SM_LASTMOD = re.compile(r"<lastmod>\s*(.*?)\s*</lastmod>", re.S | re.I)


def parse_sitemap(xml: str) -> Dict[str, Any]:
    """A sitemap or sitemap index -> {"children": [sitemap urls], "urls": [(page url, lastmod or "")]}."""
    out: Dict[str, Any] = {"children": [], "urls": []}
    for kind, body in _SM_BLOCK.findall(xml or ""):
        loc = _SM_LOC.search(body)
        if not loc or not loc.group(1):
            continue
        if kind.lower() == "sitemap":
            out["children"].append(loc.group(1))
        else:
            mod = _SM_LASTMOD.search(body)
            out["urls"].append((loc.group(1), mod.group(1) if mod else ""))
    return out


def robots_allows(robots_txt: str, path: str) -> bool:
    """Does the `User-agent: *` group of a robots.txt allow `path`? Longest matching rule wins; no file or no rule means allowed."""
    allow, disallow, applies = [], [], False
    for raw in (robots_txt or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            applies = value == "*"
        elif applies and key == "disallow" and value:
            disallow.append(value)
        elif applies and key == "allow" and value:
            allow.append(value)
    best_allow = max((len(r) for r in allow if path.startswith(r)), default=-1)
    best_dis = max((len(r) for r in disallow if path.startswith(r)), default=-1)
    return best_dis <= best_allow if best_dis >= 0 else True


async def read_store(host: str) -> Dict[str, Any]:
    """One store: {"kind": shopify|woocommerce|none, "items": [...]}. At most three requests, and none when robots.txt disallows the catalog."""
    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        try:
            robots = await session.get(f"https://{host}/robots.txt", timeout=HTTP_TIMEOUT, allow_redirects=True)
            robots_text = robots.text if robots.status_code == 200 else ""
        except Exception:
            robots_text = ""
        if not (robots_allows(robots_text, "/products.json") and robots_allows(robots_text, "/wp-json/wc/store/v1/products")):
            return {"kind": "none", "items": [], "robots": "disallowed"}
        data = await _json(session, f"https://{host}/products.json?limit=100")
        if isinstance(data, dict) and isinstance(data.get("products"), list):
            cart = await _json(session, f"https://{host}/cart.js")
            currency = (cart.get("currency") or "").upper() if isinstance(cart, dict) else ""
            if currency:
                return {"kind": "shopify", "items": parse_shopify(host, data, currency)}
        woo = await _json(session, f"https://{host}/wp-json/wc/store/v1/products?per_page=40&orderby=date&order=desc")
        if isinstance(woo, list) and woo:
            return {"kind": "woocommerce", "items": parse_woocommerce(host, woo)}
    return {"kind": "none", "items": []}


def merge_items(state: Dict[str, Any], host: str, found: List[Dict[str, Any]], now: Optional[datetime] = None) -> int:
    """Saves what a sweep of one store found: new products, and the price history of known ones. Returns how many were new."""
    now = now or _now()
    stamp = now.isoformat()
    items = state["items"]
    for it in found:
        it["score"] = 0.0
    best = sorted(found, key=lambda i: score_item(i, now), reverse=True)[:KEEP_PER_STORE]
    new = 0
    for it in best:
        url = it["url"]
        old = items.get(url)
        if old is None:
            new += 1
            it["first_seen"] = stamp
            it["history"] = [[stamp, it["price"]]]
            items[url] = it
        else:
            history = old.get("history") or []
            if not history or history[-1][1] != it["price"]:
                history.append([stamp, it["price"]])
            old.update({k: it[k] for k in ("title", "image_url", "price", "compare_at", "currency", "in_stock", "scarcity", "sold_out_share", "tagged_scarce", "published_at", "category", "product_type", "vendor", "tags", "rating", "review_count") if k in it})
            old["history"] = history[-30:]
            it = old
        it["last_seen"] = stamp
        it["score"] = score_item(it, now)
    return new


def _registry_hosts() -> List[str]:
    from app.services.store_registry import CANONICAL_STORES
    hosts = []
    for st in CANONICAL_STORES:
        d = (st.get("domain") or "").lower().strip().removeprefix("www.")
        if d and "." in d and d not in hosts and not d.startswith(("amazon.", "walmart.", "ebay.")):
            hosts.append(d)
    from app.services.new_arrivals import SHOPIFY_STORES
    for d in SHOPIFY_STORES:
        if d not in hosts:
            hosts.append(d)
    return hosts


def _fast_hosts(state: Dict[str, Any], now: datetime) -> Set[str]:
    """The FAST_STORE_COUNT stores that had a product first seen in the last day, most recent first."""
    latest: Dict[str, datetime] = {}
    for it in state["items"].values():
        seen, host = _parse_dt(it.get("first_seen")), it.get("store_domain")
        if seen and host and (now - seen).total_seconds() <= 86400 and (host not in latest or seen > latest[host]):
            latest[host] = seen
    return set(sorted(latest, key=lambda h: latest[h], reverse=True)[:FAST_STORE_COUNT])


_HOST_LAST: Dict[str, float] = {}
_ROBOTS: Dict[str, Tuple[float, str]] = {}
_clock = time.monotonic
_sleep = asyncio.sleep


async def _pace(host: str) -> None:
    """Waits until HOST_GAP_SECONDS have passed since the last request to this host, then marks the request as sent."""
    last = _HOST_LAST.get(host)
    if last is not None:
        wait = last + HOST_GAP_SECONDS - _clock()
        if wait > 0:
            await _sleep(wait)
    _HOST_LAST[host] = _clock()


async def _get(session: AsyncSession, url: str) -> Optional[str]:
    """One page as text, only on HTTP 200. Redirects are followed by hand, and every hop must pass the SSRF guard; nothing is fetched from an unsafe host."""
    for _ in range(MAX_REDIRECTS + 1):
        if urlparse(url).scheme not in ("http", "https") or not await is_safe_url_host_async(url):
            return None
        await _pace(urlparse(url).hostname or "")
        try:
            resp = await session.get(url, timeout=HTTP_TIMEOUT, allow_redirects=False, headers={"Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"})
        except Exception as exc:
            logger.debug("arrivals: %s -> %s", url, type(exc).__name__)
            return None
        if resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location") or ""
            if not location:
                return None
            url = urljoin(url, location)
            continue
        return resp.text if resp.status_code == 200 else None
    return None


async def _robots_text(session: AsyncSession, host: str) -> str:
    """The store's robots.txt, cached for a day; a missing or unreadable file reads as no rules (same as the catalog reader)."""
    hit = _ROBOTS.get(host)
    if hit and time.time() - hit[0] < ROBOTS_TTL_SECONDS:
        return hit[1]
    text = await _get(session, f"https://{host}/robots.txt") or ""
    _ROBOTS[host] = (time.time(), text)
    return text


def _age_seconds(stamp: Any, now: datetime) -> Optional[float]:
    dt = _parse_dt(stamp) if isinstance(stamp, str) else None
    return (now - dt).total_seconds() if dt else None


async def _pick_for_ratings(state: Dict[str, Any], now: datetime, session: AsyncSession) -> List[str]:
    """Feed products (every interest counted, so the boosted order covers all of them) whose rating is missing, checked over a day ago, or whose
    last read failed more than six hours ago; at most one per store, and only where robots.txt allows the product path."""
    picked: List[str] = []
    per_host: Dict[str, int] = {}
    for row in top_feed(set(), FEED_MAX, list(LABELS)):
        item = state["items"].get(row["url"])
        if not item or (item.get("rating") is not None and "rating_checked" not in item):   # a rating the store's own catalog states
            continue
        checked = _age_seconds(item.get("rating_checked"), now)
        if checked is not None and checked < RATINGS_RECHECK_SECONDS:
            continue
        failed = _age_seconds(item.get("rating_error_at"), now)
        if failed is not None and failed < RATINGS_RETRY_SECONDS:
            continue
        host = item.get("store_domain") or ""
        if not host or per_host.get(host, 0) >= RATINGS_PER_STORE:
            continue
        robots = await _robots_text(session, host)
        if not robots_allows(robots, urlparse(item["url"]).path or "/"):
            continue
        per_host[host] = per_host.get(host, 0) + 1
        picked.append(item["url"])
        if len(picked) >= RATINGS_PER_RUN:
            break
    return picked


async def _read_ratings(state: Dict[str, Any], now: datetime, session: AsyncSession) -> int:
    from app.api.extension import ratings_from_html        # local import: the extension module pulls in the whole API surface

    items = state["items"]
    done = 0
    for url in await _pick_for_ratings(state, now, session):
        item = items[url]
        html = await _get(session, url)
        if html is None:
            item["rating_error_at"] = now.isoformat()
            continue
        rating, reviews = ratings_from_html(html)
        item.update({"rating": rating, "review_count": reviews, "rating_checked": now.isoformat()})
        item.pop("rating_error_at", None)
        done += 1
    return done


async def enrich_ratings(state: Dict[str, Any], now: Optional[datetime] = None, session: Optional[AsyncSession] = None) -> int:
    """Reads ratings from up to RATINGS_PER_RUN product pages, at most once per RATINGS_EVERY_SECONDS (the time of the last run is kept in the
    file). Returns how many product pages were read. A page that states no rating is recorded as checked with rating and review_count None."""
    now = now or _now()
    last = _parse_dt(state.get("ratings_run_at"))
    if last and (now - last).total_seconds() < RATINGS_EVERY_SECONDS:
        return 0
    state["ratings_run_at"] = now.isoformat()
    if session is None:
        async with AsyncSession(impersonate=CHROME_TARGET) as own:
            return await _read_ratings(state, now, own)
    return await _read_ratings(state, now, session)


async def sweep_tick() -> None:
    """Scheduler job: read the next few due stores and save what they publish, then read ratings for a few feed products."""
    global _cursor
    async with _lock:
        state = _load()
        hosts = _registry_hosts()
        if not hosts:
            return
        now_ts = time.time()
        fast = _fast_hosts(state, _now())
        try:
            hot = {i["store_domain"] for i in top_feed(set(), FEED_MAX)}
        except Exception:
            hot = set()
        chosen: List[str] = []
        for _ in range(len(hosts)):
            host = hosts[_cursor % len(hosts)]
            _cursor += 1
            info = state["stores"].get(host, {})
            if info.get("kind") in ("none", "page"):
                wait = NO_CATALOG_SECONDS
            else:
                wait = HOT_RECHECK_SECONDS if host in hot else (FAST_RECHECK_SECONDS if host in fast else RECHECK_SECONDS)
            if now_ts - info.get("checked", 0) >= wait:
                chosen.append(host)
            if len(chosen) >= STORES_PER_TICK:
                break
        if chosen:
            results = await asyncio.gather(*(read_store(h) for h in chosen), return_exceptions=True)
            for host, res in zip(chosen, results):
                if isinstance(res, Exception):
                    res = {"kind": "none", "items": []}
                from app.services import data_hoard
                data_hoard.note_arrivals(host, res["items"])      # only when Store all scraped data is on
                new = merge_items(state, host, res["items"])
                before = state["stores"].get(host, {})
                keep = {k: before[k] for k in ("pages_kind", "pages_checked") if k in before}      # what the listing-page reader learned about this store
                state["stores"][host] = {"kind": res["kind"], "checked": now_ts, "saved": len(res["items"]), "new": new, **keep}
                if res["kind"] == "none" and before.get("pages_kind") == "page":
                    state["stores"][host]["kind"] = "page"
            state["last_tick"] = _now().isoformat()
        try:
            from app.services import arrivals_pages      # stores without an open catalog: their own "new arrivals" page, a few per tick
            pages = await arrivals_pages.read_due_pages(state, hosts, now_ts)
        except Exception as exc:
            logger.warning("arrivals page read failed: %s", exc)
            pages = 0
        if pages:
            state["last_tick"] = _now().isoformat()
        try:
            read = await enrich_ratings(state)
        except Exception as exc:      # the ratings are an extra: a failure must not stop the store sweep from being saved
            logger.warning("arrivals rating read failed: %s", exc)
            read = 0
        if not chosen and not read and not pages:
            return
        _prune(state)
        await asyncio.to_thread(_save, json.dumps(state))      # serialised here in the event-loop thread; only the file write runs in a worker


def _norm(url: str) -> str:
    p = urlparse(url)
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/').lower()}"


def top_feed(tracked_urls: Set[str], limit: int = FEED_SIZE, interests: Optional[List[str]] = None, recent: bool = False, only_liked: bool = False) -> List[Dict[str, Any]]:
    """The best-scoring saved products nobody tracks, in stock, at most two per store, six by default. With chosen interests the products of those
    categories come first (still best-scoring first) and up to `FEED_MAX` are returned, three per store; other products only fill what is left."""
    liked = {i for i in (interests or []) if i in LABELS}
    limit = min(limit, FEED_MAX if liked else FEED_SIZE) if not recent else min(limit, FEED_MAX)
    cap = 2 if recent else (PER_STORE_IN_FEED_LIKED if liked else PER_STORE_IN_FEED)
    skip = {_norm(u) for u in tracked_urls}
    now = _now()
    ranked = sorted(
        (i for i in list(_load()["items"].values()) if i.get("in_stock") and _norm(i["url"]) not in skip and i.get("price") and _age_days(i, now) <= MAX_AGE_DAYS and not _is_stale(i, now) and (not only_liked or not liked or classify_item(i) in liked)),
        # `recent`: the products the sweep found most recently (any store, one per store), newest first: this is the part of New arrivals that visibly changes
        key=(lambda i: (i.get("first_seen", ""),)) if recent else (lambda i: (classify_item(i) in liked if liked else False, score_item(i, now), i.get("last_seen", ""))), reverse=True,
    )
    out: List[Dict[str, Any]] = []
    per_store: Dict[str, int] = {}
    for i in ranked:
        host = i["store_domain"]
        if per_store.get(host, 0) >= cap:
            continue
        per_store[host] = per_store.get(host, 0) + 1
        discount = round(100 * (i["compare_at"] - i["price"]) / i["compare_at"]) if i.get("compare_at") and i["compare_at"] > i["price"] else None
        if discount is not None and discount > MAX_PLAUSIBLE_DISCOUNT:
            discount = None        # a was-price more than 10x the price (INR 15,731,000 for a sneaker) is a store data error, not a discount
        h = i.get("history") or []
        drop = round(100 * (h[-2][1] - h[-1][1]) / h[-2][1]) if len(h) >= 2 and h[-2][1] and h[-1][1] < h[-2][1] else None
        reason = (f"{discount}% off" if discount and discount >= 5 else
                  f"price dropped {drop}% since we last saw it" if drop else
                  "some options are already sold out" if (i.get("sold_out_share") or 0) >= 0.3 else
                  "tagged limited / exclusive by the store" if i.get("tagged_scarce") else "newly published")
        out.append({
            "title": i["title"], "url": i["url"], "image_url": i.get("image_url"), "store_domain": host,
            "price": i["price"], "original_price": i.get("compare_at"), "currency": i["currency"], "in_stock": i.get("in_stock"),
            "published_at": i.get("published_at") or i.get("first_seen"), "discount_percent": discount, "price_drop_percent": drop,
            "reason": reason, "score": score_item(i, now), "category": classify_item(i), "category_label": LABELS.get(classify_item(i) or ""),
            "rating": i.get("rating"), "review_count": i.get("review_count"), "last_seen": i.get("last_seen"), "history": (i.get("history") or [])[-12:],
        })
        if len(out) >= limit:
            break
    return out


def _age_days(item: Dict[str, Any], now: datetime) -> float:
    published = _parse_dt(item.get("published_at")) or _parse_dt(item.get("first_seen"))
    return max(0.0, (now - published).total_seconds() / 86400) if published else 0.0


def _is_stale(item: Dict[str, Any], now: datetime) -> bool:
    last_seen = _parse_dt(item.get("last_seen"))
    return bool(last_seen and (now - last_seen).total_seconds() / 86400 > MAX_STALE_DAYS)


def sweep_status() -> Dict[str, Any]:
    state = _load()
    stores = state["stores"]
    return {
        "stores_known": len(_registry_hosts()), "stores_checked": len(stores),
        "with_catalog": sum(1 for s in stores.values() if s.get("kind") in ("shopify", "woocommerce")),
        "stores_with_page": sum(1 for s in stores.values() if s.get("pages_kind") == "page"),
        "stores_walled": sum(1 for s in stores.values() if s.get("pages_kind") == "walled"),
        "stores_without_list": sum(1 for s in stores.values() if s.get("pages_kind") == "none"),
        "stores_waiting_for_list": sum(1 for s in stores.values() if s.get("kind") in ("none", "page") and s.get("pages_kind") is None),
        "products_saved": len(state["items"]), "last_tick": state.get("last_tick"),
    }
