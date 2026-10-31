import json
import os
import time
from pathlib import Path

from app.services import archive_backup, db_backup
from app.services.page_archive import archive_rendered_page


def test_page_archive_indexes_pages_and_skips_duplicates(tmp_path):
    html = "<html>" + "x" * 50 + "</html>"
    archive_rendered_page("https://www.shop.example/p/1", html, "noprice", root=tmp_path, reason="no_featured_offer")
    archive_rendered_page("https://www.shop.example/p/1", html, "noprice", root=tmp_path, reason="no_featured_offer")      # the same page again
    assert len(list(tmp_path.glob("*.html"))) == 1
    rows = [json.loads(line) for line in (tmp_path / "index.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1 and rows[0]["reason"] == "no_featured_offer" and rows[0]["url"].endswith("/p/1") and rows[0]["host"] == "www.shop.example"


def test_page_archive_keeps_at_most_ten_per_store(tmp_path):
    for i in range(14):
        archive_rendered_page(f"https://busy.example/p/{i}", f"<html>{i}{'y' * 30}</html>", "priced", root=tmp_path)
        time.sleep(0.01)
    archive_rendered_page("https://quiet.example/p/1", "<html>quiet page body</html>", "priced", root=tmp_path)
    names = [p.name for p in tmp_path.glob("*.html")]
    assert sum("_busy.example_" in n for n in names) == 10 and any("_quiet.example_" in n for n in names)


def test_stale_partial_archive_backups_are_removed(tmp_path):
    (tmp_path / "backups").mkdir()
    old = tmp_path / "backups" / "pricehound-archive-20260101-000000.zip.part"
    old.write_bytes(b"half")
    ago = time.time() - 7200
    os.utime(old, (ago, ago))
    fresh = tmp_path / "backups" / "pricehound-archive-20260102-000000.zip.part"
    fresh.write_bytes(b"in progress")
    removed = archive_backup.prune(str(tmp_path))
    assert old.name in removed and not old.exists() and fresh.exists()


def test_db_backup_skips_when_a_copy_is_younger_than_a_day(tmp_path, monkeypatch):
    src = tmp_path / "x.db"
    import sqlite3
    sqlite3.connect(src).execute("create table t(a)").connection.commit()
    monkeypatch.setattr(db_backup, "_db_file", lambda: Path(src))
    dest = tmp_path / "bk"
    first = db_backup.backup_now(dest, 7, 23.0)
    assert first is not None
    assert db_backup.backup_now(dest, 7, 23.0) is None      # a copy under 23 h old exists
    assert db_backup.backup_now(dest, 7, 0.0) is not None      # a manual backup still always runs


def test_restore_drill_restores_and_compares(tmp_path):
    import sqlite3
    live = tmp_path / "live.db"
    con = sqlite3.connect(live)
    for t in ("users", "products", "store_products"):
        con.execute(f"create table {t}(a)")
        con.execute(f"insert into {t} values (1)")
    con.commit()
    con.close()
    backups = tmp_path / "bk"
    db_backup.backup_now(backups, 7) if False else None
    backups.mkdir()
    sqlite3.connect(live).backup(sqlite3.connect(backups / "pricehound-db-20261030-000000.sqlite"))
    report = db_backup.restore_drill(backups, live)
    assert report["ok"] is True and report["integrity_check"] == "ok" and report["restored_tables"] == 3
    assert report["tables"]["products"] == {"backup": 1, "live_now": 1}
    empty = db_backup.restore_drill(tmp_path / "nothing", live)
    assert empty["ok"] is False
