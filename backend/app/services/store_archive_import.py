"""Importer: reads every coverage / owner-browser / triage run file plus the tracked products' price history and files it all
into DATA_DIR/store_archive (see services/store_archive.py), then rebuilds DATA_DIR/product_groups. Sources are only read.

Idempotent: readings are de-duplicated by id, outcomes by (file, line), raw pages by content hash, identical copies of a run file
are recognised by sha256 and skipped. A second run over unchanged sources writes nothing.

migrate_archive() runs first on every import and brings an older archive to the current layout: product folders are keyed by the
page URL (the old title-based folders are merged into them, every reading kept), a tracked listing's reading no longer carries the
tracked product's title, and folders that hold only raw pages get a store.json (or are attached to the registry store of the
same site when the domain is a www / locale variant of it). Nothing it does is lost: a folder is removed only after every reading in
it is in the store's readings.jsonl and its raw pages are copied.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services import store_archive as sa
from app.services.product_archive import atomic_write_bytes, atomic_write_json, read_json, read_jsonl, write_json_if_changed

_SKIP_PARTS = {".venv", "node_modules", "__pycache__", "cdx_toolkit", "tests", ".git", "data", "data_app", "migrations"}
_LOCALE_PREFIX = re.compile(r"^(www\d*|[a-z]{2}|en|global)\.(.+)$")


# ----------------------------------------------------------------------------- discovery
def discover_run_files(repo_root: Path) -> List[Path]:
    """backend/*.jsonl, backend/runs_*/**.jsonl, docs/coverage/**.jsonl (incl. triage/). Never data/, tests, venvs."""
    repo_root = Path(repo_root)
    found: List[Path] = []
    backend = repo_root / "backend"
    cands: List[Path] = []
    if backend.is_dir():
        cands += list(backend.glob("*.jsonl"))
        for d in backend.glob("runs_*"):
            if d.is_dir():
                cands += list(d.rglob("*.jsonl"))
    cov = repo_root / "docs" / "coverage"
    if cov.is_dir():
        cands += list(cov.rglob("*.jsonl"))
    for p in cands:
        rel_parts = set(p.relative_to(repo_root).parts[:-1])
        if rel_parts & _SKIP_PARTS:
            continue
        found.append(p)
    uniq = {str(p.resolve()): p for p in found}
    return sorted(uniq.values(), key=lambda p: (p.stat().st_mtime, str(p)))


def _rel(repo_root: Path, p: Path) -> str:
    try:
        return p.resolve().relative_to(Path(repo_root).resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_origin(rel: str) -> str:
    low = rel.lower()
    if "owner_browser" in low:
        return "owner_browser"
    if "major50_browser_check" in low:
        return "browser_check"
    if "/triage" in low:
        return "triage"
    return "coverage_run"


# ----------------------------------------------------------------------------- row classification
def normalise_row(raw: Dict[str, Any], origin: str) -> Optional[Dict[str, Any]]:
    """Any known row shape -> {domain, name, outcome, discovery, pages[], ...}; None when it is not a store row."""
    if not isinstance(raw, dict) or not raw.get("domain"):
        return None
    if isinstance(raw.get("pages"), list):
        return raw
    url = raw.get("url") or raw.get("final_url")
    page: Dict[str, Any] = {}
    if url and raw.get("price") is not None:
        page = {"url": url, "price": raw.get("price"), "currency": raw.get("currency"), "title": raw.get("title"),
                "layer": origin, "source": origin, "class": None}
    rec = dict(raw)
    rec["pages"] = [page] if page else []
    rec["outcome"] = raw.get("outcome") or raw.get("result")
    return rec


# ----------------------------------------------------------------------------- tracked products
def tracked_rows(products_root: Path) -> Tuple[List[Dict[str, Any]], Dict[str, List[Dict[str, Any]]], Dict[str, int]]:
    """Tracked listings' price history. The tracked product's title is NOT written as the page's title: it names the product the
    person tracks, not what this store's page says. Reading ids still use that title, so they stay the same as before."""
    readings: List[Dict[str, Any]] = []
    outcomes: Dict[str, List[Dict[str, Any]]] = {}
    source_rows: Dict[str, int] = {}
    root = Path(products_root)
    if not root.is_dir():
        return readings, outcomes, source_rows
    for pd in sorted(root.iterdir()):
        if not pd.is_dir() or not re.match(r"^\d+-", pd.name):
            continue
        prod = read_json(pd / "product.json", None)
        if not isinstance(prod, dict) or prod.get("id") is None:
            continue
        pid = int(prod["id"])
        sdir = pd / "stores"
        if not sdir.is_dir():
            continue
        for st in sorted(sdir.iterdir()):
            listing = read_json(st / "listing.json", {}) or {}
            domain = sa.norm_domain(listing.get("domain") or st.name)
            url = listing.get("url")
            if not url:
                continue
            run_id = f"tracked:{pid}"
            rows = []
            hist = read_jsonl(st / "price_history.jsonl")
            for h in hist:
                if h.get("price") is None and h.get("ts") is None:
                    continue
                rows.append(sa.make_reading(
                    domain, url, title=None, id_title=prod.get("title"), price=h.get("price"), currency=h.get("currency") or listing.get("currency"),
                    in_stock=h.get("in_stock"), layer=h.get("layer"), source=h.get("data_source"), cls="TRACKED", gtin=prod.get("gtin"),
                    mpn=prod.get("mpn"), ts=sa.iso(h.get("ts")), time_basis="row", run_id=run_id,
                    source_file=f"data/products/{pd.name}/stores/{st.name}/price_history.jsonl", origin="tracked", tracked_product_id=pid))
            prov = listing.get("provenance") or {}
            if listing.get("current_price") is not None and prov.get("observed_at"):
                rows.append(sa.make_reading(
                    domain, url, title=None, id_title=prod.get("title"), price=listing.get("current_price"), original_price=listing.get("original_price"),
                    currency=listing.get("currency"), in_stock=listing.get("in_stock"), layer=prov.get("layer"), source=prov.get("price_source"),
                    cls="TRACKED", gtin=prod.get("gtin"), mpn=prod.get("mpn"), ts=sa.iso(prov.get("observed_at")), time_basis="row",
                    run_id=run_id, source_file=f"data/products/{pd.name}/stores/{st.name}/listing.json", origin="tracked", tracked_product_id=pid))
            readings.extend(rows)
            layers: Dict[str, int] = {}
            for r in rows:
                if r["price"] is not None and r.get("layer"):
                    layers[r["layer"]] = layers.get(r["layer"], 0) + 1
            ts = max((r["ts"] for r in rows), default=None)
            outcomes.setdefault(domain, []).append(sa.make_outcome(
                domain, run_id=run_id, ts=ts, time_basis="row", outcome="TRACKED_LISTING", discovery="tracked", pages=1,
                priced=sum(1 for r in rows if r["price"] is not None), layers=layers, source_file=f"data/products/{pd.name}/stores/{st.name}",
                key=f"tracked:{pid}:{domain}", name=listing.get("store_name"), country=None))
            source_rows[f"data/products/{pd.name}/stores/{st.name}"] = len(rows)
    return readings, outcomes, source_rows


# ----------------------------------------------------------------------------- raw pages
_PAGE_NAME = re.compile(r"^([0-9a-f]{12})")


def import_raw_pages(repo_root: Path, root: Path, manifest: Dict[str, Any], url_by_run: Dict[str, Dict[str, str]]) -> Dict[str, int]:
    """Copy raw pages saved next to run files (<run>.jsonl.html/<domain>/<hash>.html[.gz]) into <domain>/pages/. Never moves or edits them."""
    seen = manifest.setdefault("raw_pages", {})
    copied = skipped = 0
    backend = Path(repo_root) / "backend"
    if not backend.is_dir():
        return {"copied": 0, "unchanged": 0}
    for hdir in sorted(backend.glob("*.jsonl.html")):
        if not hdir.is_dir():
            continue
        run_rel = _rel(repo_root, hdir)[: -len(".html")]
        umap = url_by_run.get(run_rel, {})
        for dom_dir in sorted(p for p in hdir.iterdir() if p.is_dir()):
            for f in sorted(p for p in dom_dir.iterdir() if p.is_file() and (p.name.endswith(".html") or p.name.endswith(".html.gz"))):
                key = _rel(repo_root, f)
                try:
                    st = f.stat()
                except OSError:
                    continue
                sig = [st.st_size, st.st_mtime_ns]
                if seen.get(key, {}).get("sig") == sig:
                    skipped += 1
                    continue
                m = _PAGE_NAME.match(f.name)
                url = umap.get(m.group(1)) if m else None
                observed = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
                dest = sa.archive_raw_page(dom_dir.name, f, root, url=url, run_id=run_rel, observed_at=observed)
                seen[key] = {"sig": sig, "stored_as": f"{sa.domain_dirname(dom_dir.name)}/pages", "url": url}
                if dest:
                    copied += 1
                else:
                    skipped += 1
    return {"copied": copied, "unchanged": skipped}


# ----------------------------------------------------------------------------- migration to the current layout
def _registry_domain(folder: str) -> Optional[str]:
    """The registry store a folder's domain is a www / locale variant of (exact match first), else None."""
    try:
        from app.services.store_registry import find_store_by_domain
    except Exception:
        return None
    cands = [folder]
    m = _LOCALE_PREFIX.match(folder)
    if m:
        cands.append(m.group(2))
    for c in cands:
        s = find_store_by_domain(c)
        if s and s.get("domain"):
            return sa.norm_domain(s["domain"])
    return None


def _jsonl_bytes(rows: List[Dict[str, Any]]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows).encode("utf-8")


def _write_if_different(path: Path, data: bytes) -> bool:
    try:
        if path.read_bytes() == data:
            return False
    except OSError:
        pass
    atomic_write_bytes(path, data)
    return True


def _normalise_stored(r: Dict[str, Any], domain: str, store_name: Optional[str] = None) -> Dict[str, Any]:
    r = dict(r)
    r.setdefault("domain", domain)
    filed = r.get("title")
    if r.get("origin") == "tracked" and filed is not None:
        r["title"] = None                                  # the tracked product's name is not this page's title
    elif filed and store_name and str(filed).strip().lower() == str(store_name).strip().lower():
        r["title"] = None                                  # a store's name was filed as a page title: it is not a product title
    if r.get("title") is None and filed is not None:
        r["title_as_filed"] = filed                        # the value that was stored before, kept for audit
    r["product_key"] = sa.product_key(gtin=r.get("gtin"), mpn=r.get("mpn"), title=r.get("title"), url=r.get("url"))
    if r.get("title") and not sa.clean_page_title(r["title"]):
        r["title_status"] = "block_page"
    return r


def _merge_pages(src: Path, dst: Path, root: Path) -> int:
    """Copy (never move) raw pages from an orphan folder into the registry store's pages; returns files copied."""
    copied = 0
    src_idx = read_json(src / "index.json", {}) or {}
    src_pages = src_idx.get("pages") if isinstance(src_idx.get("pages"), dict) else {}
    dst.mkdir(parents=True, exist_ok=True)
    dst_idx_path = dst / "index.json"
    dst_idx = read_json(dst_idx_path, {}) or {}
    dpages = dst_idx.get("pages") if isinstance(dst_idx.get("pages"), dict) else {}
    names = set(src_pages) | {p.name for p in src.glob("*.html.gz")}
    for name in sorted(names):
        s = src / name
        d = dst / name
        if not s.is_file():
            continue
        if not d.exists():
            shutil.copyfile(s, d)
            if d.stat().st_size != s.stat().st_size or _sha256(d) != _sha256(s):
                raise RuntimeError(f"raw page copy failed for {s}")
            copied += 1
        entry = dict(dpages.get(name) or src_pages.get(name) or {"file": name})
        for field in ("urls", "runs", "origin_files"):
            merged = list(entry.get(field) or [])
            for v in (src_pages.get(name) or {}).get(field) or []:
                if v not in merged:
                    merged.append(v)
            entry[field] = merged
        dpages[name] = entry
    atomic_write_json(dst_idx_path, {"schema_version": sa.SCHEMA_VERSION, "domain": dst.name, "pages": dpages})
    return copied


def migrate_archive(root: Path) -> Dict[str, int]:
    """Bring DATA_DIR/store_archive to the current layout. Idempotent: a second run over its own output changes nothing."""
    stats = {"stores": 0, "readings": 0, "readings_recovered": 0, "titles_cleared": 0, "product_folders": 0,
             "product_folders_merged_away": 0, "orphans_created": 0, "orphans_attached": 0, "pages_copied": 0}
    root = Path(root)
    if not root.is_dir():
        return stats
    folders = sorted(p for p in root.iterdir() if p.is_dir())
    orphans: List[Path] = []
    for sd in folders:
        spath = sd / "readings.jsonl"
        pdir = sd / "products"
        if not (sd / "store.json").exists() and not spath.exists() and not pdir.is_dir():
            orphans.append(sd)
            continue
        store_json = read_json(sd / "store.json", {}) or {}
        domain = sa.norm_domain(store_json.get("domain") or sd.name)
        stats["stores"] += 1
        store_rows = read_jsonl(spath)
        ids = {r["id"] for r in store_rows if r.get("id")}
        old_names = set()
        if pdir.is_dir():
            for p in sorted(pdir.iterdir()):
                if not p.is_dir():
                    continue
                old_names.add(p.name)
                for r in read_jsonl(p / "readings.jsonl"):           # keep every reading an old folder held
                    if r.get("id") and r["id"] not in ids:
                        store_rows.append(r)
                        ids.add(r["id"])
                        stats["readings_recovered"] += 1
        rows: List[Dict[str, Any]] = []
        seen = set()
        for r in store_rows:
            rid = r.get("id")
            if not rid or rid in seen:
                continue
            seen.add(rid)
            before_title = r.get("title")
            nr = _normalise_stored(r, domain, store_json.get("name"))
            if r.get("origin") == "tracked" and before_title is not None:
                stats["titles_cleared"] += 1
            rows.append(nr)
        stats["readings"] += len(rows)
        if rows:
            _write_if_different(spath, _jsonl_bytes(rows))
        by_key: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_key[r["product_key"]].append(r)
        new_names = set()
        for key, krows in by_key.items():
            pd = sa.product_dir_for(domain, key, root)
            new_names.add(pd.name)
            stats["product_folders"] += 1
            _write_if_different(pd / "readings.jsonl", _jsonl_bytes(krows))
            write_json_if_changed(pd / "product.json", sa.product_doc(domain, key, krows, pd.name))
        for name in sorted(old_names - new_names):
            shutil.rmtree(pdir / name)
            stats["product_folders_merged_away"] += 1
        if rows or (sd / "store.json").exists():
            sa.update_store(domain, [], len(rows), {}, root)

    for sd in orphans:
        target = _registry_domain(sd.name)
        if target and sa.domain_dirname(target) != sd.name:
            dst = sa.store_dir(target, root)
            stats["pages_copied"] += _merge_pages(sd / "pages", dst / "pages", root) if (sd / "pages").is_dir() else 0
            shutil.rmtree(sd)
            sa.update_store(target, [], sa.count_readings(target, root), {}, root)
            stats["orphans_attached"] += 1
        else:
            sa.update_store(sd.name, [], 0, {}, root)                 # a store.json that says only what is known: raw pages
            stats["orphans_created"] += 1
    return stats


# ----------------------------------------------------------------------------- main import
def write_index(root: Path) -> int:
    root = Path(root)
    rows = []
    for sd in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        s = read_json(sd / "store.json", None)
        if not isinstance(s, dict):
            continue
        lo = s.get("latest_outcome") or {}
        pages = sd / "pages"
        rows.append({
            "domain": s.get("domain"), "folder": sd.name, "name": s.get("name"), "country": s.get("country"), "registry_group": s.get("registry_group"),
            "source": s.get("source") or "archive", "pages_only": s.get("source") == "pages_only",
            "latest_outcome": lo.get("outcome"), "failure_reason": lo.get("failure_reason"), "wall_type": lo.get("wall_type"),
            "layer_that_worked": s.get("layer_that_worked"), "reading_count": s.get("reading_count"), "product_count": s.get("product_count"),
            "has_raw_pages": pages.is_dir(), "first_seen": s.get("first_seen"), "last_seen": s.get("last_seen")})
    pages_only = sorted(r["domain"] for r in rows if r["pages_only"])
    write_json_if_changed(root / "INDEX.json", {"schema_version": sa.SCHEMA_VERSION, "store_count": len(rows),
                                                "pages_only_count": len(pages_only), "pages_only": pages_only,
                                                "reading_total": sum(int(r["reading_count"] or 0) for r in rows),
                                                "product_total": sum(int(r["product_count"] or 0) for r in rows),
                                                "stores": rows, "updated_at": sa.now_iso()})
    rd = root / "README.md"
    if not rd.exists() or rd.read_text(encoding="utf-8", errors="replace") != sa.README_TEXT:
        sa.atomic_write_bytes(rd, sa.README_TEXT.encode("utf-8"))
    return len(rows)


def run_import(repo_root: Path, data_dir: Path, *, files: Optional[Iterable[Path]] = None, with_tracked: bool = True, with_pages: bool = True,
               with_groups: bool = True, log=None, migrate: bool = True) -> Dict[str, Any]:
    log = log or (lambda *_: None)
    repo_root, data_dir = Path(repo_root), Path(data_dir)
    root = data_dir / "store_archive"
    root.mkdir(parents=True, exist_ok=True)
    migration = migrate_archive(root) if migrate else {}
    log(f"migration: {migration}")
    manifest = read_json(root / "SOURCES.json", None) or {}
    manifest_files: Dict[str, Any] = manifest.get("files") if isinstance(manifest.get("files"), dict) else {}
    manifest["files"] = manifest_files
    file_list = list(files) if files is not None else discover_run_files(repo_root)
    file_list = sorted(file_list, key=lambda p: (Path(p).stat().st_mtime, str(p)))

    readings_by_domain: Dict[str, List[Dict[str, Any]]] = {}
    outcomes_by_domain: Dict[str, List[Dict[str, Any]]] = {}
    source_rows_by_domain: Dict[str, Dict[str, int]] = {}
    url_by_run: Dict[str, Dict[str, str]] = {}
    seen_sha: Dict[str, str] = {e["sha256"]: k for k, e in manifest_files.items() if isinstance(e, dict) and e.get("sha256") and not e.get("duplicate_of")}
    stats = {"files": 0, "duplicate_files": 0, "rows": 0, "malformed_rows": 0, "skipped_rows": 0, "readings_seen": 0}

    for path in file_list:
        path = Path(path)
        rel = _rel(repo_root, path)
        try:
            sha = _sha256(path)
            st = path.stat()
        except OSError:
            continue
        stats["files"] += 1
        entry = {"sha256": sha, "size": st.st_size, "mtime": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()}
        first = seen_sha.get(sha)
        if first and first != rel:
            manifest_files[rel] = {**entry, "duplicate_of": first, "rows": manifest_files.get(rel, {}).get("rows", 0)}
            stats["duplicate_files"] += 1
            continue
        seen_sha[sha] = rel
        origin = _file_origin(rel)
        counted = "NOT_COUNTED" not in path.name
        run_id = rel
        mtime_iso = entry["mtime"]
        rows = malformed = skipped = n_read = 0
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except ValueError:
                    malformed += 1
                    continue
                rec = normalise_row(raw, origin)
                if rec is None:
                    skipped += 1
                    continue
                try:
                    rrows, outcome = sa.rows_from_store_row(rec, run_id=run_id, source_file=rel, ts=mtime_iso, time_basis="file_mtime",
                                                            origin=origin, key=f"{rel}#{lineno}", counted=counted)
                except Exception:
                    malformed += 1
                    continue
                domain = sa.norm_domain(rec.get("domain"))
                if not domain:
                    skipped += 1
                    continue
                rows += 1
                readings_by_domain.setdefault(domain, []).extend(rrows)
                outcomes_by_domain.setdefault(domain, []).append(outcome)
                source_rows_by_domain.setdefault(domain, {})[rel] = source_rows_by_domain.setdefault(domain, {}).get(rel, 0) + len(rrows)
                n_read += len(rrows)
                um = url_by_run.setdefault(rel, {})
                for r in rrows:
                    um[hashlib.sha1(r["url"].encode()).hexdigest()[:12]] = r["url"]
        stats["rows"] += rows
        stats["malformed_rows"] += malformed
        stats["skipped_rows"] += skipped
        stats["readings_seen"] += n_read
        manifest_files[rel] = {**entry, "origin": origin, "rows": rows, "readings": n_read, "malformed_rows": malformed, "skipped_rows": skipped,
                               "counted": counted}

    tracked_stats = {"readings_seen": 0}
    if with_tracked:
        trs, tout, tsrc = tracked_rows(data_dir / "products")
        for r in trs:
            readings_by_domain.setdefault(r["domain"], []).append(r)
        for d, outs in tout.items():
            outcomes_by_domain.setdefault(d, []).extend(outs)
        for r_domain in {r["domain"] for r in trs}:
            source_rows_by_domain.setdefault(r_domain, {})
        for r in trs:
            sr = source_rows_by_domain[r["domain"]]
            sr[r["source_file"]] = sr.get(r["source_file"], 0) + 1
        tracked_stats["readings_seen"] = len(trs)
        for k, n in tsrc.items():
            manifest_files[k] = {"origin": "tracked", "rows": n}

    added_total = dup_total = 0
    for domain in sorted(set(readings_by_domain) | set(outcomes_by_domain)):
        rows = readings_by_domain.get(domain, [])
        res = sa.append_readings(rows, root)
        added_total += res["added"]
        dup_total += res["duplicates"]
        sa.update_store(domain, outcomes_by_domain.get(domain, []), sa.count_readings(domain, root), source_rows_by_domain.get(domain, {}), root)
    log(f"readings added {added_total}, duplicates skipped {dup_total}")

    pages_stats = {"copied": 0, "unchanged": 0}
    if with_pages:
        pages_stats = import_raw_pages(repo_root, root, manifest, url_by_run)

    manifest["schema_version"] = sa.SCHEMA_VERSION
    manifest["updated_at"] = sa.now_iso()
    write_json_if_changed(root / "SOURCES.json", manifest)
    store_count = write_index(root)

    out: Dict[str, Any] = {"stores": store_count, "readings_added": added_total, "readings_duplicates_skipped": dup_total, "files": stats,
                           "tracked": tracked_stats, "raw_pages": pages_stats, "migration": migration}
    idx = read_json(root / "INDEX.json", {}) or {}
    out["readings_total"] = idx.get("reading_total")
    out["products_total"] = idx.get("product_total")
    if with_groups:
        from app.services.product_groups import rebuild_groups
        out["groups"] = rebuild_groups(data_dir)
    return out
