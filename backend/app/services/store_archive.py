"""Permanent per-store archive: every page reading from every website, kept as plain labelled files on this computer.

Tree (under DATA_DIR/store_archive):
    README.md, INDEX.json, SOURCES.json
    <domain>/
        store.json         name, country, registry group, latest outcome + failure reason / wall type, layer that worked,
                           discovery methods, every outcome over time, which source files the data came from, source
                           ("pages_only" when only raw pages were saved for the store)
        readings.jsonl     append-only: one line per page reading (time, url, title, price, original price, currency, layer, source, class, run)
        pages/             raw pages (gzip, by content hash) + index.json -- only when raw pages exist; nothing is invented
        products/<product-key>/
            product.json   identity + first/last seen + latest usable reading (+ latest excluded reading, with the reason)
            readings.jsonl that product's reading history on this store

product-key = the URL hash (8 hex of the canonical URL): one page, one folder, however its title reads on each run. gtin / mpn /
title are kept inside product.json, never in the key. A block / challenge page title ("Access Denied", "Just a moment...") is
not a title: it is kept on the reading as it was read, but never used for a folder, a product title or a group.
Readings keep the exact value they were read with. Derived views (usable price, currency_display / currency_note,
price_status) are computed when read; they are never written back over a reading.
Sources (coverage run files, owner-browser files, tracked-product price history) are only ever read, never altered.
Every JSON file carries schema_version; writes are atomic (temp, fsync, rename); re-running an import changes nothing.
Cross-store grouping of the same product lives in services/product_groups.py (DATA_DIR/product_groups).
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import parse_qsl, urlsplit

from app.services.product_archive import (  # read-only use of the tracked-product archive helpers
    atomic_write_bytes,
    atomic_write_json,
    read_json,
    read_jsonl,
    write_json_if_changed,
)

SCHEMA_VERSION = 1
MAX_PATH = 195                       # Windows MAX_PATH is 260; stay well under it
_LOCK = threading.RLock()
_ID_QUERY_KEYS = ("id", "pid", "sku", "product", "productid", "product_id", "item", "itemid", "variant", "p")

# Pages that announce a block / challenge instead of a product. Their titles identify nothing.
_BLOCK_TITLE_RE = re.compile(
    r"^\s*(access denied|just a moment|attention required|bot detected|robot check|are you a (human|robot)|human verification|"
    r"pardon our interruption|help us verify|verify you are human|please verify|captcha|403 forbidden|404 not found|page not found|"
    r"forbidden|untitled|default title|sorry, you have been blocked|request unsuccessful|security check)",
    re.I,
)
# Price classes that count as a price (verified or corroborated); DOM_ONLY is a single-source read and is labelled so.
VERIFIED_CLASSES = {"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "TRACKED"}
SINGLE_SOURCE_CLASSES = {"DOM_ONLY"}

README_TEXT = """# PriceHound store archive

Every page reading PriceHound ever took from every website, kept on this computer, one folder per store.
Source run files are only read, never changed. Re-importing is safe: nothing is duplicated.
Rebuild / extend any time: `python tools/archive_coverage_runs.py` (from backend/).

    INDEX.json          one row per store: domain, name, country, latest outcome, readings, products, last_seen, pages_only
    SOURCES.json        every run file imported: path, sha256, size, rows, readings added (duplicates of an identical file are skipped)
    <domain>/
        store.json      name, country, registry group, latest outcome, failure reason / wall type, layer that worked,
                        discovery methods, all outcomes over time, source files, source ("pages_only" = raw pages only)
        readings.jsonl  append-only; one JSON per line: id, ts, time_basis, url, product_key, title, price, original_price,
                        currency, in_stock, layer, source, class, run_id, source_file, origin
        pages/          raw pages (gzip, named by content hash) and index.json (only where raw pages exist)
        products/<product-key>/
            product.json, readings.jsonl     the same store's history for one page (key = 8 hex of the page URL)

product-key: the 8-hex hash of the page's canonical URL (the title is not part of the key).
`time_basis` says where a time came from: "row" (the source row carried it), "file_mtime" (the run file's modification time).
Derived fields, computed when read and never written over a reading: price_status (verified | single_source | excluded, with
the reason), currency_display / currency_note (a malformed label is shown as probably-X with a note; the stored label stays).
Cross-store views of the same product: ../product_groups/ (see its README.md).
"""


# ----------------------------------------------------------------------------- locations
def archive_root() -> Path:
    from app.core.config import settings
    return Path(settings.DATA_DIR) / "store_archive"


def norm_domain(domain: Any) -> str:
    d = str(domain or "").strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0].split(":")[0]
    d = d.removeprefix("www.")
    return d


def domain_dirname(domain: Any) -> str:
    d = re.sub(r"[^a-z0-9.-]+", "-", norm_domain(domain)).strip("-.")[:45].strip("-.")
    return d or "unknown-store"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def iso(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    return str(value)


# ----------------------------------------------------------------------------- identity
def canonical_url(url: Any) -> str:
    """host + path (+ id-like query keys), no scheme/www/tracking: the same page reads the same however it was linked."""
    try:
        parts = urlsplit(str(url or "").strip())
    except ValueError:
        return str(url or "").strip().lower()
    host = (parts.netloc or "").lower().removeprefix("www.")
    path = re.sub(r"/+$", "", parts.path or "")
    keep = sorted((k.lower(), v) for k, v in parse_qsl(parts.query, keep_blank_values=False) if k.lower() in _ID_QUERY_KEYS)
    q = "&".join(f"{k}={v}" for k, v in keep)
    from app.services.store_registry import ikea_reshop_offer_fragment
    fragment = ikea_reshop_offer_fragment(parts)
    return f"{host}{path}" + (f"?{q}" if q else "") + (f"#{fragment}" if fragment else "")


def url_hash(url: Any) -> str:
    return hashlib.sha1(canonical_url(url).encode("utf-8", "replace")).hexdigest()[:8]


def clean_page_title(title: Any) -> Optional[str]:
    """The page's own title, or None when it is empty or a block / challenge page's title."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if not t or _BLOCK_TITLE_RE.search(t):
        return None
    return t[:400]


def title_slug(title: Any, maxlen: int = 28) -> str:
    words = re.findall(r"[a-z0-9]+", str(title or "").lower())
    out = ""
    for w in words:
        nxt = (out + "-" + w) if out else w
        if len(nxt) > maxlen:
            break
        out = nxt
    return out or (words[0][:maxlen] if words else "untitled")


def clean_gtin(raw: Any) -> Optional[str]:
    try:
        from app.services.gtin import valid_gtin
        g = valid_gtin(None if raw is None else str(raw))
    except Exception:
        return None
    return g.zfill(14) if g else None


def clean_mpn(raw: Any) -> Optional[str]:
    try:
        from app.services.product_identity import normalize_mpn
        return normalize_mpn(None if raw is None else str(raw))
    except Exception:
        return None


def product_key(gtin: Any = None, mpn: Any = None, title: Any = None, url: Any = None) -> str:
    """The folder key of a product on one store: the URL hash. Only a row without any URL falls back to its identifiers."""
    if url:
        return url_hash(url)
    g = clean_gtin(gtin)
    if g:
        return f"gtin-{g}"
    m = clean_mpn(mpn)
    if m:
        return f"mpn-{m[:30].lower()}"
    return f"{title_slug(title)}-{hashlib.sha1(str(title or '').encode('utf-8', 'replace')).hexdigest()[:8]}"


def _to_float(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def reading_id(domain: str, url: str, price: Optional[float], currency: Optional[str], cls: Any, layer: Any, title: Any, seconds: Any, ts: Optional[str]) -> str:
    raw = "|".join(str(x) for x in (norm_domain(domain), canonical_url(url), price, currency, cls, layer, title, seconds, ts or ""))
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]


def make_reading(domain: str, url: str, *, title: Any = None, price: Any = None, original_price: Any = None, currency: Any = None,
                 in_stock: Any = None, layer: Any = None, source: Any = None, cls: Any = None, identity_verified: Any = None,
                 condition: Any = None, corroboration: Any = None, seconds: Any = None, failure: Any = None, gtin: Any = None,
                 mpn: Any = None, ts: Optional[str] = None, time_basis: str = "row", run_id: Optional[str] = None,
                 source_file: Optional[str] = None, origin: str = "live", tracked_product_id: Optional[int] = None,
                 dedupe_on_time: Optional[bool] = None, id_title: Any = None) -> Dict[str, Any]:
    """`id_title` only feeds the reading id (rows written before a label was corrected keep their id, so re-imports never duplicate)."""
    price_f = _to_float(price)
    cur = str(currency).upper() if currency else None
    title_s = (str(title).strip()[:400] if title else None) or None
    id_s = (str(id_title).strip()[:400] if id_title else None) or title_s
    if dedupe_on_time is None:
        dedupe_on_time = time_basis == "row"
    row = {
        "schema_version": SCHEMA_VERSION,
        "id": reading_id(domain, url, price_f, cur, cls, layer, id_s, seconds, ts if dedupe_on_time else None),
        "ts": ts or now_iso(), "time_basis": time_basis,
        "domain": norm_domain(domain), "url": str(url or ""),
        "product_key": product_key(gtin, mpn, title_s, url),
        "title": title_s, "price": price_f, "original_price": _to_float(original_price), "currency": cur,
        "in_stock": in_stock if isinstance(in_stock, bool) else None,
        "condition": condition or None, "layer": layer or None, "source": source or None, "class": cls or None,
        "identity_verified": identity_verified if isinstance(identity_verified, bool) else None,
        "corroboration": corroboration or None, "seconds": _to_float(seconds), "failure": failure or None,
        "gtin": clean_gtin(gtin), "mpn": clean_mpn(mpn),
        "run_id": run_id, "source_file": source_file, "origin": origin,
    }
    if title_s and not clean_page_title(title_s):
        row["title_status"] = "block_page"            # the title is kept as read; it names a block page, not the product
    if tracked_product_id is not None:
        row["tracked_product_id"] = int(tracked_product_id)
    return row


# ----------------------------------------------------------------------------- price + currency (read-time views)
def price_status(row: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """('verified' | 'single_source' | 'excluded' | 'no_price', reason). Only verified / single_source readings feed lows, highs, tables."""
    if row.get("price") is None:
        return "no_price", None
    cls = row.get("class")
    if cls in VERIFIED_CLASSES:
        return "verified", None
    if cls in SINGLE_SOURCE_CLASSES:
        return "single_source", None
    if cls == "WRONG":
        return "excluded", "class WRONG: this reading was judged wrong"
    if cls == "OUT_OF_STOCK":
        return "excluded", "out of stock: not a buyable price"
    if cls == "NOT_A_PRODUCT":
        return "excluded", "the page was not a product page"
    if cls is None:
        return "excluded", "no verification class recorded for this reading"
    return "excluded", f"class {cls} is not a verified price"


USABLE_STATUSES = ("verified", "single_source")


def _iso_currencies() -> set:
    try:
        from moneyed import CURRENCIES
        return set(CURRENCIES.keys())
    except Exception:
        return set()


_ISO = _iso_currencies()


def currency_display(currency: Any, url: Any = None, domain: Any = None) -> Tuple[Optional[str], Optional[str]]:
    """(display code, note) for a stored currency label. The stored label is never rewritten; malformed labels are explained."""
    c = str(currency or "").strip()
    if not c:
        return None, None
    if c in _ISO:
        return c, None
    u = str(url or "").lower()
    d = norm_domain(domain)
    if c == "USD,USD":
        return "USD", "label 'USD,USD' is duplicated; shown as USD"
    if c == "USX":
        if "/ae/" in u:
            return "AED", "label 'USX' is malformed; the URL path /AE/ suggests AED: probably AED, unconfirmed"
        return None, "label 'USX' is malformed and cannot be read"
    if c == "RS.":
        if d.endswith(".in") or "/in/" in u:
            return "INR", "label 'RS.' is malformed; the domain suggests INR: probably INR, unconfirmed"
        return None, "label 'RS.' is malformed and cannot be read"
    return None, f"unrecognised currency label '{c}'"


def annotate_reading(row: Dict[str, Any]) -> Dict[str, Any]:
    """A copy of a reading with the read-time fields added. The stored row is not changed."""
    out = dict(row)
    status, reason = price_status(row)
    out["price_status"] = status
    out["price_excluded_reason"] = reason
    disp, note = currency_display(row.get("currency"), row.get("url"), row.get("domain"))
    out["currency_display"] = disp
    out["currency_note"] = note
    return out


# ----------------------------------------------------------------------------- paths (length-safe)
def store_dir(domain: Any, root: Optional[Path] = None) -> Path:
    return Path(root or archive_root()) / domain_dirname(domain)


def product_dir_for(domain: Any, key: str, root: Optional[Path] = None) -> Path:
    """products/<key>; a key whose full path would be too long falls back to a hash name (product.json keeps the real key)."""
    sd = store_dir(domain, root)
    name = key
    if len(str(sd)) + len("/products/") + len(name) + len("/readings.jsonl") > MAX_PATH:
        name = hashlib.sha1(key.encode()).hexdigest()[:16]
    return sd / "products" / name


# ----------------------------------------------------------------------------- append helpers
def _append_lines(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    needs_nl = False
    try:
        if path.exists() and path.stat().st_size:
            with open(path, "rb") as fh:
                fh.seek(-1, os.SEEK_END)
                needs_nl = fh.read(1) != b"\n"            # heal a torn last line from a crash
    except OSError:
        pass
    payload = "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        if needs_nl:
            fh.write("\n")
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())


def _read_ids(path: Path) -> set:
    return {r.get("id") for r in read_jsonl(path) if r.get("id")}


def _later(a: Optional[str], b: Optional[str]) -> bool:
    """True when time a is after time b (strings are ISO; compare parsed so offsets do not matter)."""
    pa, pb = _parse(a), _parse(b)
    if pa is None:
        return False
    return pb is None or pa > pb


def _parse(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


_MIN_T = datetime.min.replace(tzinfo=timezone.utc)
_MAX_T = datetime.max.replace(tzinfo=timezone.utc)


# ----------------------------------------------------------------------------- product documents
def product_doc(domain: str, key: str, rows: List[Dict[str, Any]], folder: str) -> Dict[str, Any]:
    """product.json derived from ALL of the product's readings (pure: the same rows always give the same document)."""
    rows = sorted(rows, key=lambda r: (_parse(r.get("ts")) or _MIN_T, str(r.get("id") or "")))
    titles: List[str] = []
    for r in rows:
        t = clean_page_title(r.get("title")) if r.get("origin") != "tracked" else None
        if t and t not in titles:
            titles.append(t)
    titles = titles[-8:]
    urls: List[str] = []
    for r in rows:
        if r.get("url") and r["url"] not in urls:
            urls.append(r["url"])
    urls = urls[:12]
    usable = [r for r in rows if r.get("price") is not None and price_status(r)[0] in USABLE_STATUSES]
    excluded = [r for r in rows if r.get("price") is not None and price_status(r)[0] == "excluded"]
    latest_u = usable[-1] if usable else None
    latest_x = excluded[-1] if excluded and (latest_u is None or _later(excluded[-1].get("ts"), latest_u.get("ts"))) else None
    # latest = the newest usable price; with none, the newest row only when it carries no price (an excluded price is never shown as latest)
    latest = latest_u or (rows[-1] if rows and rows[-1].get("price") is None else None)
    keep = ("ts", "price", "original_price", "currency", "in_stock", "url", "layer", "class", "run_id")

    def slim(r: Dict[str, Any]) -> Dict[str, Any]:
        s = {k: r.get(k) for k in keep}
        disp, note = currency_display(r.get("currency"), r.get("url"), r.get("domain"))
        s.update({"title": clean_page_title(r.get("title")) if r.get("origin") != "tracked" else None,
                  "currency_display": disp, "currency_note": note, "price_status": price_status(r)[0]})
        return s

    latest_slim = slim(latest) if latest else None
    excluded_slim = None
    if latest_x:
        excluded_slim = {**slim(latest_x), "price_excluded_reason": price_status(latest_x)[1]}
    times = [r["ts"] for r in rows if r.get("ts")]
    tracked = None
    for r in rows:
        if r.get("tracked_product_id") is not None:
            tracked = r["tracked_product_id"]
    gtin = next((r.get("gtin") for r in rows if r.get("gtin")), None)
    mpn = next((r.get("mpn") for r in rows if r.get("mpn")), None)
    title = titles[-1] if titles else None
    return {
        "schema_version": SCHEMA_VERSION, "product_key": key, "domain": norm_domain(domain),
        "title": title, "label": title_slug(title) if title else None, "titles": titles, "urls": urls,
        "gtin": gtin, "mpn": mpn, "tracked_product_id": tracked,
        "first_seen": min(times, key=lambda t: _parse(t) or _MAX_T) if times else None,
        "last_seen": max(times, key=lambda t: _parse(t) or _MIN_T) if times else None,
        "reading_count": len(rows), "latest": latest_slim, "latest_excluded": excluded_slim,
        "folder": folder, "updated_at": now_iso(),
    }


def _write_product_json(domain: str, key: str, root: Path) -> None:
    """Rebuild product.json from the product's own readings.jsonl (called after readings are appended)."""
    pdir = product_dir_for(domain, key, root)
    rows = read_jsonl(pdir / "readings.jsonl")
    write_json_if_changed(pdir / "product.json", product_doc(domain, key, rows, pdir.name))


def append_readings(rows: Iterable[Dict[str, Any]], root: Optional[Path] = None) -> Dict[str, int]:
    """Append readings (de-duplicated by id) to each store's readings.jsonl and each product's readings.jsonl. Returns counts."""
    root = Path(root or archive_root())
    by_domain: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        if r and r.get("domain") and r.get("url"):
            by_domain.setdefault(r["domain"], []).append(r)
    added = 0
    seen_dupes = 0
    with _LOCK:
        for domain, drows in by_domain.items():
            sdir = store_dir(domain, root)
            spath = sdir / "readings.jsonl"
            known = _read_ids(spath)
            fresh = []
            for r in drows:
                if r["id"] in known:
                    seen_dupes += 1
                    continue
                known.add(r["id"])
                fresh.append(r)
            if not fresh:
                continue
            _append_lines(spath, fresh)
            by_key: Dict[str, List[Dict[str, Any]]] = {}
            for r in fresh:
                by_key.setdefault(r["product_key"], []).append(r)
            for key, krows in by_key.items():
                _append_lines(product_dir_for(domain, key, root) / "readings.jsonl", krows)
                _write_product_json(domain, key, root)
            added += len(fresh)
    return {"added": added, "duplicates": seen_dupes}


# ----------------------------------------------------------------------------- store.json
_WALL_FAILURES = {"CAPTCHA_TRIGGERED", "WAF_CHALLENGE_BLOCKED", "BLOCKED", "WAF_BLOCKED", "BOT_DETECTED"}
_OK_CLASSES = {"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY"}


def make_outcome(domain: str, *, run_id: str, ts: Optional[str], time_basis: str, outcome: Any, discovery: Any = None, pages: int = 0,
                 priced: int = 0, failure: Any = None, wall: Any = None, layers: Optional[Dict[str, int]] = None, source_file: Optional[str] = None,
                 key: Optional[str] = None, counted: bool = True, name: Any = None, country: Any = None, group: Any = None) -> Dict[str, Any]:
    return {"key": key or f"{run_id}", "run_id": run_id, "ts": ts, "time_basis": time_basis, "outcome": outcome or None,
            "discovery": discovery or None, "pages": pages, "priced_pages": priced, "failure": failure or None,
            "wall_type": wall or None, "layers": layers or {}, "source_file": source_file, "counted": counted,
            "_name": name, "_country": country, "_group": group}


def _registry_info(domain: str) -> Dict[str, Any]:
    try:
        from app.services.store_registry import find_store_by_domain
        s = find_store_by_domain(domain) or {}
    except Exception:
        s = {}
    c = s.get("country")
    tier = s.get("tier")
    grp = s.get("group") or (str(getattr(tier, "value", tier)) if tier is not None else None)
    return {"name": s.get("name"), "country": getattr(c, "value", c) if c is not None else None, "registry_group": grp}


def update_store(domain: str, outcomes: List[Dict[str, Any]], reading_total: int, source_rows: Dict[str, int], root: Optional[Path] = None) -> bool:
    """Merge outcomes (keyed, so repeats add nothing) into <domain>/store.json and recompute the 'latest' / 'worked' fields."""
    root = Path(root or archive_root())
    path = store_dir(domain, root) / "store.json"
    with _LOCK:
        old = read_json(path, {}) or {}
        reg = _registry_info(domain)
        by_key = {o["key"]: o for o in old.get("outcomes", []) if isinstance(o, dict) and o.get("key")}
        name, country, group = old.get("name"), old.get("country"), old.get("registry_group")
        for o in outcomes:
            o = dict(o)
            name = name or o.pop("_name", None) or reg["name"]
            country = country or o.pop("_country", None) or reg["country"]
            group = group or o.pop("_group", None) or reg["registry_group"]
            for k in ("_name", "_country", "_group"):
                o.pop(k, None)
            by_key.setdefault(o["key"], o)
        name = name or reg["name"]
        country = country or reg["country"]
        group = group or reg["registry_group"]
        allo = sorted(by_key.values(), key=lambda o: ((_parse(o.get("ts")) or _MIN_T), str(o.get("key"))))
        counted = [o for o in allo if o.get("counted", True)] or allo
        latest = counted[-1] if counted else None
        # layers_worked is recomputed from outcomes (idempotent), not accumulated
        worked: Dict[str, int] = {}
        for o in allo:
            if o.get("priced_pages"):
                for layer, n in (o.get("layers") or {}).items():
                    worked[layer] = worked.get(layer, 0) + int(n)
        last_ok = next((o for o in reversed(counted) if o.get("priced_pages")), None)
        layer_that_worked = None
        if last_ok and last_ok.get("layers"):
            layer_that_worked = max(last_ok["layers"].items(), key=lambda kv: kv[1])[0]
        elif worked:
            layer_that_worked = max(worked.items(), key=lambda kv: kv[1])[0]
        disc: Dict[str, int] = {}
        for o in allo:
            if o.get("discovery"):
                disc[o["discovery"]] = disc.get(o["discovery"], 0) + 1
        sources = dict(old.get("source_files") or {})
        for f, n in source_rows.items():
            sources[f] = max(int(sources.get(f, 0)), int(n))
        times = [o["ts"] for o in allo if o.get("ts")]
        pcount = 0
        pdir = store_dir(domain, root) / "products"
        if pdir.is_dir():
            pcount = sum(1 for p in pdir.iterdir() if p.is_dir())
        if allo or reading_total:
            source = "archive"
        else:
            source = "pages_only"                  # only raw pages were ever saved for this store: nothing invented
        write_json_if_changed(path, {
            "schema_version": SCHEMA_VERSION, "domain": norm_domain(domain), "name": name, "country": country, "registry_group": group,
            "source": source,
            "latest_outcome": ({"outcome": latest.get("outcome"), "ts": latest.get("ts"), "run_id": latest.get("run_id"), "discovery": latest.get("discovery"),
                                "failure_reason": latest.get("failure"), "wall_type": latest.get("wall_type")} if latest else None),
            "layer_that_worked": layer_that_worked, "layers_worked": worked, "discovery_methods": disc,
            "outcomes": allo, "outcome_count": len(allo), "source_files": sources,
            "reading_count": reading_total, "product_count": pcount,
            "first_seen": min(times, key=lambda t: _parse(t) or _MAX_T) if times else None,
            "last_seen": max(times, key=lambda t: _parse(t) or _MIN_T) if times else None,
            "folder": domain_dirname(domain), "updated_at": now_iso(),
        })
    return True


def count_readings(domain: str, root: Optional[Path] = None) -> int:
    p = store_dir(domain, root) / "readings.jsonl"
    try:
        with open(p, "rb") as fh:
            return sum(1 for ln in fh if ln.strip())
    except OSError:
        return 0


# ----------------------------------------------------------------------------- raw pages
def archive_raw_page(domain: str, src: Path, root: Optional[Path] = None, url: Optional[str] = None, run_id: Optional[str] = None,
                     observed_at: Optional[str] = None) -> Optional[Path]:
    """Copy (never move) a raw page into <domain>/pages/<sha256[:16]>.html.gz; identical content is stored once. Returns the new file or None."""
    root = Path(root or archive_root())
    src = Path(src)
    try:
        data = src.read_bytes()
    except OSError:
        return None
    if src.suffix == ".gz":
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError):
            return None
    sha = hashlib.sha256(data).hexdigest()
    pdir = store_dir(domain, root) / "pages"
    dest = pdir / f"{sha[:16]}.html.gz"
    with _LOCK:
        idx_path = pdir / "index.json"
        idx = read_json(idx_path, {}) or {}
        pages = idx.get("pages") if isinstance(idx.get("pages"), dict) else {}
        entry = pages.get(dest.name) or {"file": dest.name, "sha256": sha, "bytes": len(data), "urls": [], "runs": [], "origin_files": []}
        created = None
        if not dest.exists():
            pdir.mkdir(parents=True, exist_ok=True)
            buf = io.BytesIO()
            with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:           # mtime=0: byte-identical output on every run
                gz.write(data)
            atomic_write_bytes(dest, buf.getvalue())
            created = dest
        changed = created is not None
        for field, val in (("urls", url), ("runs", run_id), ("origin_files", str(src).replace("\\", "/"))):
            if val and val not in entry[field]:
                entry[field].append(val)
                changed = True
        if observed_at and not entry.get("observed_at"):
            entry["observed_at"] = observed_at
            changed = True
        if changed:
            pages[dest.name] = entry
            atomic_write_json(idx_path, {"schema_version": SCHEMA_VERSION, "domain": norm_domain(domain), "pages": pages})
    return created


# ----------------------------------------------------------------------------- live hook
def archiving_enabled() -> bool:
    return os.getenv("PRICEHOUND_ARCHIVE", "1").strip() not in ("0", "false", "False", "off", "no")


def record_store_reading(domain: str, url: str, *, title: Any = None, price: Any = None, original_price: Any = None, currency: Any = None,
                         in_stock: Any = None, layer: Any = None, source: Any = None, cls: Any = None, gtin: Any = None, mpn: Any = None,
                         run_id: Optional[str] = None, ts: Optional[str] = None, origin: str = "live", tracked_product_id: Optional[int] = None,
                         root: Optional[Path] = None, **extra: Any) -> bool:
    """One reading, appended permanently. Never raises: returns False when archiving is off, the input is unusable or a write failed.
    Safe to call from the coverage harness or tracked scrapes (a few small appends; no network)."""
    try:
        if not archiving_enabled() or not domain or not url:
            return False
        row = make_reading(domain, url, title=title, price=price, original_price=original_price, currency=currency, in_stock=in_stock,
                           layer=layer, source=source, cls=cls, gtin=gtin, mpn=mpn, ts=ts, time_basis="row" if ts else "recorded_at",
                           run_id=run_id, origin=origin, tracked_product_id=tracked_product_id, dedupe_on_time=True, **{k: v for k, v in extra.items() if k in ("identity_verified", "condition", "corroboration", "seconds", "failure")})
        res = append_readings([row], root)
        o = make_outcome(domain, run_id=run_id or f"live-{row['ts'][:10]}", ts=row["ts"], time_basis=row["time_basis"], outcome=cls, pages=1,
                         priced=1 if row["price"] is not None else 0, layers={row["layer"]: 1} if row["layer"] else {}, key=f"live:{run_id or row['ts'][:10]}:{cls}")
        update_store(domain, [o], count_readings(domain, root), {}, root)
        return res["added"] > 0
    except Exception:
        return False


def record_store_result(rec: Dict[str, Any], run_id: str, source_file: str = "", root: Optional[Path] = None) -> int:
    """One whole coverage-harness store row ({domain, outcome, pages[]}) as written to the run file. Never raises; returns readings added."""
    try:
        if not archiving_enabled() or not isinstance(rec, dict) or not rec.get("domain"):
            return 0
        root = Path(root or archive_root())
        rows, outcome = rows_from_store_row(rec, run_id=run_id, source_file=source_file or run_id, ts=now_iso(), time_basis="recorded_at",
                                            origin="coverage_run", key=f"{run_id}#{rec.get('domain')}", dedupe_on_time=True)
        res = append_readings(rows, root)
        update_store(rec["domain"], [outcome], count_readings(rec["domain"], root), {source_file or run_id: len(rows)}, root)
        return res["added"]
    except Exception:
        return 0


# ----------------------------------------------------------------------------- row parsing (shared by importer and live hook)
def rows_from_store_row(rec: Dict[str, Any], *, run_id: str, source_file: str, ts: str, time_basis: str, origin: str, key: str,
                        counted: bool = True, dedupe_on_time: bool = False) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    domain = norm_domain(rec.get("domain"))
    row_ts = iso(rec.get("ts") or rec.get("ingested_at") or rec.get("observed_at"))
    when, basis = (row_ts, "row") if row_ts else (ts, time_basis)
    pages = [p for p in (rec.get("pages") or []) if isinstance(p, dict)]
    out: List[Dict[str, Any]] = []
    layers: Dict[str, int] = {}
    priced = 0
    failure = None
    wall = None
    for p in pages:
        url = p.get("url")
        if not url:
            continue
        price = _to_float(p.get("price"))
        oos = p.get("out_of_stock")
        out.append(make_reading(
            domain, url, title=p.get("title"), price=price, original_price=p.get("original_price"), currency=p.get("currency"),
            in_stock=(False if oos is True else None), layer=p.get("layer"), source=p.get("source"), cls=p.get("class"),
            identity_verified=p.get("identity_verified"), condition=p.get("condition"), corroboration=p.get("corroboration"),
            seconds=p.get("seconds"), failure=p.get("failure"), gtin=p.get("gtin"), mpn=p.get("mpn"), ts=when, time_basis=basis,
            run_id=run_id, source_file=source_file, origin=origin, dedupe_on_time=dedupe_on_time))
        if price is not None and (p.get("class") in _OK_CLASSES or p.get("class") is None):
            priced += 1
            if p.get("layer"):
                layers[p["layer"]] = layers.get(p["layer"], 0) + 1
        f = p.get("failure")
        if f and not failure:
            failure = str(f)
    failure = failure or (str(rec.get("error")) if rec.get("error") else None) or (str(rec.get("cause")) if rec.get("cause") else None)
    outcome_name = rec.get("outcome") or rec.get("result")
    if failure in _WALL_FAILURES or outcome_name in _WALL_FAILURES or rec.get("challenge"):
        wall = rec.get("challenge") or (failure if failure in _WALL_FAILURES else outcome_name)
    o = make_outcome(domain, run_id=run_id, ts=when, time_basis=basis, outcome=outcome_name, discovery=rec.get("discovery"), pages=len(pages),
                     priced=priced, failure=failure, wall=wall, layers=layers, source_file=source_file, key=key, counted=counted,
                     name=rec.get("name"), country=rec.get("country"), group=rec.get("group"))
    return out, o
