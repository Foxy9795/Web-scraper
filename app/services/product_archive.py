"""Permanent per-product data archive: every scrape ends up as plain, labelled files on this computer, for good.

Tree (under DATA_DIR/products):
    README.md, INDEX.json
    <id>-<slug>/
        product.json  specs.json  weight.json  events.jsonl
        images/index.json (+ image files by hash)
        stores/<domain>/
            listing.json  price_history.jsonl  delivery.json  reviews.json  pages/*.html.gz   (last 3)

The database stays the source of truth. A SQLAlchemy after_flush/after_commit listener notes which products changed;
one async writer per product coalesces bursts and rewrites that product's folder from the DB. Files only ever grow:
price history and events are append-only, reviews/delivery/images/weight candidates merge, so rows later removed from
the DB (cleansing, dedupe) stay in the archive. Reading the archive never touches a store.
"""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import logging
import os
import re
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger("pricehound.product_archive")

SCHEMA_VERSION = 1
KEEP_PAGES = 3
DEBOUNCE_SECONDS = 1.0
_IO_LOCK = threading.RLock()          # file writes are done in threads; one lock keeps INDEX.json and per-file merges consistent

README_TEXT = """# PriceHound product archive

Everything PriceHound has ever learned about a product, kept on this computer, one folder per product.
The database is the source of truth; these files are a permanent, readable copy updated after every scrape.
Nothing here is deleted when a database row is cleaned up. Rebuild any time: `python tools/rebuild_archive.py [--product ID]`.

    INDEX.json                      one row per product: id, slug, title, store_count, last_updated
    <id>-<slug>/
        product.json                identity (id, title, brand, category, gtin, mpn, description, created) + schema_version
        specs.json                  merged specification list and the stores it was read from
        weight.json                 every candidate weight (kg) with its source, and the chosen one
        events.jsonl                one JSON per line: stock changes, store listings added, discovery decisions
        images/index.json           every image URL seen (+ files in images/ named by hash, once downloaded)
        stores/<domain>/
            listing.json            latest snapshot of the listing + provenance (layer, price_source, location, observed_at)
            price_history.jsonl     append-only: one reading per line with ISO timestamps
            delivery.json           delivery facts keyed by destination, e.g. IN-500032 ("stated" = what the page says)
            reviews.json            rating / review_count summary + reviews de-duplicated by id
            pages/                  the last 3 raw pages, gzipped

Every JSON file carries `schema_version`. Writes are atomic (temp file, fsync, rename).
"""


# ----------------------------------------------------------------------------- helpers
def archive_root() -> Path:
    from app.core.config import settings
    return Path(settings.DATA_DIR) / "products"


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_name(text: Any, maxlen: int = 48, default: str = "x") -> str:
    out = re.sub(r"[^a-z0-9.-]+", "-", str(text or "").lower()).strip("-.")
    out = out[:maxlen].strip("-.")
    return out or default


def store_dirname(domain: Any) -> str:
    d = str(domain or "").lower().removeprefix("www.")
    return safe_name(d, 60, "unknown-store")


def _slug_for(product_slug: Any, title: Any) -> str:
    slug = str(product_slug or "")
    slug = re.sub(r"-[0-9a-f]{6}$", "", slug)          # strip the random uniqueness suffix: the id already makes the folder unique
    return safe_name(slug or title, 48, "product")


def product_dir(root: Path, product_id: int, slug: str = "", title: str = "") -> Path:
    """Stable per product: an existing '<id>-*' folder is reused even if the title (and so the slug) changed."""
    root = Path(root)
    prefix = f"{int(product_id)}-"
    if root.is_dir():
        for p in root.iterdir():
            if p.is_dir() and p.name.startswith(prefix):
                return p
    return root / f"{prefix}{_slug_for(slug, title)}"


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        for attempt in range(6):                      # Windows: os.replace can briefly fail while a reader holds the file
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                import time
                time.sleep(0.05 * (attempt + 1))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, obj: Any) -> None:
    atomic_write_bytes(path, (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False, default=str) + "\n").encode("utf-8"))


_VOLATILE = ("archived_at", "last_updated", "updated_at", "summary_at")


def write_json_if_changed(path: Path, obj: Any) -> bool:
    """Atomic write, skipped when only the bookkeeping timestamps differ: a rebuild of unchanged data touches no file."""
    old = read_json(path)
    if isinstance(old, dict) and isinstance(obj, dict):
        strip = lambda d: {k: v for k, v in d.items() if k not in _VOLATILE}
        if strip(old) == json.loads(json.dumps(strip(obj), default=str)):
            return False
    atomic_write_json(path, obj)
    return True


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except ValueError:
                    continue                          # a torn last line from a crash is skipped, never fatal
    except OSError:
        pass
    return rows


def append_jsonl(path: Path, rows: Iterable[Dict[str, Any]], key_fn) -> int:
    """Append rows whose key is not already in the file. Appends are single write+fsync; the file is never rewritten."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = {key_fn(r) for r in read_jsonl(path)}
    fresh = []
    for r in rows:
        k = key_fn(r)
        if k in seen:
            continue
        seen.add(k)
        fresh.append(r)
    if not fresh:
        return 0
    payload = "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in fresh)
    needs_nl = False
    try:
        if path.exists() and path.stat().st_size:
            with open(path, "rb") as fh:
                fh.seek(-1, os.SEEK_END)
                needs_nl = fh.read(1) != b"\n"        # heal a torn final line so the next record starts cleanly
    except OSError:
        pass
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        if needs_nl:
            fh.write("\n")
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    return len(fresh)


def _price_key(r: Dict[str, Any]):
    return (r.get("ts"), r.get("price"), r.get("in_stock"))


def _event_key(r: Dict[str, Any]):
    return (r.get("ts"), r.get("type"), json.dumps(r.get("detail"), sort_keys=True, default=str))


def _jloads(text: Any) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _enum(v: Any) -> Any:
    return getattr(v, "value", v)


# ----------------------------------------------------------------------------- snapshot (async DB read)
async def _only_existing(session, model):
    """Query options that skip columns the DB does not have yet (another agent's migration may not have run): never a failed archive for a missing column."""
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.orm import defer
    table = model.__table__.name
    try:
        have = {c["name"] for c in await session.run_sync(lambda s: sa_inspect(s.connection()).get_columns(table))}
    except Exception:
        return []
    return [defer(getattr(model, a.key)) for a in sa_inspect(model).column_attrs if a.columns[0].name not in have]


def _loaded(obj, name, default=None):
    """Attribute value only if it was actually loaded (deferred / missing columns give the default, never a lazy load)."""
    return obj.__dict__.get(name, default)


async def load_snapshot(session, product_id: int) -> Optional[Dict[str, Any]]:
    """Read everything about one product from the DB into plain dicts (no ORM objects leave this function)."""
    from sqlalchemy import select
    from app.models.product import Product
    from app.models.store import Store
    from app.models.store_product import StoreProduct
    from app.models.price_history import PriceHistory

    product = (await session.execute(select(Product).options(*await _only_existing(session, Product)).where(Product.id == product_id))).scalar_one_or_none()
    if product is None:
        return None
    rows = (await session.execute(
        select(StoreProduct, Store).options(*await _only_existing(session, StoreProduct)).join(Store, Store.id == StoreProduct.store_id).where(StoreProduct.product_id == product_id)
    )).all()
    sp_ids = [sp.id for sp, _ in rows]
    history: Dict[int, list] = {i: [] for i in sp_ids}
    reviews: Dict[int, list] = {i: [] for i in sp_ids}
    stock: Dict[int, list] = {i: [] for i in sp_ids}
    if sp_ids:
        for h in (await session.execute(select(PriceHistory).options(*await _only_existing(session, PriceHistory)).where(PriceHistory.store_product_id.in_(sp_ids)).order_by(PriceHistory.recorded_at))).scalars():
            history[h.store_product_id].append({
                "ts": _iso(h.recorded_at), "price": h.price, "currency": h.currency, "in_stock": _loaded(h, "in_stock"),
                "data_source": _enum(h.data_source), "layer": h.scrape_layer, "sale_event": h.sale_event,
                "confirmed_until": _iso(_loaded(h, "confirmed_until")), "confirm_count": _loaded(h, "confirm_count"),
                "db_id": h.id,
            })
        try:
            from app.models.review import Review
            for r in (await session.execute(select(Review).where(Review.store_product_id.in_(sp_ids)))).scalars():
                reviews[r.store_product_id].append({
                    "db_id": r.id, "author": r.author, "rating": r.rating, "title": r.title, "body": r.body,
                    "verified_purchase": r.verified_purchase, "review_date": r.review_date, "scraped_at": _iso(r.scraped_at),
                })
        except Exception:
            logger.debug("reviews not archived", exc_info=True)
        try:
            from app.models.stock_event import StockEvent
            for e in (await session.execute(select(StockEvent).where(StockEvent.store_product_id.in_(sp_ids)).order_by(StockEvent.recorded_at))).scalars():
                stock[e.store_product_id].append({"ts": _iso(e.recorded_at), "in_stock": e.in_stock, "stock_status": e.stock_status})
        except Exception:
            logger.debug("stock events not archived", exc_info=True)

    listings = []
    for sp, store in rows:
        g = lambda name, default=None, _sp=sp: _loaded(_sp, name, default)       # other agents are adding columns: tolerate absence
        listings.append({
            "store_product_id": sp.id, "store_id": store.id, "store_name": store.name, "domain": store.domain,
            "country": _enum(getattr(store, "country", None)),
            "url": sp.url, "current_price": sp.current_price, "original_price": sp.original_price, "currency": sp.currency,
            "in_stock": sp.in_stock, "stock_status": g("stock_status"), "condition": g("condition"),
            "data_source": _enum(sp.data_source), "layer": sp.scrape_layer_used, "price_source": g("price_source"),
            "price_corroboration": g("price_corroboration"), "price_witness": _jloads(g("price_witness")) or g("price_witness"),
            "location_used": g("location_used"), "ships_to_location": g("ships_to_location"), "ships_to_postal": g("ships_to_postal"),
            "observed_at": _iso(g("last_scraped_at")), "scrape_error": g("scrape_error"),
            "scrape_attempt_count": g("scrape_attempt_count"), "scrape_success_count": g("scrape_success_count"),
            "winning_selector": g("winning_selector"), "discount_percent": g("discount_percent"),
            "seller_name": g("seller_name"), "seller_type": g("seller_type"),
            "shipping_cost": g("shipping_cost"), "shipping_note": g("shipping_note"), "free_shipping_threshold": g("free_shipping_threshold"),
            "coupon": {"text": g("coupon_text"), "code": g("coupon_code"), "pct": g("coupon_discount_pct"), "amount": g("coupon_discount_amount")},
            "variants": _jloads(g("variants_json")),
            "rating": g("rating"), "review_count": g("review_count"),
            "delivery_stated": {
                "min_days": g("delivery_min_days"), "max_days": g("delivery_max_days"), "text": g("delivery_text"),
                "location_text": g("delivery_location_text"), "observed_at": _iso(g("delivery_observed_at")),
                "return_days": g("return_days"), "return_policy_text": g("return_policy_text"),
            },
            "market": _jloads(g("market_json")) or {},
            "html_snapshot": g("last_html_snapshot"),
            "created_at": _iso(g("created_at")), "updated_at": _iso(g("updated_at")),
            "history": history[sp.id], "reviews": reviews[sp.id], "stock_events": stock[sp.id],
        })
    return {
        "product": {
            "id": product.id, "title": product.title, "slug": product.canonical_slug, "brand": product.brand, "category": product.category,
            "gtin": product.gtin, "mpn": _loaded(product, "mpn"), "description": product.description,
            "image_url": product.image_url, "images_raw": _jloads(product.images) or [],
            "created_at": _iso(_loaded(product, "created_at")), "updated_at": _iso(_loaded(product, "updated_at")),
        },
        "listings": listings,
    }


# ----------------------------------------------------------------------------- weight / specs
_WEIGHT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|kgs|kilograms?|g|gm|grams?|lbs?|pounds?|oz|ounces?)\b", re.I)


def parse_weight_kg(text: Any) -> Optional[float]:
    m = _WEIGHT_RE.search(str(text or ""))
    if not m:
        return None
    n = float(m.group(1).replace(",", "."))
    u = m.group(2).lower()
    kg = n if u.startswith("k") else n / 1000 if u.startswith("g") else n * 0.45359237 if u.startswith(("lb", "pound")) else n * 0.0283495
    return round(kg, 3) if 0 < kg < 500 else None


def _load_specs_cache_entry(product_id: int) -> Optional[Dict[str, Any]]:
    try:
        from app.core.config import settings
        cache = read_json(Path(settings.DATA_DIR) / "specs_cache.json", {}) or {}
        entry = cache.get(str(product_id))
        return entry if isinstance(entry, dict) else None
    except Exception:
        return None


def _weight_candidates(snap: Dict[str, Any], specs: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cands: List[Dict[str, Any]] = []
    for sp in (specs or {}).get("specs") or []:
        if isinstance(sp, dict) and "weight" in str(sp.get("name") or sp.get("key") or "").lower():
            raw = sp.get("value") if "value" in sp else sp.get("values")
            for val in raw if isinstance(raw, list) else [raw]:
                kg = parse_weight_kg(val)
                if kg:
                    cands.append({"kg": kg, "source": "spec", "raw": str(val)[:80]})
    for L in snap["listings"]:
        for v in (L.get("variants") or []) if isinstance(L.get("variants"), list) else []:
            if isinstance(v, dict) and v.get("weight_kg"):
                try:
                    cands.append({"kg": round(float(v["weight_kg"]), 3), "source": f"variant:{L['domain']}", "raw": None})
                except (TypeError, ValueError):
                    pass
    return cands


_WEIGHT_PRIORITY = {"spec": 0}


def _merge_weight(old: Optional[Dict[str, Any]], new_cands: List[Dict[str, Any]]) -> Dict[str, Any]:
    seen, cands = set(), []
    for c in list((old or {}).get("candidates") or []) + new_cands:
        k = (c.get("kg"), c.get("source"))
        if k not in seen:
            seen.add(k)
            cands.append(c)
    def rank(c):
        s = str(c.get("source"))
        return 0 if s == "spec" else 1 if s.startswith("variant") else 2
    chosen = sorted(cands, key=rank)[0] if cands else None       # stable sort: earliest-seen wins within a tier
    # Keys written by services/weight.py (weight_kg, weight_kind, dims_cm, status, per_store_candidates ...) are kept: this merge only owns candidates / chosen.
    extra = {k: v for k, v in (old or {}).items() if k not in ("schema_version", "candidates", "chosen", "updated_at")}
    return {**extra, "schema_version": SCHEMA_VERSION, "candidates": cands,
            "chosen": ({"kg": chosen["kg"], "source": chosen["source"]} if chosen else None), "updated_at": _now()}


# ----------------------------------------------------------------------------- pages
def archive_page(pdir: Path, domain: str, html: str, url: str = "", observed_at: Optional[str] = None, kind: str = "page") -> Optional[Path]:
    """Keep the newest KEEP_PAGES raw pages of a store listing, gzipped. Same content is stored once."""
    if not html:
        return None
    folder = Path(pdir) / "stores" / store_dirname(domain) / "pages"
    digest = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()[:12]
    with _IO_LOCK:
        folder.mkdir(parents=True, exist_ok=True)
        for existing in folder.glob(f"*_{digest}.html.gz"):
            return existing
        stamp = re.sub(r"[^0-9]", "", (observed_at or _now()))[:14] or "0"
        target = folder / f"{stamp}_{kind[:12]}_{digest}.html.gz"
        header = f"<!-- source: {url} -->\n" if url else ""
        atomic_write_bytes(target, gzip.compress((header + html).encode("utf-8", errors="ignore")))
        for old in sorted(folder.glob("*.html.gz"), key=lambda p: p.name, reverse=True)[KEEP_PAGES:]:
            try:
                old.unlink()
            except OSError:
                pass
        return target


def _extension_pages_for(url: str) -> List[Path]:
    """Raw pages the browser extension already saved for this exact listing URL (newest first)."""
    try:
        from app.core.config import settings
        folder = Path(settings.DATA_DIR) / "extension_pages"
        if not folder.is_dir() or not url:
            return []
        marker = f"<!-- source: {url} -->"
        hits = []
        for p in sorted(folder.glob("*.html"), key=lambda p: p.name, reverse=True):
            with open(p, "r", encoding="utf-8", errors="ignore") as fh:
                if fh.readline().strip() == marker:
                    hits.append(p)
                    if len(hits) >= KEEP_PAGES:
                        break
        return hits
    except Exception:
        return []


# ----------------------------------------------------------------------------- build (sync file work)
def _review_id(r: Dict[str, Any]) -> str:
    raw = "|".join(str(r.get(k) or "").strip().lower() for k in ("author", "review_date", "title", "body"))
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]


def write_product_archive(snap: Dict[str, Any], root: Optional[Path] = None, update_index: bool = True) -> Path:
    """Write/refresh one product's folder from a DB snapshot. Idempotent: running it twice changes nothing."""
    root = Path(root) if root else archive_root()
    p = snap["product"]
    with _IO_LOCK:
        pdir = product_dir(root, p["id"], p["slug"], p["title"])
        pdir.mkdir(parents=True, exist_ok=True)
        now = _now()

        # product.json -- keep first_archived_at forever
        old_prod = read_json(pdir / "product.json", {}) or {}
        ident = {k: p[k] for k in ("id", "title", "slug", "brand", "category", "gtin", "mpn", "description", "created_at")}
        write_json_if_changed(pdir / "product.json", {
            "schema_version": SCHEMA_VERSION, **ident, "folder": pdir.name,
            "first_archived_at": old_prod.get("first_archived_at") or now, "last_updated": now,
            "store_domains": sorted({store_dirname(L["domain"]) for L in snap["listings"]} | set(old_prod.get("store_domains") or [])),
        })

        # specs.json -- replaced only when the DB/cache has something; otherwise the old copy stays
        specs = _load_specs_cache_entry(p["id"])
        old_specs = read_json(pdir / "specs.json")
        if specs and specs.get("specs"):
            write_json_if_changed(pdir / "specs.json", {"schema_version": SCHEMA_VERSION, "specs": specs.get("specs"),
                                                    "sources": specs.get("sources") or [], "read_at": specs.get("at"), "archived_at": now})
        elif old_specs is None:
            write_json_if_changed(pdir / "specs.json", {"schema_version": SCHEMA_VERSION, "specs": [], "sources": [], "read_at": None, "archived_at": now})
        else:
            specs = old_specs

        # weight.json
        old_w = read_json(pdir / "weight.json")
        new_w = _merge_weight(old_w, _weight_candidates(snap, specs))
        if old_w is None or {k: old_w.get(k) for k in ("candidates", "chosen")} != {k: new_w[k] for k in ("candidates", "chosen")}:
            atomic_write_json(pdir / "weight.json", new_w)

        # images
        (pdir / "images").mkdir(exist_ok=True)
        old_idx = read_json(pdir / "images" / "index.json", {}) or {}
        urls: Dict[str, Dict[str, Any]] = {i["url"]: i for i in old_idx.get("images", []) if isinstance(i, dict) and i.get("url")}
        for u in ([p["image_url"]] if p["image_url"] else []) + [x for x in p["images_raw"] if isinstance(x, str)]:
            urls.setdefault(u, {"url": u, "first_seen": now})
        for u, entry in urls.items():
            h = hashlib.sha1(u.encode()).hexdigest()[:16]
            entry["hash"] = h
            files = sorted((pdir / "images").glob(f"{h}.*"))
            entry["file"] = files[0].name if files else entry.get("file")
        images = list(urls.values())
        if old_idx.get("images") != images or "schema_version" not in old_idx:
            write_json_if_changed(pdir / "images" / "index.json", {"schema_version": SCHEMA_VERSION, "primary": p["image_url"], "images": images, "updated_at": now})

        # events.jsonl
        events = []
        for L in snap["listings"]:
            dom = store_dirname(L["domain"])
            if L.get("created_at"):
                events.append({"ts": L["created_at"], "type": "listing_added", "store": dom, "detail": {"url": L["url"], "price": L["current_price"], "currency": L["currency"]}})
            for e in L["stock_events"]:
                events.append({"ts": e["ts"], "type": "stock_change", "store": dom, "detail": {"in_stock": e["in_stock"], "stock_status": e["stock_status"]}})
        events.sort(key=lambda e: str(e["ts"]))
        append_jsonl(pdir / "events.jsonl", events, _event_key)

        # per store
        for L in snap["listings"]:
            sdir = pdir / "stores" / store_dirname(L["domain"])
            sdir.mkdir(parents=True, exist_ok=True)
            hist = L["history"]
            rows = [{"schema_version": SCHEMA_VERSION, **{k: h[k] for k in ("ts", "price", "currency", "in_stock", "data_source", "layer", "sale_event")}} for h in hist]
            append_jsonl(sdir / "price_history.jsonl", rows, _price_key)
            last = hist[-1] if hist else None
            listing = {k: L[k] for k in (
                "url", "store_name", "domain", "country", "current_price", "original_price", "currency", "in_stock", "stock_status", "condition",
                "discount_percent", "seller_name", "seller_type", "shipping_cost", "shipping_note", "free_shipping_threshold", "coupon", "variants",
                "scrape_error", "scrape_attempt_count", "scrape_success_count", "winning_selector", "store_product_id")}
            write_json_if_changed(sdir / "listing.json", {
                "schema_version": SCHEMA_VERSION, **listing,
                "provenance": {k: L[k] for k in ("data_source", "layer", "price_source", "price_corroboration", "price_witness", "location_used", "ships_to_location", "ships_to_postal", "observed_at")},
                "latest_price_point": ({k: last[k] for k in ("ts", "price", "confirmed_until", "confirm_count")} if last else None),
                "archived_at": now,
            })

            # delivery.json keyed by destination
            old_d = read_json(sdir / "delivery.json", {}) or {}
            dests = dict(old_d.get("destinations") or {})
            for country, facts in (L["market"] or {}).items():
                if isinstance(facts, dict):
                    key = f"{str(country).upper()}-{str(facts.get('postal') or 'any').upper().replace(' ', '')}"
                    dests[key] = facts
            st = L["delivery_stated"]
            if any(v not in (None, "") for v in st.values()):
                dests["stated"] = st
            if dests or "destinations" not in old_d:
                new_d = {**{k: v for k, v in old_d.items() if k not in ("schema_version", "destinations", "updated_at")},      # keeps "quotes" (services/delivery_quotes.py)
                         "schema_version": SCHEMA_VERSION, "destinations": dests}
                if {"destinations": old_d.get("destinations")} != {"destinations": dests}:
                    atomic_write_json(sdir / "delivery.json", {**new_d, "updated_at": now})

            # reviews.json -- merge by id, never drop
            old_r = read_json(sdir / "reviews.json", {}) or {}
            by_id = {r["id"]: r for r in old_r.get("reviews", []) if isinstance(r, dict) and r.get("id")}
            for r in L["reviews"]:
                by_id.setdefault(_review_id(r), {"id": _review_id(r), **r})
            summary = {"rating": L["rating"], "review_count": L["review_count"]}
            if old_r.get("summary") != summary or len(by_id) != len(old_r.get("reviews", [])) or not old_r:
                atomic_write_json(sdir / "reviews.json", {"schema_version": SCHEMA_VERSION, "summary": summary, "summary_at": now, "reviews": list(by_id.values())})

            # pages
            for ext_page in _extension_pages_for(L["url"]):
                try:
                    archive_page(pdir, L["domain"], ext_page.read_text(encoding="utf-8", errors="ignore"), L["url"], kind="ext")
                except OSError:
                    pass
            if L.get("html_snapshot") and not any("_snippet_" not in f.name for f in (sdir / "pages").glob("*.html.gz")):
                # a 4000-character snippet is kept only while the store has no full page: snippets must never push full pages out of the last-3 window
                archive_page(pdir, L["domain"], L["html_snapshot"], L["url"], L["observed_at"], kind="snippet")

        if update_index:
            update_index_entry(root, p, pdir, now)
    return pdir


def update_index_entry(root: Path, product: Dict[str, Any], pdir: Path, now: Optional[str] = None) -> None:
    root = Path(root)
    with _IO_LOCK:
        idx = read_json(root / "INDEX.json", {}) or {}
        rows = {int(r["id"]): r for r in idx.get("products", []) if isinstance(r, dict) and "id" in r}
        newest = max((f.stat().st_mtime for f in Path(pdir).rglob("*") if f.is_file()), default=None)       # "last updated" = when a file really changed
        if newest:
            now = datetime.fromtimestamp(newest, timezone.utc).isoformat()
        stores_dir = Path(pdir) / "stores"
        n = sum(1 for s in stores_dir.iterdir() if s.is_dir()) if stores_dir.is_dir() else 0
        rows[int(product["id"])] = {"id": product["id"], "slug": Path(pdir).name, "title": product["title"], "store_count": n, "last_updated": now or _now()}
        write_json_if_changed(root / "INDEX.json", {"schema_version": SCHEMA_VERSION, "updated_at": now or _now(), "products": [rows[k] for k in sorted(rows)]})
        readme = root / "README.md"
        if not readme.exists():
            atomic_write_bytes(readme, README_TEXT.encode("utf-8"))


def record_event(product_id: int, event_type: str, detail: Any = None, store: Optional[str] = None, root: Optional[Path] = None, ts: Optional[str] = None) -> bool:
    """For writers that know something the DB does not keep (a discovery decision and its reason...). Appends to events.jsonl."""
    root = Path(root) if root else archive_root()
    try:
        with _IO_LOCK:
            pdir = product_dir(root, product_id)
            pdir.mkdir(parents=True, exist_ok=True)
            append_jsonl(pdir / "events.jsonl", [{"ts": ts or _now(), "type": event_type, "store": store_dirname(store) if store else None, "detail": detail}], _event_key)
        return True
    except Exception:
        logger.warning("archive event not saved", exc_info=True)
        return False


def archive_image(product_id: int, url: str, data: bytes, content_type: str = "", root: Optional[Path] = None) -> Optional[Path]:
    """Store a downloaded image file by hash (called by whatever downloads it). The index picks it up on the next write."""
    root = Path(root) if root else archive_root()
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif", "image/avif": "avif"}.get((content_type or "").split(";")[0].strip(), "bin")
    with _IO_LOCK:
        pdir = product_dir(root, product_id)
        target = pdir / "images" / f"{hashlib.sha1(url.encode()).hexdigest()[:16]}.{ext}"
        if not target.exists():
            atomic_write_bytes(target, data)
        return target


# ----------------------------------------------------------------------------- read API
def read_product_archive(product_id: int, root: Optional[Path] = None, include_history: bool = True) -> Optional[Dict[str, Any]]:
    """The stored data of one product, straight from disk (no DB, no store fetch). None when never archived."""
    root = Path(root) if root else archive_root()
    prefix = f"{int(product_id)}-"
    pdir = next((p for p in root.iterdir() if p.is_dir() and p.name.startswith(prefix)), None) if root.is_dir() else None
    if pdir is None:
        return None
    out: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION, "folder": str(pdir),
        "product": read_json(pdir / "product.json"), "specs": read_json(pdir / "specs.json"), "weight": read_json(pdir / "weight.json"),
        "images": read_json(pdir / "images" / "index.json"), "events": read_jsonl(pdir / "events.jsonl"), "stores": {},
    }
    sroot = pdir / "stores"
    for s in sorted(sroot.iterdir()) if sroot.is_dir() else []:
        if not s.is_dir():
            continue
        out["stores"][s.name] = {
            "listing": read_json(s / "listing.json"), "delivery": read_json(s / "delivery.json"), "reviews": read_json(s / "reviews.json"),
            "price_history": read_jsonl(s / "price_history.jsonl") if include_history else None,
            "pages": sorted(x.name for x in (s / "pages").glob("*.gz")) if (s / "pages").is_dir() else [],
        }
    return out


# ----------------------------------------------------------------------------- rebuild
async def rebuild_product(session, product_id: int, root: Optional[Path] = None) -> bool:
    snap = await load_snapshot(session, product_id)
    if snap is None:
        return False
    await asyncio.to_thread(write_product_archive, snap, root)
    return True


async def rebuild_all(session_factory, product_id: Optional[int] = None, root: Optional[Path] = None) -> Dict[str, int]:
    from sqlalchemy import select
    from app.models.product import Product
    async with session_factory() as s:
        ids = [product_id] if product_id else list((await s.execute(select(Product.id).order_by(Product.id))).scalars())
    done = failed = 0
    for pid in ids:
        try:
            async with session_factory() as s:
                ok = await rebuild_product(s, pid, root)
            done += int(ok)
            failed += int(not ok)
        except Exception:
            logger.warning("archive rebuild failed for product %s", pid, exc_info=True)
            failed += 1
    return {"products": done, "failed": failed}


# ----------------------------------------------------------------------------- live updating (event listeners + writer queue)
_installed = False
_state: Dict[str, Any] = {"factory": None, "root": None}
_dirty: Dict[int, bool] = {}
_tasks: Dict[int, "asyncio.Task"] = {}
_sp_pending: set = set()
_sp_task: Optional["asyncio.Task"] = None


def _classify(session) -> None:
    from app.models.product import Product
    from app.models.store_product import StoreProduct
    from app.models.price_history import PriceHistory
    from app.models.review import Review
    from app.models.stock_event import StockEvent
    info = session.info.setdefault("archive_pending", {"products": set(), "sps": set()})
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, Product) and obj.id is not None:
            info["products"].add(obj.id)
        elif isinstance(obj, StoreProduct):
            if obj.product_id is not None:
                info["products"].add(obj.product_id)
        elif isinstance(obj, (PriceHistory, Review, StockEvent)):
            if obj.store_product_id is not None:
                info["sps"].add(obj.store_product_id)


def _after_flush(session, flush_context) -> None:
    try:
        _classify(session)
    except Exception:
        logger.debug("archive classify failed", exc_info=True)


def _after_rollback(session) -> None:
    session.info.pop("archive_pending", None)


def _after_commit(session) -> None:
    pend = session.info.pop("archive_pending", None)
    if not pend:
        return
    try:
        for pid in pend["products"]:
            schedule_product(pid)
        if pend["sps"]:
            _sp_pending.update(pend["sps"])
            _kick_sp_resolver()
    except Exception:
        logger.debug("archive scheduling failed", exc_info=True)


def _loop() -> Optional[asyncio.AbstractEventLoop]:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def schedule_product(product_id: int) -> None:
    """Coalescing: any number of calls while a writer is pending/running result in one more rewrite."""
    loop = _loop()
    if loop is None or _state["factory"] is None:
        return
    _dirty[product_id] = True
    t = _tasks.get(product_id)
    if t is None or t.done():
        _tasks[product_id] = loop.create_task(_writer(product_id))


async def _writer(product_id: int) -> None:
    try:
        while _dirty.pop(product_id, False):
            await asyncio.sleep(DEBOUNCE_SECONDS)          # let a burst of commits land, then write once
            _dirty.pop(product_id, None)
            try:
                async with _state["factory"]() as s:
                    await rebuild_product(s, product_id, _state["root"])
            except Exception:
                logger.warning("archive write failed for product %s (the DB is unaffected; run tools/rebuild_archive.py)", product_id, exc_info=True)
    finally:
        _tasks.pop(product_id, None)
        if _dirty.get(product_id):                          # a commit arrived during the final write
            schedule_product(product_id)


def _kick_sp_resolver() -> None:
    global _sp_task
    loop = _loop()
    if loop is None or _state["factory"] is None:
        return
    if _sp_task is None or _sp_task.done():
        _sp_task = loop.create_task(_resolve_sps())


async def _resolve_sps() -> None:
    from sqlalchemy import select
    from app.models.store_product import StoreProduct
    while _sp_pending:
        await asyncio.sleep(0.2)
        ids = list(_sp_pending)
        _sp_pending.difference_update(ids)
        try:
            async with _state["factory"]() as s:
                pids = set((await s.execute(select(StoreProduct.product_id).where(StoreProduct.id.in_(ids)))).scalars())
            for pid in pids:
                schedule_product(pid)
        except Exception:
            logger.debug("archive: could not map listings to products", exc_info=True)


def install(session_factory=None, root: Optional[Path] = None, allow_in_tests: bool = False) -> bool:
    """Register the listeners once (called from app startup). Off with PRICEHOUND_ARCHIVE=0 and under pytest unless allow_in_tests."""
    global _installed
    if os.getenv("PRICEHOUND_ARCHIVE", "1").lower() in ("0", "false", "off", "no"):
        return False
    if (os.getenv("PYTEST_CURRENT_TEST") or "pytest" in sys.modules) and not allow_in_tests:
        return False
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    if session_factory is None:
        from app.core.database import async_session_factory as session_factory
    _state["factory"], _state["root"] = session_factory, Path(root) if root else None
    if not _installed:
        event.listen(Session, "after_flush", _after_flush)
        event.listen(Session, "after_commit", _after_commit)
        event.listen(Session, "after_rollback", _after_rollback)
        _installed = True
    return True


async def drain(timeout: float = 15.0) -> None:
    """Wait until queued writes finished (tests, clean shutdown)."""
    end = asyncio.get_running_loop().time() + timeout
    while (_tasks or _sp_pending or (_sp_task and not _sp_task.done())) and asyncio.get_running_loop().time() < end:
        await asyncio.sleep(0.05)


def uninstall() -> None:
    global _installed
    if _installed:
        from sqlalchemy import event
        from sqlalchemy.orm import Session
        event.remove(Session, "after_flush", _after_flush)
        event.remove(Session, "after_commit", _after_commit)
        event.remove(Session, "after_rollback", _after_rollback)
        _installed = False
    _state["factory"] = None
