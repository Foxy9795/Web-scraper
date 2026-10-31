"""CATALOG.md / CATALOG.json for the data directory: every folder and file the app keeps, what it is, how it is named and dated, how much there is and from when to when.

Written at startup and once a day with the database backup, so the data directory always explains itself (a person, or Claude, can open CATALOG.md and know where
everything is). Reading only: it counts files and sizes; it never opens, moves or deletes data."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.config import settings

logger = logging.getLogger("pricehound.data_catalog")

# name -> (what it holds, how its files are named and dated)
KNOWN: Dict[str, tuple] = {
    "products": ("Product archive: one folder per tracked product with its listings, price history, delivery facts, reviews and the last saved pages.", "<product id>-<slug>/ ; files product.json, specs.json, events.jsonl, <store>/listing.json, price_history.jsonl, pages/<YYYYMMDD-HHMMSS>.html.gz; root INDEX.json + README.md"),
    "extension_pages": ("Pages the owner's own browser sent (what the extension read), kept for investigating wrong or missing prices.", "<YYYYMMDD-HHMMSS>_<host>_<priced|noprice>_<sha8>.html ; index.jsonl has url, outcome, reason, bytes, saved_at per page; at most 10 per store"),
    "search_results": ("Saved store searches.", "<YYYY>/<MM>/<search id>.json ; index.jsonl ; pages/<search id>/<domain>.html.gz (last 5 searches); README.md has the schema"),
    "all_scraped": ("Everything scraped, kept only while Settings -> Developer -> Store all scraped data is on (off by default). Grows without limit.", "<YYYY-MM>/<domain>/records.jsonl (one JSON line per saved reading) ; <YYYY-MM>/searches/pages/<search id>/<domain>.html.gz (whole search pages) ; <YYYY-MM>/new_arrivals/<domain>.jsonl (every new-arrivals product read) ; <YYYY-MM>/<domain>/<YYYYMMDD-HHMMSS>_<digest>.html.gz (every page the browser extension sent)"),
    "removals": ("Listings removed because the store's own page said 404.", "<YYYY-MM>.jsonl, one dated line per removal (listing id, product id, url, last price)"),
    "backups": ("Database copies and archive zips.", "pricehound-db-<YYYYMMDD-HHMMSS>.sqlite (one a day, newest 7) ; pricehound-archive-<YYYYMMDD-HHMMSS>.zip (newest 7)"),
    "logs": ("Server log, size-capped.", "pricehound.log (+ .1 to .5 rotated, 10 MB each)"),
    "image_cache": ("Resized pictures served by the image proxy (can be deleted at any time).", "<sha256 of source+size>.cache"),
    "rate_cards": ("Forwarder rate cards the owner entered.", "<provider>.json"),
    "browser_profiles": ("Browser profiles used by the headless tools (unencrypted, can be deleted).", "<tool>/<profile>"),
    "image_staging": ("Product photos placed on the theme background (no longer shown; can be deleted).", "<sha256>.webp"),
}
FILES: Dict[str, str] = {
    "new_arrivals.json": "New arrivals sweep: one object keyed by product address, capped at 12,000 items (rewritten every sweep).",
    "banned_hosts.json": "Stores that blocked the owner's address: host -> since, why (never contacted for 14 days).",
    "fx_rates.json": "Live exchange rates (refreshed every 6 hours).",
    "store_capabilities.json": "What each store's search can do (learned).",
    "scheduler_settings.json": "Automatic re-scrape interval.",
    ".dev_secret_key": "Development signing key generated once (never share or commit).",
    "auto_discovery.json": "Settings of the old automatic discovery (off on purpose).",
    "domain_strategies.json": "Which fetch strategy worked for each store (learned by the scraper).",
    "geo_cache.json": "Postcode and city lookups already made (so the free lookup services are asked once).",
    "pricehound.db": "Empty stub: the live database is backend/pricehound.db; its daily copies are in backups/.",
    "specs_cache.json": "Product specifications already read from store pages.",
    "unconfirmed_verifier.json": "State of the background verifier of unverified prices.",
}


def _scan(path: str) -> Dict[str, Any]:
    count, size, oldest, newest = 0, 0, None, None
    for base, _dirs, files in os.walk(path):
        for name in files:
            try:
                st = os.stat(os.path.join(base, name))
            except OSError:
                continue
            count += 1
            size += st.st_size
            oldest = st.st_mtime if oldest is None else min(oldest, st.st_mtime)
            newest = st.st_mtime if newest is None else max(newest, st.st_mtime)
    day = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d") if t else None
    return {"files": count, "bytes": size, "oldest": day(oldest), "newest": day(newest)}


def build_catalog(data_dir: str = None) -> Dict[str, Any]:
    root = data_dir or settings.data_path("x", "x").rsplit(os.sep, 2)[0]
    rows: List[Dict[str, Any]] = []
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if name.startswith("CATALOG"):
            continue
        full = os.path.join(root, name)
        if os.path.isdir(full):
            what, naming = KNOWN.get(name, ("(not described yet: add it to services/data_catalog.py KNOWN)", ""))
            rows.append({"name": name + "/", "kind": "folder", "what": what, "naming": naming, **_scan(full)})
        else:
            rows.append({"name": name, "kind": "file", "what": FILES.get(name, "(not described yet: add it to services/data_catalog.py FILES)"), "naming": "", **_scan_file(full)})
    catalog = {"generated_at": datetime.now(timezone.utc).isoformat(), "data_dir": root, "entries": rows}
    try:
        with open(os.path.join(root, "CATALOG.json"), "w", encoding="utf-8") as fh:
            json.dump(catalog, fh, indent=1)
        lines = ["# PriceHound data catalog", "", f"Generated {catalog['generated_at']} for `{root}`. Every entry: what it is, how its files are named and dated, how much there is, oldest and newest file date.", "",
                 "| Entry | What it holds | Naming / dating | Files | Size (MB) | Oldest | Newest |", "|---|---|---|---:|---:|---|---|"]
        for r in rows:
            lines.append(f"| `{r['name']}` | {r['what']} | {r['naming'] or '-'} | {r['files']} | {r['bytes'] / 1_048_576:.1f} | {r['oldest'] or '-'} | {r['newest'] or '-'} |")
        with open(os.path.join(root, "CATALOG.md"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError:
        logger.debug("could not write the data catalog", exc_info=True)
    return catalog


def _scan_file(path: str) -> Dict[str, Any]:
    try:
        st = os.stat(path)
    except OSError:
        return {"files": 1, "bytes": 0, "oldest": None, "newest": None}
    day = datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%d")
    return {"files": 1, "bytes": st.st_size, "oldest": day, "newest": day}
