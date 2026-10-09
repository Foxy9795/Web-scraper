"""Alembic migrations: fresh install, upgrade of a legacy database (the case the old inline ALTER block handled), idempotency, loud failure."""
import sqlite3

import pytest
import sqlalchemy as sa

from app.core.migrate import upgrade_to_head
from app.models.base import Base


def _url(path) -> str:
    return f"sqlite+aiosqlite:///{path}"


def _columns(path, table) -> set:
    con = sqlite3.connect(path)
    try:
        return {row[1] for row in con.execute(f'PRAGMA table_info("{table}")')}
    finally:
        con.close()


def test_fresh_database_gets_every_table_and_column(tmp_path):
    db = tmp_path / "fresh.db"
    upgrade_to_head(_url(db))
    for table in Base.metadata.sorted_tables:
        missing = {c.name for c in table.columns} - _columns(db, table.name)
        assert not missing, f"{table.name} lacks {missing}"


def test_legacy_database_is_upgraded_and_keeps_its_rows(tmp_path):
    db = tmp_path / "legacy.db"
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255) NOT NULL);
        INSERT INTO users (id, email) VALUES (1, 'old@example.com');
        CREATE TABLE store_products (id INTEGER PRIMARY KEY, product_id INTEGER, store_id INTEGER);
        INSERT INTO store_products (id, product_id, store_id) VALUES (7, 1, 1);
        """
    )
    con.commit()
    con.close()

    upgrade_to_head(_url(db))

    assert {"api_key", "preferred_currency", "digest_frequency", "wishlist_is_shared"} <= _columns(db, "users")
    assert {"winning_selector", "stock_status", "condition", "coupon_text", "availability_detail"} <= _columns(db, "store_products")
    con = sqlite3.connect(db)
    try:
        assert con.execute("SELECT email, preferred_currency, digest_frequency FROM users WHERE id=1").fetchone() == ("old@example.com", "USD", "instant")
        assert con.execute("SELECT id FROM store_products").fetchall() == [(7,)]
        assert con.execute("SELECT count(*) FROM sqlite_master WHERE name='price_histories'").fetchone()[0] == 1   # missing tables are created too
    finally:
        con.close()


def test_running_twice_is_a_no_op(tmp_path):
    db = tmp_path / "twice.db"
    upgrade_to_head(_url(db))
    before = {t.name: _columns(db, t.name) for t in Base.metadata.sorted_tables}
    upgrade_to_head(_url(db))
    assert before == {t.name: _columns(db, t.name) for t in Base.metadata.sorted_tables}


def test_a_database_that_cannot_be_opened_fails_loudly(tmp_path):
    with pytest.raises(Exception):
        upgrade_to_head(_url(tmp_path / "missing_dir" / "x.db"))


def test_migration_columns_match_the_models():
    """Every column the migration adds must exist on the model, or the two would drift apart."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("m0002", Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0002_columns_added_after_first_release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for table, column in module._columns():
        assert column.name in Base.metadata.tables[table].columns, f"{table}.{column.name} is migrated but not on the model"
        assert isinstance(Base.metadata.tables[table].columns[column.name].type, sa.types.TypeEngine)
