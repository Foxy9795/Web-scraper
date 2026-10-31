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


def backup_now(dest_dir: Optional[Path] = None, keep: int = KEEP) -> Optional[Path]:
    """Copies the database with SQLite's backup API; returns the new file, or None when there is nothing to copy. Old copies beyond `keep` are removed."""
    src = _db_file()
    if src is None:
        return None
    dest_dir = dest_dir or Path(settings.DATA_DIR) / "backups"
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = dest_dir / f"{PREFIX}{stamp}.sqlite"
    source = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    target = sqlite3.connect(out)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    copies = sorted(dest_dir.glob(f"{PREFIX}*.sqlite"))
    for old in copies[:-keep] if keep > 0 else []:
        try:
            old.unlink()
        except OSError:
            pass
    return out


async def scheduled_db_backup() -> None:
    """Scheduler entry point; never raises."""
    try:
        out = await asyncio.to_thread(backup_now)
        if out:
            logger.info("[Backup] database copied to %s (%d KB)", out.name, out.stat().st_size // 1024)
    except Exception:
        logger.exception("scheduled database backup crashed")
