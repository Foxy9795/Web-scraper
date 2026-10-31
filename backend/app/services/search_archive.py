"""
Saved store searches: every search run on the Search page is written to disk in one fixed, labelled format, so it can be reopened, exported and compared later
without asking any store again.

Layout (inside the runtime data directory, `settings.data_path`):

    search_results/README.md                      the field list below, for whoever opens the folder
    search_results/index.jsonl                    one line per saved search: id, query, times, counts, status, file
    search_results/<YYYY>/<MM>/<search_id>.json   the whole search: header + every product found, each product labelled

`search_id` looks like `20261026T123456Z_ab12cd`. A saved product is a SEARCH CARD: what a store's own search box showed (title, price, picture, address). It is never a
verified product-page reading, so it is labelled `price_status = "search_result_unverified"` and it never writes price history (CLAUDE.md: search-card prices write no history).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from app.core.config import settings

SCHEMA_VERSION = 1
# 2 = results are read card by card (Amazon), repeats are dropped, accessories are labelled. Searches saved before that have no `search_logic`.
SEARCH_LOGIC = 2
ID_RE = re.compile(r"^\d{8}T\d{6}Z_[0-9a-f]{6}$")
_LOCK = threading.Lock()
logger = logging.getLogger(__name__)
KEEP_PAGE_FOLDERS = 5      # the stores' search pages are kept (for offline re-reading) for this many latest searches

README = """# Saved store searches

One file per search (`<YYYY>/<MM>/<search_id>.json`) plus `index.jsonl` (one line per search).

## Search file
- `schema_version`  format number of this file
- `search_logic`  2 = read card by card, repeats dropped, accessories labelled (older files have none: they are labelled and de-duplicated when opened, the file itself is not changed)
- `search_id`, `query`  what was asked
- `scope`  `relevant_stores` (stores that sell this kind of product) or `all_stores`
- `started_at`, `finished_at`  UTC times (ISO 8601)
- `status`  `complete` (every asked store answered or timed out), `stopped` (the person pressed Stop: what had arrived is kept), `failed`. Each store gets 60 seconds; one that did not answer in that time counts as asked and gave no products. Leaving the page does not stop a search
- `stores_registered`, `stores_asked`, `stores_answered`, `stores_with_products`  counts
- `products`  number of products saved
- `store_status_counts`, `store_outcomes`  how EVERY store answered: `domain`, `path` (dedicated / shopify / woo / html / magento / unknown), `status` (`products`, `no_matching_products` = its search page was read and nothing matched, `no_search_page`, `blocked` = the store refuses automatic readers, `needs_javascript` = results are drawn by script, `rendered_products` / `rendered_no_matching` = the store's search page was opened in a headless browser after the plain read found nothing and the scripts' results were read (this answer replaces the plain one; `path` is `rendered`), `timeout`, `error`), `products`, `seconds`
- `pages/<search_id>/<domain>.html.gz`  the search page each store answered with, kept for offline re-reading
- `items`  the products, in the order they arrived (see below)

## Item (one product a store's own search showed)
- `item_id`  stable id of the product address (first 12 hex of its SHA-1), the same across searches
- `rank`  arrival order, starting at 1
- `title`, `url`, `image_url`  as the store showed them
- `price`, `currency`  the store's own search-result price in its own currency (null when the store showed none)
- `in_stock`  true / false / null (null = the search result did not say)
- `kind`  `product`, or `accessory` (a case, film, cable, guide... named by `kind_reason`, the word that gave it away; never set when the person searched for that word). The page hides accessories until asked
- `stock`  the same as a word: `in_stock`, `out_of_stock` or `not_stated`
- `store_name`, `store_domain`, `store_country`, `store_region`  who sold it and where (region from the domain: US, IN, UK, EU, JP, CA, AU, OTHER)
- `found_at`  when this product arrived (UTC)
- `source`  always `store_own_search`
- `price_status`  always `search_result_unverified`: not a product-page reading, never used for price history, alerts or totals
- `query`  the search it came from
"""


def _prune_pages(keep: int) -> None:
    import shutil
    base = root() / "pages"
    try:
        folders = sorted([f for f in base.iterdir() if f.is_dir()], key=lambda f: f.name)
    except OSError:
        return
    for f in folders[: max(0, len(folders) - keep)]:
        shutil.rmtree(f, ignore_errors=True)


def _count(values) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return out


def root() -> Path:
    p = Path(settings.data_path("search_results", ".keep")).parent
    readme = p / "README.md"
    if not readme.exists():
        try:
            readme.write_text(README, encoding="utf-8")
        except OSError:
            pass
    return p


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(at: Optional[datetime] = None) -> str:
    return f"{(at or _now()).strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(3)}"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class SearchRun:
    """One search while it is running. Items are labelled when they are added; `finish` writes the file and the index line."""

    def __init__(self, query: str, scope: str, stores_registered: int, stores_asked: int):
        self.started = _now()
        self.search_id = new_id(self.started)
        self.query = query
        self.scope = scope
        self.stores_registered = stores_registered
        self.stores_asked = stores_asked
        self.stores_answered = 0
        self.stores_with_products: set = set()
        self.items: List[Dict[str, Any]] = []
        self.store_outcomes: List[Dict[str, Any]] = []     # one record per store asked: how it answered
        self._saved = False
        self._checkpoint_at = time.monotonic()
        self._checkpoint_items = 0

    def add(self, domain: str, store_name: str, region: str, country: Optional[str], hits: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Labels and keeps the new products of one store; returns the labelled items (the same objects the page receives)."""
        out = []
        for pos, h in enumerate(hits, 1):
            stock = h.get("in_stock")
            item = {
                "item_id": hashlib.sha1(str(h.get("url") or "").encode("utf-8")).hexdigest()[:12],
                "rank": len(self.items) + 1,
                "title": h.get("title"),
                "url": h.get("url"),
                "image_url": h.get("image_url"),
                "price": h.get("price"),
                "currency": h.get("currency"),
                "in_stock": stock,
                "rating": h.get("rating"),
                "review_count": h.get("review_count"),
                "store_pos": h.get("store_pos") or pos,
                "kind": h.get("kind") or "product",
                "kind_reason": h.get("kind_reason"),
                "stock": "in_stock" if stock is True else "out_of_stock" if stock is False else "not_stated",
                "store_name": store_name,
                "store_domain": domain,
                "store_country": country,
                "store_region": region,
                "found_at": _iso(_now()),
                "source": "store_own_search",
                "price_status": "search_result_unverified",
                "query": self.query,
            }
            from app.services.arrivals_categories import classify
            from app.services.search_rank import relevance
            item["relevance"] = relevance(item, self.query)
            item["category"] = classify(str(item.get("title") or ""))       # a kind of product only when the title names one (used to say "not comparable")
            self.items.append(item)
            out.append(item)
        if out:
            self.stores_with_products.add(domain)
        self._checkpoint()
        return out

    def _checkpoint(self) -> None:
        """Writes what has been found so far to `partial/<search id>.json` every 30 s (or 150 new products), so a restart in the middle of a long search
        loses nothing: `recover_partials()` turns what is left into a normal saved search (status 'stopped') the next time the server starts."""
        if self._saved or (time.monotonic() - self._checkpoint_at < 30 and len(self.items) - self._checkpoint_items < 150):
            return
        self._checkpoint_at, self._checkpoint_items = time.monotonic(), len(self.items)
        try:
            with _LOCK:
                _write_atomic(root() / "partial" / f"{self.search_id}.json", json.dumps({**self.header("running"), "store_outcomes": self.store_outcomes, "items": self.items}, ensure_ascii=False))
        except OSError:
            pass

    def add_store(self, outcome: Dict[str, Any]) -> None:
        if outcome.get("replaces"):       # a headless-browser answer takes the place of the plain answer for the same store
            for i, o in enumerate(self.store_outcomes):
                if o.get("domain") == outcome.get("domain"):
                    self.store_outcomes[i] = outcome
                    return
        self.store_outcomes.append(outcome)

    def save_page(self, domain: str, url: str, html: str) -> None:
        """Keeps the search page a store answered with (gzip, first 400 KB) so it can be re-read offline without asking the store again."""
        import gzip
        from app.services import data_hoard
        data_hoard.note_search_page(self.search_id, domain, url, html)      # only when Store all scraped data is on
        try:
            folder = root() / "pages" / self.search_id
            if not folder.exists():
                _prune_pages(keep=KEEP_PAGE_FOLDERS - 1)
            folder.mkdir(parents=True, exist_ok=True)
            with gzip.open(folder / f"{re.sub(r'[^a-z0-9.-]', '_', domain.lower())}.html.gz", "wt", encoding="utf-8") as fh:
                fh.write("<!-- " + url + " -->\n" + html[:400_000])
        except OSError:
            pass

    def header(self, status: str) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION, "search_id": self.search_id, "query": self.query, "scope": self.scope,
            "search_logic": SEARCH_LOGIC, "started_at": _iso(self.started), "finished_at": _iso(_now()), "status": status,
            "stores_registered": self.stores_registered, "stores_asked": self.stores_asked, "stores_answered": self.stores_answered,
            "stores_with_products": len(self.stores_with_products), "products": len(self.items),
            "store_status_counts": dict(sorted(_count(o.get("status") for o in self.store_outcomes).items())),
        }

    def finish(self, status: str = "complete") -> Optional[str]:
        """Writes the search file and its index line once; returns the search id (None when nothing was written)."""
        if self._saved:
            return self.search_id
        self._saved = True
        clear_running(self.search_id)
        try:
            (root() / "partial" / f"{self.search_id}.json").unlink(missing_ok=True)
        except OSError:
            pass
        head = self.header(status)
        try:
            base = root()
            rel = f"{self.started.strftime('%Y')}/{self.started.strftime('%m')}/{self.search_id}.json"
            with _LOCK:
                _write_atomic(base / rel, json.dumps({**head, "store_outcomes": self.store_outcomes, "items": self.items}, ensure_ascii=False, indent=1))
                with (base / "index.jsonl").open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({**head, "file": rel}, ensure_ascii=False) + "\n")
            return self.search_id
        except OSError:
            logger.warning("could not save search %s", self.search_id, exc_info=True)
            return None


def mark_running(search_id: str, started_at: str, query: str) -> None:
    """A tiny file that says a search is in progress, so a restart of the server in the middle of one still counts for the pause between searches."""
    try:
        _write_atomic(root() / "running.json", json.dumps({"search_id": search_id, "started_at": started_at, "query": query}))
    except OSError:
        pass


def read_running() -> Optional[Dict[str, Any]]:
    try:
        data = json.loads((root() / "running.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def clear_running(search_id: str) -> None:
    cur = read_running()
    if cur and cur.get("search_id") == search_id:
        try:
            (root() / "running.json").unlink()
        except OSError:
            pass


def list_runs(limit: int = 50) -> List[Dict[str, Any]]:
    """The saved searches, newest first (the index lines; a deleted file is skipped)."""
    idx = root() / "index.jsonl"
    rows: List[Dict[str, Any]] = []
    try:
        for line in idx.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and ID_RE.match(str(row.get("search_id", ""))) and (root() / str(row.get("file", ""))).exists():
                rows.append(row)
    except OSError:
        return []
    rows.sort(key=lambda r: r.get("started_at", ""), reverse=True)
    return rows[: max(1, min(limit, 500))]


def _path_for(search_id: str) -> Optional[Path]:
    if not ID_RE.match(search_id or ""):
        return None
    year, month = search_id[:4], search_id[4:6]
    p = root() / year / month / f"{search_id}.json"
    return p if p.exists() else None


def load_run(search_id: str) -> Optional[Dict[str, Any]]:
    p = _path_for(search_id)
    if p is None:
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if "search_logic" not in data:
        _backfill(data)
    from app.services.search_rank import relevance
    for it in data.get("items", []):
        if isinstance(it, dict) and "category" not in it:
            from app.services.arrivals_categories import classify
            it["category"] = classify(str(it.get("title") or ""))
        if isinstance(it, dict) and "relevance" not in it:
            it["relevance"] = relevance(it, str(data.get("query") or ""))      # saved before ranking existed: scored when opened, the file stays as saved
    return data


def _backfill(data: Dict[str, Any]) -> None:
    """An older saved search: label accessories and drop repeats in what is returned (the file on disk stays as it was saved)."""
    from app.services.search_filters import accessory_kind, canonical_url, title_key
    seen: set = set()
    kept: List[Dict[str, Any]] = []
    for it in data.get("items", []):
        keys = (canonical_url(str(it.get("url") or "")), title_key(str(it.get("store_domain") or ""), str(it.get("title") or ""), it.get("price"), it.get("currency")))
        if any(k in seen for k in keys):
            continue
        seen.update(keys)
        word = accessory_kind(str(it.get("title") or ""), str(data.get("query") or ""))
        it.setdefault("kind", "accessory" if word else "product")
        it.setdefault("kind_reason", word)
        kept.append(it)
    data["items"] = kept
    data["products"] = len(kept)


def delete_run(search_id: str) -> bool:
    p = _path_for(search_id)
    if p is None:
        return False
    try:
        p.unlink()
    except OSError:
        return False
    import shutil
    shutil.rmtree(root() / "pages" / search_id, ignore_errors=True)
    # the index keeps its line; list_runs skips lines whose file is gone
    return True


def recover_partials() -> int:
    """Called when the server starts: a search that was running when the server stopped left a checkpoint but no saved file. Its products are saved as a normal
    search with status 'stopped' (the header says it was recovered) and the checkpoint is removed. Returns how many searches were recovered."""
    folder = root() / "partial"
    if not folder.exists():
        return 0
    done = 0
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            sid = str(data.get("search_id") or "")
            started = str(data.get("started_at") or "")
            if not sid or not started:
                path.unlink(missing_ok=True)
                continue
            year, month = started[:4], started[5:7]
            rel = f"{year}/{month}/{sid}.json"
            base = root()
            if (base / rel).exists():
                path.unlink(missing_ok=True)
                continue
            data.update({"status": "stopped", "finished_at": data.get("finished_at") or started, "recovered": True, "products": len(data.get("items") or [])})
            with _LOCK:
                _write_atomic(base / rel, json.dumps(data, ensure_ascii=False, indent=1))
                head = {k: v for k, v in data.items() if k not in ("items", "store_outcomes")}
                with (base / "index.jsonl").open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({**head, "file": rel}, ensure_ascii=False) + chr(10))
            path.unlink(missing_ok=True)
            done += 1
        except (OSError, ValueError):
            logger.warning("could not recover search checkpoint %s", path, exc_info=True)
    try:
        (root() / "running.json").unlink(missing_ok=True)
    except OSError:
        pass
    return done
