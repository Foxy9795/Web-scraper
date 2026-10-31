"""Scheduled backup of the product archive (DATA_DIR/products) to a zip in DATA_DIR/backups; the newest `keep` zips are kept.

* One zip per run: `pricehound-archive-YYYYMMDD-HHMMSS.zip`, written to a `.part` file and renamed when complete (a crash never leaves a half zip that
  looks valid), then verified with `ZipFile.testzip()`.
* A run is skipped (reported as "unchanged") when no archive file is newer than the newest existing backup: the 7 kept zips are then 7 different states,
  not 7 copies of one.
* Only the archive tree is saved. The SQLite database is not (the archive is a readable copy of it: `tools/rebuild_archive.py` goes the other way).
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("pricehound.archive_backup")

NAME_RE = re.compile(r"^pricehound-archive-\d{8}-\d{6}\.zip$")
_lock = asyncio.Lock()


def backups_dir(data_dir: Optional[str] = None) -> Path:
    from app.core.config import settings
    return Path(data_dir or settings.DATA_DIR) / "backups"


def archive_dir(data_dir: Optional[str] = None) -> Path:
    from app.core.config import settings
    return Path(data_dir or settings.DATA_DIR) / "products"


def list_backups(data_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    root = backups_dir(data_dir)
    if not root.is_dir():
        return []
    rows = []
    for p in sorted(root.iterdir(), key=lambda q: q.name, reverse=True):
        if NAME_RE.match(p.name) and p.is_file():
            st = p.stat()
            rows.append({"name": p.name, "bytes": st.st_size, "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()})
    return rows


def _newest_source_mtime(src: Path) -> float:
    newest = 0.0
    for dirpath, _dirs, files in os.walk(src):
        for f in files:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(dirpath, f)))
            except OSError:
                pass
    return newest


def prune(data_dir: Optional[str] = None, keep: int = 7) -> List[str]:
    """Deletes all but the newest `keep` backups (by file name, which carries the time). Only files matching the backup name pattern are ever touched."""
    removed = []
    import time
    for part in backups_dir(data_dir).glob("*.zip.part"):      # a half-written copy left by an interrupted backup
        try:
            if time.time() - part.stat().st_mtime > 3600:
                part.unlink()
                removed.append(part.name)
        except OSError:
            logger.warning("could not remove stale partial backup %s", part.name, exc_info=True)
    for row in list_backups(data_dir)[max(1, keep):]:
        try:
            (backups_dir(data_dir) / row["name"]).unlink()
            removed.append(row["name"])
        except OSError:
            logger.warning("could not remove old backup %s", row["name"], exc_info=True)
    return removed


def run_backup(data_dir: Optional[str] = None, keep: int = 7, now: Optional[datetime] = None, force: bool = False) -> Dict[str, Any]:
    """Blocking: writes the zip (call it through `run_backup_async` from the event loop)."""
    src, dest_dir = archive_dir(data_dir), backups_dir(data_dir)
    if not src.is_dir() or not any(src.iterdir()):
        return {"status": "nothing_to_back_up", "reason": f"{src} does not exist or is empty", "kept": [b["name"] for b in list_backups(data_dir)]}
    existing = list_backups(data_dir)
    newest_src = _newest_source_mtime(src)
    if existing and not force:
        newest_backup = max((dest_dir / e["name"]).stat().st_mtime for e in existing)
        if newest_src <= newest_backup:
            return {"status": "unchanged", "reason": "no archive file is newer than the latest backup", "kept": [e["name"] for e in existing]}
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    name = f"pricehound-archive-{stamp}.zip"
    final, part = dest_dir / name, dest_dir / (name + ".part")
    files = 0
    try:
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for dirpath, _dirs, names in os.walk(src):
                for fname in sorted(names):
                    full = Path(dirpath) / fname
                    try:
                        zf.write(full, Path("products") / full.relative_to(src))
                        files += 1
                    except OSError:
                        logger.warning("backup skipped unreadable file %s", full)      # a file being rewritten at this moment: it is in the next backup
        with zipfile.ZipFile(part) as check:
            bad = check.testzip()
        if bad:
            raise zipfile.BadZipFile(f"first bad member: {bad}")
        os.replace(part, final)
    except Exception as exc:
        try:
            part.unlink()
        except OSError:
            pass
        logger.exception("archive backup failed")
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}", "kept": [e["name"] for e in list_backups(data_dir)]}
    removed = prune(data_dir, keep)
    return {"status": "created", "name": name, "bytes": final.stat().st_size, "files": files, "removed": removed, "kept": [b["name"] for b in list_backups(data_dir)]}


async def run_backup_async(**kwargs: Any) -> Dict[str, Any]:
    async with _lock:
        return await asyncio.to_thread(run_backup, **kwargs)


async def scheduled_backup() -> None:
    """Scheduler entry point (see services/scheduler.py); never raises."""
    from app.core.config import settings
    if not settings.ENABLE_ARCHIVE_BACKUP:
        return
    try:
        result = await run_backup_async(keep=settings.ARCHIVE_BACKUP_KEEP)
        logger.info("[Backup] %s", {k: v for k, v in result.items() if k != "kept"})
    except Exception:
        logger.exception("scheduled archive backup crashed")
