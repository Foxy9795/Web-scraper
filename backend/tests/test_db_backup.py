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
