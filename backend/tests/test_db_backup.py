import sqlite3

from app.core.config import settings
from app.services import db_backup


def test_the_database_is_copied_consistently_and_only_the_newest_copies_stay(tmp_path, monkeypatch):
    db = tmp_path / "live.db"
    con = sqlite3.connect(db)
    con.execute("create table t (id integer primary key, v text)")
    con.executemany("insert into t (v) values (?)", [("a",), ("b",)])
    con.commit()
    con.close()
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{db.as_posix()}")
    dest = tmp_path / "backups"
    out = None
    for n in range(4):
        (dest).mkdir(exist_ok=True)
        (dest / f"{db_backup.PREFIX}20200101-00000{n}.sqlite").write_bytes(b"old")      # older copies that must be pruned
    out = db_backup.backup_now(dest, keep=2)
    assert out is not None and out.exists()
    copy = sqlite3.connect(out)
    assert copy.execute("select count(*) from t").fetchone()[0] == 2
    copy.close()
    assert len(list(dest.glob(f"{db_backup.PREFIX}*.sqlite"))) == 2


def test_nothing_is_written_for_a_database_that_is_not_sqlite(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://u:p@h/db")
    assert db_backup.backup_now(tmp_path / "b") is None


def _live_db(tmp_path, monkeypatch):
    db = tmp_path / "live.db"
    con = sqlite3.connect(db)
    for name in ("users", "products", "store_products"):
        con.execute(f"create table {name} (id integer primary key, v text)")
        con.execute(f"insert into {name} (v) values ('x')")
    con.commit()
    con.close()
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{db.as_posix()}")
    return db


def test_the_restore_drill_compares_with_the_counts_recorded_at_backup_time(tmp_path, monkeypatch):
    db = _live_db(tmp_path, monkeypatch)
    dest = tmp_path / "backups"
    out = db_backup.backup_now(dest, keep=3)
    assert (dest / (out.name + ".counts.json")).exists()
    # the live database keeps changing after the backup: that must not matter, because the comparison is with the snapshot
    con = sqlite3.connect(db)
    con.execute("insert into products (v) values ('later')")
    con.commit()
    con.close()
    report = db_backup.restore_drill(dest, db)
    assert report["ok"] is True and report["differences_from_snapshot"] == []
    assert report["tables"]["products"] == {"backup": 1, "live_now": 2}      # shown for information only


def test_the_restore_drill_fails_when_the_restored_copy_differs_from_the_record(tmp_path, monkeypatch):
    import json
    db = _live_db(tmp_path, monkeypatch)
    dest = tmp_path / "backups"
    out = db_backup.backup_now(dest, keep=3)
    side = dest / (out.name + ".counts.json")
    record = json.loads(side.read_text(encoding="utf-8"))
    record["tables"]["products"] = 99      # the record says 99 rows, the backup holds 1
    side.write_text(json.dumps(record), encoding="utf-8")
    report = db_backup.restore_drill(dest, db)
    assert report["ok"] is False
    assert report["differences_from_snapshot"] == [{"table": "products", "recorded": 99, "restored": 1}]
