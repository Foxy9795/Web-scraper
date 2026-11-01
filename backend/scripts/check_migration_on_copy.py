"""Applies every migration to a COPY of the real database and checks that no row was lost.

    python scripts/check_migration_on_copy.py [--db pricehound.db] [--out ../docs/coverage/migration_check_<date>.json]

The original file is only read (copied with SQLite's backup API); the copy lives in a temporary folder and is deleted afterwards. Exit code 0 = every table keeps its row count.
"""
import argparse
import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def counts(db: Path) -> dict:
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
        return {n: con.execute(f'select count(*) from "{n}"').fetchone()[0] for n in names}
    finally:
        con.close()


def revision(db: Path):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    try:
        return con.execute("select version_num from alembic_version").fetchone()[0]
    except Exception:
        return None
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="pricehound.db")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    from app.core.migrate import upgrade_to_head

    src = Path(a.db)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy.db"
        s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
        d = sqlite3.connect(copy)
        try:
            s.backup(d)
        finally:
            d.close()
            s.close()
        before = counts(copy)
        rev_before = revision(copy)
        upgrade_to_head(f"sqlite+aiosqlite:///{copy.as_posix()}")
        after = counts(copy)
        rev_after = revision(copy)
        con = sqlite3.connect(copy)
        integrity = con.execute("pragma integrity_check").fetchone()[0]
        con.close()
    lost = {t: {"before": n, "after": after.get(t)} for t, n in before.items() if after.get(t, 0) < n}
    report = {"checked_at": datetime.now(timezone.utc).isoformat(), "database": str(src), "revision_before": rev_before, "revision_after": rev_after, "tables_before": len(before), "tables_after": len(after),
              "new_tables": sorted(set(after) - set(before)), "rows_before": sum(before.values()), "rows_after": sum(after.values()), "tables_that_lost_rows": lost,
              "integrity_check": integrity, "ok": not lost and integrity == "ok"}
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
