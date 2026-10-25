"""Safe, non-blocking hooks from the scraping / discovery / image code into the per-product archive (services/product_archive.py).

Rules every hook follows:
  * it can never raise into the caller (everything is wrapped; a failure is logged at debug/warning level and dropped),
  * it never does file I/O on the caller's thread: the work is queued to ONE background worker thread (ordered, bounded queue),
  * it is inert unless the archive is installed (the server's startup calls product_archive.install()), so scripts that merely import the scraper
    (the coverage harness, tests) never write into the archive,
  * it never creates a product folder itself (the folder's slug belongs to the archive writer): when the folder does not exist yet the job asks the
    archive writer to create it from the DB and retries a few times with a delay.

What each hook writes (under DATA_DIR/products/<id>-<slug>/):
  note_page          stores/<domain>/pages/<stamp>_<kind>_<digest>.html.gz (last 3 per store) + pages/index.json (url, layer, observed_at, kind, sha256)
  note_event         events.jsonl (one JSON line)
  note_discovery     events.jsonl, type "discovery": decision accepted / rejected / pending, reason, store, url, price, phase
  note_images        images/index.json: url, hash, stores, per-store rank, best rank, sources, first_seen
  note_staged_image  images/<hash>.<ext> (the downloaded original, via archive_image) and images/index.json "staged" paths + content_sha256
  note_specs         asks the archive writer to rewrite the product (it reads specs_cache.json into specs.json)
All writers refresh INDEX.json afterwards.
"""
from __future__ import annotations

import hashlib
import logging
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse

logger = logging.getLogger("pricehound.archive_hooks")

MAX_QUEUE = 256                      # queued jobs beyond this are dropped (the DB rebuild still has the structured data); bounds memory held by raw pages
MAX_PAGE_CHARS = 6_000_000
MAX_IMAGE_BYTES = 12_000_000
RETRY_DELAYS = (1.5, 3.0, 6.0, 12.0)  # waiting for the archive writer to create a brand-new product's folder

_FORCE: Dict[str, Any] = {"on": False}      # tests: enable without the server's install()
_lock = threading.Condition()
_outstanding = 0
_executor: Optional[ThreadPoolExecutor] = None


# ----------------------------------------------------------------------------- plumbing
def enabled() -> bool:
    try:
        if os.getenv("PRICEHOUND_ARCHIVE", "1").lower() in ("0", "false", "off", "no"):
            return False
        if _FORCE["on"]:
            return True
        from app.services import product_archive as pa
        return bool(pa._installed)
    except Exception:
        return False


def force_enabled(on: bool = True) -> None:
    """Tests only."""
    _FORCE["on"] = bool(on)


def _root() -> Path:
    from app.services import product_archive as pa
    return Path(pa._state.get("root") or pa.archive_root())


def _existing_pdir(root: Path, product_id: int) -> Optional[Path]:
    prefix = f"{int(product_id)}-"
    try:
        if root.is_dir():
            for p in root.iterdir():
                if p.is_dir() and p.name.startswith(prefix):
                    return p
    except OSError:
        pass
    return None


def _done() -> None:
    global _outstanding
    with _lock:
        _outstanding -= 1
        _lock.notify_all()


def _run(fn: Callable[[], bool], label: str, attempt: int, product_id: int) -> None:
    """Worker thread. fn returns False when the product folder is missing: retry later (timer), never block the worker."""
    try:
        ok = fn()
    except Exception:
        logger.warning("archive hook %s failed for product %s", label, product_id, exc_info=True)
        ok = True
    if ok is False and attempt < len(RETRY_DELAYS):
        try:
            t = threading.Timer(RETRY_DELAYS[attempt], _requeue, args=(fn, label, attempt + 1, product_id))
            t.daemon = True
            t.start()
            return
        except Exception:
            pass
    elif ok is False:
        logger.debug("archive hook %s dropped: no folder for product %s", label, product_id)
    _done()


def _requeue(fn, label, attempt, product_id) -> None:
    try:
        _get_executor().submit(_run, fn, label, attempt, product_id)
    except Exception:
        _done()


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="archive-hooks")
    return _executor


def _submit(fn: Callable[[], bool], label: str, product_id: int) -> bool:
    global _outstanding
    try:
        with _lock:
            if _outstanding >= MAX_QUEUE:
                logger.debug("archive hook queue full; %s for product %s dropped", label, product_id)
                return False
            _outstanding += 1
        try:
            _get_executor().submit(_run, fn, label, 0, product_id)
        except Exception:
            _done()
            return False
        _kick_folder(product_id)
        return True
    except Exception:
        logger.debug("archive hook submit failed", exc_info=True)
        return False


def _kick_folder(product_id: int) -> None:
    """Called on the caller's (event loop) thread: when the folder is not there yet, ask the archive writer to build it from the DB. Cheap and non-blocking."""
    try:
        from app.services import product_archive as pa
        root = _root()
        if _existing_pdir(root, product_id) is None:
            pa.schedule_product(int(product_id))
    except Exception:
        logger.debug("archive folder kick failed", exc_info=True)


def flush(timeout: float = 20.0) -> bool:
    """Wait for queued hook work (tests, shutdown). True when everything finished."""
    import time
    end = time.monotonic() + timeout
    with _lock:
        while _outstanding > 0:
            left = end - time.monotonic()
            if left <= 0:
                return False
            _lock.wait(min(left, 0.2))
    return True


def _refresh_index(root: Path, pdir: Path) -> None:
    from app.services import product_archive as pa
    prod = pa.read_json(pdir / "product.json", {}) or {}
    try:
        pid = int(prod.get("id") or pdir.name.split("-", 1)[0])
    except ValueError:
        return
    pa.update_index_entry(root, {"id": pid, "title": prod.get("title") or pdir.name}, pdir)


def _domain_of(url: Any = None, domain: Any = None) -> str:
    d = str(domain or "").strip().lower()
    if not d and url:
        d = (urlparse(str(url)).hostname or "").lower()
    return d.removeprefix("www.")


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ----------------------------------------------------------------------------- pages
def current_scrape_page(scraped: Any = None) -> str:
    """The raw page the price of THIS task's last cascade scrape was read from ('' when there is none worth keeping).
    Call it in the same task that awaited the cascade (the page lives in task-local context variables)."""
    try:
        if scraped is not None and getattr(scraped, "price_source", None) in ("SEARCH_CARD", "THIRD_PARTY_READER"):
            return ""                      # the price did not come from the store's page: nothing to keep as "the page"
        from app.scraper import cascade as c
        html = c._LAST_HTML.get() or c.LAST_SEEN_PAGE.get() or ""
        if not html or c.is_challenge_page(html):
            return ""
        return html
    except Exception:
        return ""


def note_page(product_id: Optional[int], url: str, html: Optional[str], layer: Optional[str] = None, kind: str = "scrape",
              domain: Optional[str] = None, observed_at: Optional[str] = None, with_source_header: bool = True) -> bool:
    """Queue the raw page a price was read from (gzipped, newest 3 per store). `kind` is the filename tag (scrape / rescrape / ingest / ext)."""
    try:
        if not enabled() or not product_id or not html or len(html) > MAX_PAGE_CHARS:
            return False
        dom = _domain_of(url, domain)
        if not dom:
            return False
        at = observed_at or _iso_now()
        pid = int(product_id)

        def job() -> bool:
            import re
            from app.services import product_archive as pa
            root = _root()
            pdir = _existing_pdir(root, pid)
            if pdir is None:
                return False
            target = pa.archive_page(pdir, dom, html, url if with_source_header else "", at, kind=kind)
            if target is None:
                return True
            folder = Path(target).parent
            with pa._IO_LOCK:
                idx = pa.read_json(folder / "index.json", {}) or {}
                pages = dict(idx.get("pages") or {})
                rec = pages.get(Path(target).name) or {"url": url, "layer": layer, "observed_at": at, "kind": kind,
                                                       "sha256": hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest(), "bytes": len(html)}
                rec["last_seen_at"] = at
                pages[Path(target).name] = rec
                pages = {k: v for k, v in pages.items() if (folder / k).exists()}
                pa.atomic_write_json(folder / "index.json", {"schema_version": pa.SCHEMA_VERSION, "pages": pages})
            _refresh_index(root, pdir)
            return True

        return _submit(job, "page", pid)
    except Exception:
        logger.debug("note_page failed", exc_info=True)
        return False


# ----------------------------------------------------------------------------- events
def note_event(product_id: Optional[int], event_type: str, detail: Any = None, store: Optional[str] = None) -> bool:
    try:
        if not enabled() or not product_id:
            return False
        pid, ts = int(product_id), _iso_now()

        def job() -> bool:
            from app.services import product_archive as pa
            root = _root()
            pdir = _existing_pdir(root, pid)
            if pdir is None:
                return False
            pa.record_event(pid, event_type, detail, store, root=root, ts=ts)
            _refresh_index(root, pdir)
            return True

        return _submit(job, "event", pid)
    except Exception:
        logger.debug("note_event failed", exc_info=True)
        return False


def note_discovery(product_id: Optional[int], decision: str, item: Optional[Dict[str, Any]] = None, reason: str = "", phase: str = "foreground", **extra: Any) -> bool:
    """One discovery decision for one candidate store: decision is accepted / rejected / pending (or 'summary' for a phase outcome)."""
    try:
        item = item or {}
        detail = {"decision": decision, "reason": reason or None, "phase": phase,
                  "url": item.get("url"), "title": item.get("title"), "price": item.get("price"), "currency": item.get("currency"),
                  "similarity_score": item.get("similarity_score")}
        detail.update(extra)
        detail = {k: v for k, v in detail.items() if v is not None}
        return note_event(product_id, "discovery", detail, _domain_of(item.get("url"), item.get("domain")) or None)
    except Exception:
        logger.debug("note_discovery failed", exc_info=True)
        return False


# ----------------------------------------------------------------------------- images
def _image_hash(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]        # the archive's own naming (product_archive.write_product_archive / archive_image)


def _merge_image_entry(entries: Dict[str, Dict[str, Any]], url: str, store: Optional[str], rank: Optional[int], source: Optional[str], now: str) -> Dict[str, Any]:
    e = entries.setdefault(url, {"url": url, "first_seen": now})
    e["hash"] = _image_hash(url)
    if store:
        e["stores"] = sorted(set(e.get("stores") or []) | {store})
        if rank is not None:
            ranks = dict(e.get("ranks") or {})
            ranks[store] = rank if store not in ranks else min(ranks[store], rank)
            e["ranks"] = ranks
            e["rank"] = min(ranks.values())
    if source:
        e["sources"] = sorted(set(e.get("sources") or []) | {source})
    return e


def note_images(product_id: Optional[int], urls: Optional[Iterable[str]], store: Optional[str] = None, source: str = "scrape", primary: Optional[str] = None) -> bool:
    """Record the image URLs a store showed for the product, in the store's order (rank 0 = first / best)."""
    try:
        if not enabled() or not product_id:
            return False
        ordered: List[str] = []
        for u in ([primary] if primary else []) + list(urls or []):
            if isinstance(u, str) and u.startswith(("http://", "https://")) and u not in ordered:
                ordered.append(u)
        if not ordered:
            return False
        pid, dom, now = int(product_id), _domain_of(None, store), _iso_now()

        def job() -> bool:
            from app.services import product_archive as pa
            root = _root()
            pdir = _existing_pdir(root, pid)
            if pdir is None:
                return False
            with pa._IO_LOCK:
                (pdir / "images").mkdir(exist_ok=True)
                old = pa.read_json(pdir / "images" / "index.json", {}) or {}
                entries = {i["url"]: i for i in old.get("images", []) if isinstance(i, dict) and i.get("url")}
                for rank, u in enumerate(ordered):
                    _merge_image_entry(entries, u, dom or None, rank, source, now)
                pa.write_json_if_changed(pdir / "images" / "index.json", {"schema_version": pa.SCHEMA_VERSION, "primary": old.get("primary") or primary,
                                                                           "images": list(entries.values()), "updated_at": now})
            _refresh_index(root, pdir)
            return True

        return _submit(job, "images", pid)
    except Exception:
        logger.debug("note_images failed", exc_info=True)
        return False


def note_staged_image(product_id: Optional[int], url: str, raw: Optional[bytes], content_type: str = "", staged_path: Optional[Path] = None) -> bool:
    """The staging code downloaded `raw` for `url` and produced `staged_path`: keep the original by hash and record both in images/index.json."""
    try:
        if not enabled() or not product_id or not url:
            return False
        if raw is not None and len(raw) > MAX_IMAGE_BYTES:
            raw = None
        pid, now = int(product_id), _iso_now()
        staged = Path(staged_path) if staged_path else None

        def job() -> bool:
            from app.services import product_archive as pa
            root = _root()
            pdir = _existing_pdir(root, pid)
            if pdir is None:
                return False
            fname = None
            if raw:
                f = pa.archive_image(pid, url, raw, content_type, root=root)
                fname = f.name if f else None
            with pa._IO_LOCK:
                (pdir / "images").mkdir(exist_ok=True)
                old = pa.read_json(pdir / "images" / "index.json", {}) or {}
                entries = {i["url"]: i for i in old.get("images", []) if isinstance(i, dict) and i.get("url")}
                e = _merge_image_entry(entries, url, None, None, "staging", now)
                if fname:
                    e["file"] = fname
                    e["content_sha256"] = hashlib.sha256(raw).hexdigest()
                    e["bytes"] = len(raw)
                if staged is not None:
                    try:
                        rel = staged.resolve().relative_to(pdir.resolve()).as_posix()
                    except (ValueError, OSError):
                        rel = str(staged)
                    e["staged"] = sorted(set(e.get("staged") or []) | {rel})
                pa.write_json_if_changed(pdir / "images" / "index.json", {"schema_version": pa.SCHEMA_VERSION, "primary": old.get("primary"),
                                                                           "images": list(entries.values()), "updated_at": now})
            _refresh_index(root, pdir)
            return True

        return _submit(job, "staged_image", pid)
    except Exception:
        logger.debug("note_staged_image failed", exc_info=True)
        return False


# ----------------------------------------------------------------------------- specs / rewrite
def note_specs(product_id: Optional[int]) -> bool:
    """specs_cache.json changed: have the archive writer rewrite the product (it reads the cache into specs.json). Call on the event loop."""
    try:
        if not enabled() or not product_id:
            return False
        from app.services import product_archive as pa
        pa.schedule_product(int(product_id))
        return True
    except Exception:
        logger.debug("note_specs failed", exc_info=True)
        return False
