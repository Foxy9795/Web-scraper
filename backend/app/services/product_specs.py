"""The full specification list of a product, read from the pages of the stores that sell it, and the side-by-side comparison of two products.

A store page states its specifications in a few common ways, all of which are read here, nothing is invented:
  * schema.org JSON-LD: `additionalProperty` (name/value pairs) and the plain attributes (brand, model, color, weight, size...);
  * two-column tables and definition lists (`<tr><th>Name</th><td>Value</td></tr>`, `<dt>/<dd>`);
  * "Name: value" list items inside a block called specifications / details / features / attributes.
The specs of one product are merged over all its stores' pages (the richest page wins a name, the other stores' values are kept as alternatives); the title adds the figures it states (memory, storage, size) when no page did.
Pages are fetched with the plain URL engine (no browser), a few at a time, and the result is cached on disk for a week.
"""
from __future__ import annotations

import asyncio
import difflib
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from app.core.config import settings
from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.product_specs")

CACHE_SECONDS = 7 * 24 * 3600
CACHE_VERSION = 5          # bump when the extraction rules change, so copies made by older rules are read again
MAX_SPECS = 150
_NOISE_KEYS = {"price", "qty", "quantity", "add to cart", "shipping", "sold by", "availability", "in stock", "sku", "reviews", "rating", "share", "quantity available",
               "your price", "list price", "was", "save", "you save", "subtotal", "delivery", "returns", "seller"}
_BLOCK_HINT = re.compile(r"spec|detail|feature|attribute|tech|overview|product-info|about", re.I)
_lock = asyncio.Lock()


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip(" : \t\r\n")


def normalise_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


_NOISE_KEY_RE = re.compile(r"\b(?:reviews?|ratings?|customer|feedback|best sellers?|asin|date first available|bestseller|questions?|answers?|antenna location|item type name)\b")


def compact_key(name: str) -> str:
    """The name with every separator removed: "Graphics co-processor" and "Graphics Coprocessor" are one specification."""
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def _good_pair(name: str, value: str) -> bool:
    key = normalise_key(name)
    return bool(not _NOISE_KEY_RE.search(key) and 2 <= len(name) <= 60 and key and key not in _NOISE_KEYS and not re.fullmatch(r"[\d\W]+", name) and 0 < len(value) <= 220 and value.lower() != name.lower())


def _ld_products(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "Product" in kinds:
                out.append(node)
            for v in node.values():
                if isinstance(v, (list, dict)):
                    walk(v)

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(script.string or script.get_text() or ""))
        except ValueError:
            continue
    return out


def _quantity(v: Any) -> str:
    if isinstance(v, dict):
        value, unit = v.get("value") or v.get("minValue"), v.get("unitText") or v.get("unitCode") or ""
        return _clean(f"{value} {unit}")
    return _clean(v)


def extract_specs(html: str) -> List[Tuple[str, str]]:
    """Ordered (name, value) specifications stated on one product page."""
    if not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    pairs: List[Tuple[str, str]] = []

    for product in _ld_products(soup):
        for prop in product.get("additionalProperty") or []:
            if isinstance(prop, dict):
                pairs.append((_clean(prop.get("name")), _quantity(prop.get("value"))))
        for key, label in (("brand", "Brand"), ("model", "Model"), ("mpn", "Part number"), ("gtin13", "GTIN"), ("gtin", "GTIN"), ("color", "Colour"), ("material", "Material"),
                           ("size", "Size"), ("weight", "Weight"), ("width", "Width"), ("height", "Height"), ("depth", "Depth"), ("countryOfOrigin", "Country of origin")):
            v = product.get(key)
            if isinstance(v, dict) and key == "brand":
                v = v.get("name")
            if v not in (None, "", []):
                pairs.append((label, _quantity(v)))

    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) == 2:
            pairs.append((_clean(cells[0].get_text(" ")), _clean(cells[1].get_text(" "))))
    for dl in soup.find_all("dl"):
        for dt in dl.find_all("dt"):
            dd = dt.find_next_sibling("dd")
            if dd is not None:
                pairs.append((_clean(dt.get_text(" ")), _clean(dd.get_text(" "))))
    for block in soup.find_all(["div", "section", "ul", "ol"], attrs={"class": _BLOCK_HINT}) + soup.find_all(["div", "section", "ul", "ol"], attrs={"id": _BLOCK_HINT}):
        for li in block.find_all("li", limit=80):
            text = _clean(li.get_text(" "))
            if ":" in text and len(text) <= 200:
                name, _, value = text.partition(":")
                pairs.append((_clean(name), _clean(value)))

    seen: set = set()
    result: List[Tuple[str, str]] = []
    for name, value in pairs:
        name = re.sub(r"[\s\u200b\u200c\u200d\ufeff]+", " ", name.replace("_", " ")).strip()
        value = re.sub(r"[\s\u200b\u200c\u200d\ufeff]+", " ", value).strip()
        if not re.search(r"[A-Za-z0-9]", name):
            continue
        if name.lower() == "brand" and ("&" in value or len(value) > 40):
            continue      # a category or breadcrumb filed under "Brand" is not a brand
        if name.islower():
            name = name[:1].upper() + name[1:]
        key = compact_key(name)
        if key in seen or not _good_pair(name, value):
            continue
        seen.add(key)
        result.append((name, value))
        if len(result) >= MAX_SPECS:
            break
    return result


def specs_from_title(title: str, description: str = "") -> List[Tuple[str, str]]:
    """The figures the title itself states (the same parser the spec monitors use)."""
    from app.services.spec_matcher import extract_specs_from_text
    out: List[Tuple[str, str]] = []
    try:
        for k, v in extract_specs_from_text(title or "", description or "").items():
            if v not in (None, "", [], {}):
                out.append((str(k).replace("_", " ").capitalize(), _clean(v if not isinstance(v, (list, tuple)) else ", ".join(map(str, v)))))
    except Exception as exc:
        logger.debug("title specs: %s", type(exc).__name__)
    return out


def _cache_path() -> Path:
    return Path(settings.data_path("specs_cache.json"))


def _load_cache() -> Dict[str, Any]:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(cache: Dict[str, Any]) -> None:
    try:
        _cache_path().write_text(json.dumps(cache), encoding="utf-8")
    except OSError as exc:
        logger.warning("specs cache not saved: %s", exc)


async def _fetch_html(session: AsyncSession, url: str) -> str:
    from app.scraper.cascade import is_challenge_page
    try:
        r = await session.get(url, timeout=14, allow_redirects=True, headers={"Accept": "text/html,application/xhtml+xml"})
    except Exception as exc:
        logger.debug("specs fetch %s: %s", url, type(exc).__name__)
        return ""
    if r.status_code != 200 or not r.text or is_challenge_page(r.text):
        return ""
    return r.text


MAX_LISTINGS = 20          # every listing may be read, but never more than this
FETCH_CONCURRENCY = 3
ENOUGH_SPECS = 30          # stop reading further stores once this many specs came from at least ENOUGH_PAGES pages
ENOUGH_PAGES = 2


def _domain(url: str) -> str:
    return (url.split("/")[2] if "//" in url else url).removeprefix("www.")


def merge_store_specs(per_store: List[Tuple[str, List[Tuple[str, str]]]]) -> Dict[str, Dict[str, Any]]:
    """Merge the specs of several stores. The store that stated the most specs (the most complete page) is the most reliable and wins a name; a store that states a
    name the others lack fills the gap, and a different value from another store is kept in `alt` ([{value, source}]) so nothing is silently dropped."""
    merged: Dict[str, Dict[str, Any]] = {}
    for domain, found in sorted(per_store, key=lambda item: -len(item[1])):
        for name, value in found:
            key = compact_key(name)
            hit = merged.get(key)
            if hit is None:
                merged[key] = {"name": name, "value": value, "source": domain}
            elif hit["source"] != domain and not _values_equal(hit["value"], value) and all(x["source"] != domain for x in hit.get("alt", [])):
                hit.setdefault("alt", []).append({"value": value, "source": domain})
    return merged


def _finish(product: Any, merged: Dict[str, Dict[str, Any]], sources: List[str]) -> Dict[str, Any]:
    for name, value in specs_from_title(product.title, getattr(product, "description", "") or ""):
        merged.setdefault(compact_key(name), {"name": name, "value": value, "source": "the title"})
    for name, value in (("Brand", getattr(product, "brand", None)), ("Category", getattr(product, "category", None)), ("Part number", getattr(product, "mpn", None)), ("GTIN", getattr(product, "gtin", None))):
        if value:
            merged.setdefault(compact_key(name), {"name": name, "value": _clean(value), "source": "the product record"})
    return {"v": CACHE_VERSION, "at": time.time(), "title": product.title, "specs": list(merged.values())[:MAX_SPECS + 20], "sources": sources}


async def product_specs(product: Any, force: bool = False) -> Dict[str, Any]:
    """{specs: [{name, value, source, alt?}], sources: [domains read], read_at} for one product (with its `listings` loaded), cached for a week.
    Reads store pages over the network when the cache is stale or `force`; to compare from stored data only, use `get_product_specs`."""
    async with _lock:
        cache = _load_cache()
    entry = cache.get(str(product.id))
    if entry and not force and entry.get("v") == CACHE_VERSION and time.time() - entry.get("at", 0) < CACHE_SECONDS and entry.get("title") == product.title:
        return entry
    listings = sorted(
        [l for l in product.listings if l.url],
        key=lambda l: (l.in_stock is False, l.current_price is None),
    )[:MAX_LISTINGS]
    per_store: List[Tuple[str, List[Tuple[str, str]]]] = []
    sources: List[str] = []
    sem = asyncio.Semaphore(FETCH_CONCURRENCY)

    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        async def read(listing: Any) -> Tuple[str, List[Tuple[str, str]]]:
            async with sem:
                return _domain(listing.url), extract_specs(await _fetch_html(session, listing.url))

        for i in range(0, len(listings), FETCH_CONCURRENCY):       # waves, so the loop can stop once enough was found
            for domain, found in await asyncio.gather(*(read(l) for l in listings[i:i + FETCH_CONCURRENCY])):
                if found:
                    per_store.append((domain, found))
                    if domain not in sources:
                        sources.append(domain)
            if len(per_store) >= ENOUGH_PAGES and len(merge_store_specs(per_store)) >= ENOUGH_SPECS:
                break
    entry = _finish(product, merge_store_specs(per_store), sources)
    async with _lock:
        cache = _load_cache()
        cache[str(product.id)] = entry
        _save_cache(cache)
    try:      # additive archive hook: have the archive writer rewrite specs.json from the cache (queued on the loop; never raises)
        from app.services import archive_hooks
        archive_hooks.note_specs(product.id)
    except Exception:
        logger.debug("archive specs hook failed", exc_info=True)
    return entry


def _archive_dir() -> Path:
    return Path(settings.data_path("extension_pages", ".keep")).parent


def _url_key(url: str) -> str:
    return re.sub(r"^https?://(?:www\.)?", "", (url or "").split("#")[0].split("?")[0]).rstrip("/").lower()


def specs_from_archive(product: Any) -> Tuple[List[Tuple[str, List[Tuple[str, str]]]], List[str]]:
    """Specs read from the stored copies of the pages the owner's browser sent (newest first), for this product's listings. No network."""
    wanted = {_url_key(l.url): l.url for l in product.listings if getattr(l, "url", None)}
    per_store: List[Tuple[str, List[Tuple[str, str]]]] = []
    sources: List[str] = []
    try:
        files = sorted(_archive_dir().glob("*.html"), key=lambda f: f.stat().st_mtime, reverse=True)
    except OSError:
        return per_store, sources
    done: set = set()
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m = re.match(r"<!-- source: (\S+) -->\n", text)
        if not m:
            continue
        key = _url_key(m.group(1))
        if key not in wanted or key in done:
            continue
        done.add(key)
        found = extract_specs(text[m.end():])
        if found:
            domain = _domain(wanted[key])
            per_store.append((domain, found))
            if domain not in sources:
                sources.append(domain)
    return per_store, sources


async def get_product_specs(product: Any, refresh: bool = False) -> Dict[str, Any]:
    """The function the compare endpoint should call. Default: specs from STORED data only (the disk cache of an earlier read, whatever its age, else the archived
    pages, plus the title and the product record), never a network read. `refresh=True` re-reads the store pages. The result has `from_stored` and
    `needs_fetch` (True when no store page has ever been read for this product, so the UI can offer a refresh)."""
    if refresh:
        entry = await product_specs(product, force=True)
        return {**entry, "from_stored": False, "needs_fetch": False}
    async with _lock:
        cache = _load_cache()
    entry = cache.get(str(product.id))
    if entry and entry.get("specs"):
        stale = entry.get("v") != CACHE_VERSION or time.time() - entry.get("at", 0) >= CACHE_SECONDS or entry.get("title") != product.title
        return {**entry, "from_stored": True, "stale": stale, "needs_fetch": not entry.get("sources")}
    per_store, sources = specs_from_archive(product)
    built = _finish(product, merge_store_specs(per_store), sources)
    return {**built, "from_stored": True, "stale": False, "needs_fetch": not sources}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------
# Value comparison
# ---------------------------------------------------------------------------------------------------------------------------------------------------------

# unit -> (dimension, factor to the dimension's base unit)
_UNITS: Dict[str, Tuple[str, float]] = {}


def _add_units(dim: str, table: Dict[str, float]) -> None:
    for name, factor in table.items():
        _UNITS[name] = (dim, factor)


_add_units("mass", {"mg": 0.001, "g": 1.0, "gram": 1.0, "grams": 1.0, "gm": 1.0, "kg": 1000.0, "kgs": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0,
                    "lb": 453.59237, "lbs": 453.59237, "pound": 453.59237, "pounds": 453.59237, "oz": 28.349523, "ounce": 28.349523, "ounces": 28.349523})
_add_units("length", {"mm": 1.0, "millimeter": 1.0, "millimeters": 1.0, "millimetre": 1.0, "millimetres": 1.0, "cm": 10.0, "centimeter": 10.0, "centimeters": 10.0,
                      "centimetre": 10.0, "centimetres": 10.0, "m": 1000.0, "meter": 1000.0, "meters": 1000.0, "metre": 1000.0, "metres": 1000.0, "km": 1e6,
                      "in": 25.4, "inch": 25.4, "inches": 25.4, '"': 25.4, "ft": 304.8, "foot": 304.8, "feet": 304.8, "'": 304.8})
_add_units("volume", {"ml": 1.0, "milliliter": 1.0, "milliliters": 1.0, "millilitre": 1.0, "millilitres": 1.0, "l": 1000.0, "liter": 1000.0, "liters": 1000.0,
                      "litre": 1000.0, "litres": 1000.0, "cl": 10.0, "floz": 29.57353, "gal": 3785.41178, "gallon": 3785.41178, "gallons": 3785.41178})
_add_units("power", {"mw": 0.001, "w": 1.0, "watt": 1.0, "watts": 1.0, "kw": 1000.0})
_add_units("data", {"b": 1.0, "byte": 1.0, "bytes": 1.0, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "pb": 1e15, "kib": 1024.0, "mib": 1024.0 ** 2, "gib": 1024.0 ** 3, "tib": 1024.0 ** 4})
_add_units("frequency", {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9})
_add_units("time", {"ms": 0.001, "s": 1.0, "sec": 1.0, "secs": 1.0, "second": 1.0, "seconds": 1.0, "min": 60.0, "mins": 60.0, "minute": 60.0, "minutes": 60.0,
                    "hr": 3600.0, "hrs": 3600.0, "hour": 3600.0, "hours": 3600.0, "day": 86400.0, "days": 86400.0})
_add_units("count", {"count": 1.0, "ct": 1.0, "pack": 1.0, "pk": 1.0, "pcs": 1.0, "pc": 1.0, "piece": 1.0, "pieces": 1.0, "unit": 1.0, "units": 1.0, "each": 1.0, "pair": 1.0, "pairs": 1.0})
_add_units("charge", {"mah": 1.0, "ah": 1000.0})
_add_units("energy", {"wh": 1.0, "kwh": 1000.0})
_add_units("voltage", {"v": 1.0, "volt": 1.0, "volts": 1.0, "mv": 0.001})
_add_units("current", {"ma": 0.001, "a": 1.0, "amp": 1.0, "amps": 1.0})
_add_units("percent", {"%": 1.0, "percent": 1.0})
_add_units("pixels", {"px": 1.0, "pixel": 1.0, "pixels": 1.0, "mp": 1e6, "mpx": 1e6, "megapixel": 1e6, "megapixels": 1e6})

_NUM_UNIT_RE = re.compile(r"(?<![A-Za-z0-9_.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:(?P<gap>\s*)(?P<unit>fl\.?\s?oz\b|(?!(?:x|by)\b)[A-Za-z]+\b|[\"'%]))?")
_FILLER = re.compile(r"\b(?:approx|approximately|about|around|circa|ca|up to|max|maximum|typically)\b\.?", re.I)
_REL_TOL = 0.005       # 0.5 %: 800 g == 0.8 kg, but 800 g != 578 g and 1 != 0.1


def parse_numbers(text: str) -> Tuple[List[Tuple[str, float, str]], str]:
    """The (dimension, value in the dimension's base unit, display unit) of every figure in the text, and the text left after removing those figures.
    A figure glued to letters ("12700H", "i7") is part of a name, not a quantity, and stays in the remainder; an unknown unit word is kept as its own dimension."""
    figures: List[Tuple[str, float, str]] = []
    spans: List[Tuple[int, int]] = []
    remainder: List[str] = []
    last = 0
    text = text or ""
    for m in _NUM_UNIT_RE.finditer(text):
        raw_unit = (m.group("unit") or "")
        unit = re.sub(r"[\s.]", "", raw_unit.lower())
        glued = m.group("gap") == "" and raw_unit not in ("", '"', "'", "%") and unit not in _UNITS
        if glued:
            continue
        # a unit-less "cm" style token directly after digits is fine; "5-10": the hyphen is not part of the number
        value = float(m.group(1).replace(",", ""))
        if unit in _UNITS:
            dim, factor = _UNITS[unit]
            figures.append((dim, value * factor, unit))
        elif unit:
            figures.append(("u:" + unit, value, unit))
        else:
            figures.append(("", value, ""))
        remainder.append(text[last:m.start()])
        spans.append((m.start(), m.end()))
        last = m.end()
    remainder.append(text[last:])
    # "350 x 240 x 20 mm": the unit stated once at the end belongs to every figure of the chain
    for i in range(len(figures) - 2, -1, -1):
        dim, value, unit = figures[i]
        if dim == "" and figures[i + 1][0] not in ("", "percent") and re.fullmatch(r"\s*(?:x|×|by|to|-|–|/)\s*", text[spans[i][1]:spans[i + 1][0]], re.I):
            nd, _, nu = figures[i + 1]
            factor = _UNITS[nu][1] if nu in _UNITS else 1.0
            figures[i] = (nd, value * factor, nu)
    rest = _FILLER.sub(" ", " ".join(remainder))
    return figures, normalise_key(rest)


def _close(x: float, y: float) -> bool:
    return abs(x - y) <= _REL_TOL * max(abs(x), abs(y)) or abs(x - y) < 1e-9


def _values_equal(a: str, b: str) -> bool:
    """Same value? Numbers are compared as numbers (after unit conversion, 0.5 % tolerance): '1 count' != '0.1 count', '800 g' != '578 g', '0.8 kg' == '800 g'.
    The words around the figures must also agree. Text without figures falls back to a close-spelling match."""
    fa, ra = parse_numbers(a)
    fb, rb = parse_numbers(b)
    if not fa and not fb:
        na, nb = normalise_key(a), normalise_key(b)
        return na == nb or (bool(na) and bool(nb) and difflib.SequenceMatcher(None, na, nb).ratio() >= 0.92)
    if len(fa) != len(fb) or not fa:
        return False
    for (da, va, _), (db, vb, _) in zip(fa, fb):
        if da != db and not (da == "" or db == ""):
            return False
        if not _close(va, vb):
            return False
    return ra == rb or difflib.SequenceMatcher(None, ra, rb).ratio() >= 0.85


def compare_summary(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    return {"compared": sum(1 for r in rows if r["a"] is not None and r["b"] is not None), "different": sum(1 for r in rows if r["same"] is False),
            "same": sum(1 for r in rows if r["same"] is True), "only_a": sum(1 for r in rows if r["b"] is None), "only_b": sum(1 for r in rows if r["a"] is None)}


def align_specs(a: List[Dict[str, str]], b: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Rows for every specification of either product, matched by name (exact, then a close spelling):
    {name, a, b, same, status, a_source, b_source}. `same` is True/False when both state it, None otherwise; `status` is 'same' | 'different' | 'only_a' | 'only_b',
    so the frontend's "only differences" toggle can hide every row whose status is 'same'."""
    rows: List[Dict[str, Any]] = []
    b_left = list(b)
    for item in a:
        key = compact_key(item["name"])
        match = next((x for x in b_left if compact_key(x["name"]) == key), None)
        if match is None:
            close = difflib.get_close_matches(key, [compact_key(x["name"]) for x in b_left], n=1, cutoff=0.86)
            match = next((x for x in b_left if close and compact_key(x["name"]) == close[0]), None)
        if match is not None:
            b_left.remove(match)
        same = _values_equal(item["value"], match["value"]) if match else None
        rows.append({"name": item["name"], "a": item["value"], "b": match["value"] if match else None, "same": same,
                     "status": "only_a" if match is None else ("same" if same else "different"),
                     "a_source": item.get("source"), "b_source": match.get("source") if match else None})
    for item in b_left:
        rows.append({"name": item["name"], "a": None, "b": item["value"], "same": None, "status": "only_b", "a_source": None, "b_source": item.get("source")})
    # rows both products state first (differences before equal ones), then the ones only one states
    rows.sort(key=lambda r: (r["a"] is None or r["b"] is None, r["same"] is True))
    return rows
