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
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.core.config import settings
from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.arrivals_sweep")

STORES_PER_TICK = 6
RECHECK_SECONDS = 24 * 3600          # a store's catalog is re-read about once a day
NO_CATALOG_SECONDS = 7 * 24 * 3600   # a store with no open catalog is looked at again after a week
KEEP_PER_STORE = 12                  # the best-scoring products saved per store and sweep
MAX_ITEMS = 6000
FEED_SIZE = 6
MAX_AGE_DAYS = 45                    # a product published longer ago than this is not "new"
PER_STORE_IN_FEED = 2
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
        out.append({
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
        out.append({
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
            old.update({k: it[k] for k in ("title", "image_url", "price", "compare_at", "currency", "in_stock", "scarcity", "sold_out_share", "tagged_scarce", "published_at") if k in it})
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


async def sweep_tick() -> None:
    """Scheduler job: read the next few due stores and save what they publish."""
    global _cursor
    async with _lock:
        state = _load()
        hosts = _registry_hosts()
        if not hosts:
            return
        now_ts = time.time()
        chosen: List[str] = []
        for _ in range(len(hosts)):
            host = hosts[_cursor % len(hosts)]
            _cursor += 1
            info = state["stores"].get(host, {})
            wait = NO_CATALOG_SECONDS if info.get("kind") == "none" else RECHECK_SECONDS
            if now_ts - info.get("checked", 0) >= wait:
                chosen.append(host)
            if len(chosen) >= STORES_PER_TICK:
                break
        if not chosen:
            return
        results = await asyncio.gather(*(read_store(h) for h in chosen), return_exceptions=True)
        for host, res in zip(chosen, results):
            if isinstance(res, Exception):
                res = {"kind": "none", "items": []}
            new = merge_items(state, host, res["items"])
            state["stores"][host] = {"kind": res["kind"], "checked": now_ts, "saved": len(res["items"]), "new": new}
        state["last_tick"] = _now().isoformat()
        _prune(state)
        await asyncio.to_thread(_save, json.dumps(state))      # serialised here in the event-loop thread; only the file write runs in a worker


def _norm(url: str) -> str:
    p = urlparse(url)
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/').lower()}"


def top_feed(tracked_urls: Set[str], limit: int = FEED_SIZE) -> List[Dict[str, Any]]:
    """The best-scoring saved products nobody tracks, in stock, at most two per store, never more than six."""
    limit = min(limit, FEED_SIZE)
    skip = {_norm(u) for u in tracked_urls}
    now = _now()
    ranked = sorted(
        (i for i in list(_load()["items"].values()) if i.get("in_stock") and _norm(i["url"]) not in skip and i.get("price") and _age_days(i, now) <= MAX_AGE_DAYS),
        key=lambda i: (score_item(i, now), i.get("last_seen", "")), reverse=True,
    )
    out: List[Dict[str, Any]] = []
    per_store: Dict[str, int] = {}
    for i in ranked:
        host = i["store_domain"]
        if per_store.get(host, 0) >= PER_STORE_IN_FEED:
            continue
        per_store[host] = per_store.get(host, 0) + 1
        discount = round(100 * (i["compare_at"] - i["price"]) / i["compare_at"]) if i.get("compare_at") and i["compare_at"] > i["price"] else None
        h = i.get("history") or []
        drop = round(100 * (h[-2][1] - h[-1][1]) / h[-2][1]) if len(h) >= 2 and h[-2][1] and h[-1][1] < h[-2][1] else None
        reason = (f"the store lists it {discount}% below its was-price" if discount and discount >= 5 else
                  f"price dropped {drop}% since we last saw it" if drop else
                  "some options are already sold out" if (i.get("sold_out_share") or 0) >= 0.3 else
                  "tagged limited / exclusive by the store" if i.get("tagged_scarce") else "newly published")
        out.append({
            "title": i["title"], "url": i["url"], "image_url": i.get("image_url"), "store_domain": host,
            "price": i["price"], "original_price": i.get("compare_at"), "currency": i["currency"], "in_stock": i.get("in_stock"),
            "published_at": i.get("published_at") or i.get("first_seen"), "discount_percent": discount, "price_drop_percent": drop,
            "reason": reason, "score": score_item(i, now),
        })
        if len(out) >= limit:
            break
    return out


def _age_days(item: Dict[str, Any], now: datetime) -> float:
    published = _parse_dt(item.get("published_at")) or _parse_dt(item.get("first_seen"))
    return max(0.0, (now - published).total_seconds() / 86400) if published else 0.0


def sweep_status() -> Dict[str, Any]:
    state = _load()
    stores = state["stores"]
    return {
        "stores_known": len(_registry_hosts()), "stores_checked": len(stores),
        "with_catalog": sum(1 for s in stores.values() if s.get("kind") in ("shopify", "woocommerce")),
        "products_saved": len(state["items"]), "last_tick": state.get("last_tick"),
    }
