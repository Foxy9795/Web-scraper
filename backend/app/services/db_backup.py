"""Daily copy of the SQLite database (users, alerts, every price reading, stock events, scrape attempts).

The product archive zips never included the database, and the only copy of `pricehound.db` was one made by hand. SQLite's own online backup API makes a
consistent copy while the server keeps writing; the newest `KEEP` copies are kept in `DATA_DIR/backups`, and nothing is written for a database that is
not SQLite or does not exist.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.core.config import settings

logger = logging.getLogger("pricehound.service.db_backup")

KEEP = 7
PREFIX = "pricehound-db-"


def _db_file() -> Optional[Path]:
    url = str(settings.DATABASE_URL)
    if not url.startswith("sqlite"):
        return None
    path = url.split("///", 1)[-1]
    p = Path(path)
    return p if p.exists() else None


def table_counts(db: Path) -> dict:
    """Row count of every table of a database file (opened read-only)."""
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
        return {n: con.execute(f'select count(*) from "{n}"').fetchone()[0] for n in names}
    finally:
        con.close()


def _sidecar(backup: Path) -> Path:
    return backup.with_name(backup.name + ".counts.json")


def backup_now(dest_dir: Optional[Path] = None, keep: int = KEEP, min_age_hours: float = 0.0) -> Optional[Path]:
    """Copies the database with SQLite's backup API; returns the new file, or None when there is nothing to copy. Old copies beyond `keep` are removed."""
    src = _db_file()
    if src is None:
        return None
    dest_dir = dest_dir or Path(settings.DATA_DIR) / "backups"
    dest_dir.mkdir(parents=True, exist_ok=True)
    if min_age_hours > 0:
        newest = max(dest_dir.glob(f"{PREFIX}*.sqlite"), key=lambda p: p.stat().st_mtime, default=None)
        if newest is not None and (datetime.now(timezone.utc).timestamp() - newest.stat().st_mtime) < min_age_hours * 3600:
            return None      # a copy younger than a day exists: once a day is enough
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = dest_dir / f"{PREFIX}{stamp}.sqlite"
    source = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    target = sqlite3.connect(out)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    try:
        import json
        _sidecar(out).write_text(json.dumps({"backup": out.name, "recorded_at": datetime.now(timezone.utc).isoformat(), "tables": table_counts(out)}), encoding="utf-8")
    except Exception:
        pass      # the backup itself is the important part; without the record the drill falls back to the integrity check only
    copies = sorted(dest_dir.glob(f"{PREFIX}*.sqlite"))
    for old in copies[:-keep] if keep > 0 else []:
        try:
            old.unlink()
            _sidecar(old).unlink(missing_ok=True)
        except OSError:
            pass
    return out


async def scheduled_db_backup() -> None:
    """Scheduler entry point; never raises."""
    try:
        out = await asyncio.to_thread(backup_now, None, KEEP, 23.0)
        try:
            from app.services.data_catalog import build_catalog
            await asyncio.to_thread(build_catalog)
            await asyncio.to_thread(restore_drill_if_due)      # monthly proof that a backup really restores (data/restore_drills/<date>.json)      # the data directory explains itself: CATALOG.md / CATALOG.json
        except Exception:
            logger.debug("data catalog not written", exc_info=True)
        if out:
            logger.info("[Backup] database copied to %s (%d KB)", out.name, out.stat().st_size // 1024)
    except Exception:
        logger.exception("scheduled database backup crashed")


def restore_drill(backups: Optional[Path] = None, live: Optional[Path] = None) -> dict:
    """Opens the newest database backup, checks it with SQLite's integrity check, copies it to a temporary file (a real restore) and compares every table's row count with the
    live database. Read-only on both. `ok` means: integrity ok, no table missing, and the core tables are not empty."""
    import shutil
    import tempfile
    backups = backups or Path(settings.DATA_DIR) / "backups"
    live = live or _db_file()
    files = sorted(Path(backups).glob(f"{PREFIX}*.sqlite"))
    report: dict = {"drill_at": datetime.now(timezone.utc).isoformat(), "backups_kept": len(files)}
    if not files or live is None:
        return {**report, "ok": False, "error": "no backup or no live database found"}
    newest = files[-1]

    con = sqlite3.connect(f"file:{newest.as_posix()}?mode=ro", uri=True)
    try:
        report["integrity_check"] = con.execute("pragma integrity_check").fetchone()[0]
    finally:
        con.close()
    with tempfile.TemporaryDirectory() as tmp:
        restored = Path(tmp) / "restored.sqlite"
        shutil.copyfile(newest, restored)
        rc, lc = table_counts(restored), table_counts(Path(live))
    report.update({"backup": newest.name, "backup_bytes": newest.stat().st_size, "restored_tables": len(rc),
                   "tables": {t: {"backup": rc.get(t), "live_now": lc.get(t)} for t in sorted(set(rc) | set(lc))},
                   "missing_in_backup": [t for t in lc if t not in rc]})
    # Exact check: the row counts recorded when the backup was made (a snapshot, so nothing can have changed since) against the restored copy. The live database moves on
    # after the backup, so its counts are shown for information and are never a reason to pass or fail.
    recorded = None
    try:
        import json
        recorded = json.loads(_sidecar(newest).read_text(encoding="utf-8")).get("tables")
    except Exception:
        recorded = None
    report["compared_with"] = "counts recorded at backup time" if recorded is not None else "no record for this backup (older copy): integrity check and core tables only"
    report["differences_from_snapshot"] = [] if recorded is None else [{"table": t, "recorded": recorded.get(t), "restored": rc.get(t)} for t in sorted(set(recorded) | set(rc)) if recorded.get(t) != rc.get(t)]
    report["ok"] = (report["integrity_check"] == "ok" and not report["missing_in_backup"] and not report["differences_from_snapshot"]
                    and all(rc.get(t, 0) > 0 for t in ("users", "products", "store_products") if t in lc))
    return report


def restore_drill_if_due(every_days: int = 30) -> Optional[Path]:
    """Runs the drill when the newest result in data/restore_drills/ is older than `every_days` (or there is none) and writes it as <YYYY-MM-DD>.json."""
    import json
    folder = Path(settings.DATA_DIR) / "restore_drills"
    folder.mkdir(parents=True, exist_ok=True)
    newest = max(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, default=None)
    if newest is not None and (datetime.now(timezone.utc).timestamp() - newest.stat().st_mtime) < every_days * 86400:
        return None
    report = restore_drill()
    out = folder / f"{datetime.now(timezone.utc):%Y-%m-%d}.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    if not report.get("ok"):
        logger.error("[Backup] RESTORE DRILL FAILED: %s", report.get("error") or report)
    else:
        logger.info("[Backup] restore drill passed (%s, %d tables)", report.get("backup"), report.get("restored_tables", 0))
    return out
