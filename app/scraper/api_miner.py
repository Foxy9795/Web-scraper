"""
API Miner: learn a store's own price endpoint from ONE successful browser visit, then re-read the price over plain HTTP.

A JavaScript storefront renders its price from a JSON call the page makes itself (``/api/product/123``). When a browser tier (Scout, Camoufox, ...) has
already read a product page, the JSON calls it captured are in hand. If exactly one of them states the price we just read, under a price-like key, and
names the same product, that call is a *recipe*: the same GET can be repeated later without a browser, in a fraction of a second. A price tracker reads the
same product URL again and again, so after the first (slow, walled) read every later one is cheap.

Rules (tests/test_api_miner.py), all in the direction of "unknown beats a guess":
* a recipe is mined only when the endpoint is a same-site GET returning JSON, exactly ONE price-like leaf equals the page's price, and the response names
  the product (most of the page title's words, or the product's id from the URL);
* a replay must return JSON again, find a number at the recorded path that is still plausible next to the mined one (0.5x to 2x), and still name the
  product; anything else counts as a failure, and two failures delete the recipe so the cascade goes back to the browser tiers;
* replayed prices carry ``OFFICIAL_API`` provenance only because the store's own page called that endpoint to draw its price; stock stays unknown
  (the endpoint is not read for stock), and the result still passes the trust gate like every other layer;
* recipes live in the data directory, keyed by the exact product URL; no credentials are stored (cookies come from the session jar at replay time).
"""
import json
import logging
import os
import re
import tempfile
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlparse

from app.core.config import settings
from app.scraper.base_parser import ScrapedData

logger = logging.getLogger("pricehound.api_miner")

OFFICIAL_API = "OFFICIAL_API"
LAYER = "L2F_API_RECIPE"
NETWORK_TAG = "application/x-pricehound-network"
_NET_RE = re.compile(r'<script type="' + re.escape(NETWORK_TAG) + r'"(?: data-url="([^"]*)")?>(.*?)</script>', re.S)
_PRICE_KEY = re.compile(r"pric|amount|current|selling|sale|now|final|offer|value|cost", re.I)
_NOT_PRICE_KEY = re.compile(r"list|was|origin|compare|msrp|old|regular|reg_|rrp|tax|ship|install|month|save|discount|percent|saving|unit|per_|cents|minor|max|min|from|to_|range|total|qty|quantity|rating|count", re.I)
_WORD = re.compile(r"[a-z0-9]{3,}")
_STOP = frozenset("the and for with new best buy shop online free store official sale from you your".split())
_LOCK = threading.Lock()
MAX_FAILURES = 2


def embed(pairs: List[Tuple[str, str]]) -> str:
    """The captured (url, body) pairs as script tags appended to a rendered page, so the miner and corroboration can both read them."""
    return "".join(f'<script type="{NETWORK_TAG}" data-url="{u.replace(chr(34), "%22")}">{b.replace("</script", chr(60) + chr(92) + "/script")}</script>' for u, b in pairs if u and b)


def captured(html: str) -> List[Tuple[str, str]]:
    return [(m.group(1) or "", m.group(2)) for m in _NET_RE.finditer(html or "")]


def _title_tokens(title: str) -> List[str]:
    seen, out = set(), []
    for w in _WORD.findall((title or "").lower()):
        if w not in _STOP and w not in seen:
            seen.add(w)
            out.append(w)
    return out[:8]


def _walk(node: Any, path: Tuple = ()) -> Iterator[Tuple[Tuple, Any]]:
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node[:40]):
            yield from _walk(v, path + (i,))
    else:
        yield path, node


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and re.fullmatch(r"\s*[0-9]{1,3}(?:,?[0-9]{3})*(?:\.[0-9]{1,3})?\s*|\s*[0-9]+(?:\.[0-9]{1,3})?\s*", value):
        return float(value.replace(",", ""))
    return None


def _key_of(path: Tuple) -> str:
    return next((str(p) for p in reversed(path) if isinstance(p, str)), "")


def _names_product(body_lower: str, tokens: List[str], product_url: str, xhr_url: str) -> bool:
    if tokens and sum(t in body_lower for t in tokens) / len(tokens) >= 0.6:
        return True
    ids = re.findall(r"[A-Za-z0-9]{6,}", urlparse(product_url).path)
    return any(i.lower() in body_lower or i.lower() in xhr_url.lower() for i in ids[-2:])


def mine(html: str, product_url: str, data: ScrapedData) -> Optional[Dict[str, Any]]:
    """A recipe from the page's captured JSON calls, or None. ``data`` is the price the page was just read as."""
    if not data or not data.price or data.price <= 0 or not data.title:
        return None
    from app.scraper.trust import registrable_site
    site = registrable_site(urlparse(product_url).hostname or "")
    tokens = _title_tokens(data.title)
    found: List[Dict[str, Any]] = []
    for xhr_url, body in captured(html):
        host = (urlparse(xhr_url).hostname or "").lower()
        if "graphql" in urlparse(xhr_url).path.lower():
            continue   # a GraphQL call is a POST with a query in its body: the capture holds no body, so it cannot be repeated as a plain GET
        if not xhr_url.startswith("http") or registrable_site(host) != site:
            continue
        try:
            doc = json.loads(body.replace("<\\/script", "</script"))
        except ValueError:
            continue
        if not _names_product(body.lower(), tokens, product_url, xhr_url):
            continue
        hits = []
        for path, value in _walk(doc):
            num = _number(value)
            key = _key_of(path)
            if num is not None and abs(num - data.price) < 0.005 and _PRICE_KEY.search(key) and not _NOT_PRICE_KEY.search(key):
                hits.append(list(path))
        if len(hits) == 1 and not any(isinstance(step, int) for step in hits[0]):   # "results[0].price" is whatever the endpoint lists first today, not this product
            found.append({"url": xhr_url, "price_path": hits[0]})
    if len(found) != 1:   # no call states the price, or several do: nothing here is unambiguous enough to repeat later
        return None
    return {**found[0], "title_tokens": tokens, "title": data.title[:200], "currency": data.currency, "price": data.price, "mined_at": time.time(), "failures": 0}


# ---- storage ------------------------------------------------------------------------------------------------------------------------------------
def _store_path() -> str:
    return settings.data_file("api_recipes.json")


class StoreUnreadable(RuntimeError):
    """The recipe file exists but cannot be read right now (another process holds it, or it is damaged): nothing may be written over it."""


def _load() -> Dict[str, Any]:
    try:
        with open(_store_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise StoreUnreadable(str(exc)) from exc


def _save(recipes: Dict[str, Any]) -> None:
    path = _store_path()
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(recipes, fh)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def key_for(url: str) -> str:
    return url.split("#", 1)[0]


def remember(product_url: str, recipe: Dict[str, Any]) -> None:
    try:
        with _LOCK:
            recipes = _load()
            recipes[key_for(product_url)] = recipe
            _save(recipes)
    except (StoreUnreadable, OSError) as exc:
        logger.warning("[API Miner] recipe not stored (%s); the existing recipes are left untouched", exc)
        return
    logger.info("[API Miner] recipe stored for %s -> %s", product_url[:90], recipe["url"][:90])


def recipe_for(product_url: str) -> Optional[Dict[str, Any]]:
    try:
        return _load().get(key_for(product_url))
    except StoreUnreadable:
        return None


def _record_failure(product_url: str) -> None:
    try:
        with _LOCK:
            recipes = _load()
            recipe = recipes.get(key_for(product_url))
            if not recipe:
                return
            recipe["failures"] = recipe.get("failures", 0) + 1
            if recipe["failures"] >= MAX_FAILURES:
                del recipes[key_for(product_url)]
                logger.info("[API Miner] recipe dropped after %d failures: %s", MAX_FAILURES, product_url[:90])
            _save(recipes)
    except (StoreUnreadable, OSError) as exc:
        logger.warning("[API Miner] failure not recorded (%s)", exc)


def read_price(recipe: Dict[str, Any], body: str) -> Optional[float]:
    """The price a replayed response states, only when it is still the same product and plausible next to the mined price."""
    try:
        doc = json.loads(body)
    except ValueError:
        return None
    node: Any = doc
    for step in recipe["price_path"]:
        try:
            node = node[step]
        except (KeyError, IndexError, TypeError):
            return None
    price = _number(node)
    if price is None or price <= 0:
        return None
    if not 0.5 * recipe["price"] <= price <= 2.0 * recipe["price"]:
        return None
    if not _names_product(body.lower(), recipe.get("title_tokens") or [], "", recipe["url"]):
        return None
    return price


async def replay(product_url: str, cookies: Optional[Dict[str, str]] = None) -> Optional[ScrapedData]:
    """One plain HTTP GET of the stored endpoint. None when there is no recipe or it no longer holds (the cascade then continues as usual)."""
    recipe = recipe_for(product_url)
    if not recipe:
        return None
    from curl_cffi.requests import AsyncSession
    from app.scraper.browser_identity import CHROME_TARGET
    from app.services.image_resolver import is_safe_url_host_async
    if not await is_safe_url_host_async(recipe["url"]):
        return None
    try:
        async with AsyncSession(impersonate=CHROME_TARGET, timeout=20) as session:
            resp = await session.get(recipe["url"], cookies=cookies or None, headers={"accept": "application/json, text/plain, */*", "referer": product_url}, allow_redirects=False)
    except Exception as exc:
        logger.info("[API Miner] replay of %s failed: %s", recipe["url"][:90], exc)
        _record_failure(product_url)
        return None
    price = read_price(recipe, resp.text) if resp.status_code == 200 else None
    if price is None:
        _record_failure(product_url)
        return None
    return ScrapedData(title=recipe["title"], price=price, currency=recipe["currency"], url=product_url, resolved_url=product_url,
                       resolution_layer=LAYER, price_source=OFFICIAL_API, identity_verified=True, in_stock_known=False)
