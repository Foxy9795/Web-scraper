import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base, Product, Store, StoreProduct, PriceHistory, Review, StockEvent
from app.services import product_archive as pa


@pytest.fixture
async def env(tmp_path):
    engine = create_async_engine("sqlite+aiosqlite:///" + (tmp_path / "t.db").as_posix())
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    root = tmp_path / "products"
    yield factory, root
    pa.uninstall()
    await engine.dispose()


async def _seed(factory):
    t0 = datetime(2026, 10, 1, 12, tzinfo=timezone.utc)
    async with factory() as s:
        st = Store(name="Shop One", domain="www.shop-one.in", slug="shop-one")
        p = Product(title="Acme Widget 500g Pro", canonical_slug="acme-widget-500g-pro-abc123", brand="Acme")
        s.add_all([st, p]); await s.flush()
        sp = StoreProduct(product_id=p.id, store_id=st.id, url="https://shop-one.in/w", current_price=100.0, currency="INR",
                          market_json=json.dumps({"IN": {"postal": "500032", "days": 3}}), rating=4.5, review_count=10)
        s.add(sp); await s.flush()
        for i, price in enumerate((100.0, 95.0)):
            s.add(PriceHistory(store_product_id=sp.id, price=price, currency="INR", recorded_at=t0 + timedelta(days=i)))
        s.add(Review(store_product_id=sp.id, author="A", rating=5, body="great"))
        s.add(StockEvent(store_product_id=sp.id, in_stock=False, stock_status="out", recorded_at=t0))
        await s.commit()
        return p.id, sp.id


def _snapshot_hash(root: Path):
    return {str(f.relative_to(root)): hashlib.sha1(f.read_bytes()).hexdigest() for f in sorted(root.rglob("*")) if f.is_file()}


async def test_rebuild_tree_and_idempotent(env):
    factory, root = env
    pid, _ = await _seed(factory)
    res = await pa.rebuild_all(factory, root=root)
    assert res == {"products": 1, "failed": 0}
    pdir = next(root.glob(f"{pid}-*"))
    assert pdir.name == f"{pid}-acme-widget-500g-pro"
    for f in ("product.json", "specs.json", "weight.json", "events.jsonl", "images/index.json"):
        assert (pdir / f).exists(), f
    sdir = pdir / "stores" / "shop-one.in"
    for f in ("listing.json", "price_history.jsonl", "delivery.json", "reviews.json"):
        assert (sdir / f).exists(), f
    assert len(pa.read_jsonl(sdir / "price_history.jsonl")) == 2
    assert "IN-500032" in json.loads((sdir / "delivery.json").read_text())["destinations"]
    assert json.loads((pdir / "product.json").read_text())["schema_version"] == pa.SCHEMA_VERSION
    assert (root / "README.md").exists() and json.loads((root / "INDEX.json").read_text())["products"][0]["store_count"] == 1
    before = _snapshot_hash(root)
    # second run: price history/events/reviews unchanged (timestamps in product.json/listing.json legitimately move)
    await pa.rebuild_all(factory, root=root)
    after = _snapshot_hash(root)
    assert before == after                      # nothing changed in the data -> not one byte of the tree changes
    assert len(pa.read_jsonl(sdir / "price_history.jsonl")) == 2


async def test_archive_keeps_data_after_db_rows_deleted_and_read_api(env):
    factory, root = env
    pid, sp_id = await _seed(factory)
    await pa.rebuild_all(factory, root=root)
    async with factory() as s:
        await s.execute(delete(PriceHistory)); await s.execute(delete(Review)); await s.commit()
    await pa.rebuild_all(factory, root=root)
    data = pa.read_product_archive(pid, root)
    store = data["stores"]["shop-one.in"]
    assert len(store["price_history"]) == 2 and len(store["reviews"]["reviews"]) == 1
    assert data["weight"]["chosen"] is None and data["events"]      # no title-based weight guess any more: nothing states a weight, so none is chosen
    assert pa.read_product_archive(9999, root) is None


async def test_append_dedupe_and_torn_line(tmp_path):
    f = tmp_path / "x.jsonl"
    rows = [{"ts": "a", "price": 1, "in_stock": True}, {"ts": "a", "price": 1, "in_stock": True}, {"ts": "b", "price": 1, "in_stock": True}]
    assert pa.append_jsonl(f, rows, pa._price_key) == 2
    f.write_text(f.read_text() + '{"ts": "torn", "pr')
    assert pa.append_jsonl(f, [{"ts": "c", "price": 2, "in_stock": None}], pa._price_key) == 1
    assert [r["ts"] for r in pa.read_jsonl(f)] == ["a", "b", "c"]


def test_atomic_write_leaves_no_temp(tmp_path):
    pa.atomic_write_json(tmp_path / "d" / "a.json", {"k": 1})
    pa.atomic_write_json(tmp_path / "d" / "a.json", {"k": 2})
    assert json.loads((tmp_path / "d" / "a.json").read_text()) == {"k": 2}
    assert [p.name for p in (tmp_path / "d").iterdir()] == ["a.json"]


def test_pages_keep_last_three(tmp_path):
    for i in range(5):
        pa.archive_page(tmp_path, "www.Shop.com", f"<html>{i}</html>", "https://shop.com/x", f"2026-10-0{i+1}T00:00:00+00:00")
    assert len(list((tmp_path / "stores" / "shop.com" / "pages").glob("*.gz"))) == 3


async def test_listener_updates_archive_on_commit_and_coalesces(env, monkeypatch):
    factory, root = env
    monkeypatch.setattr(pa, "DEBOUNCE_SECONDS", 0.05)
    assert pa.install(factory, root, allow_in_tests=True)
    pid, sp_id = await _seed(factory)
    await pa.drain()
    pdir = next(root.glob(f"{pid}-*"))
    sdir = pdir / "stores" / "shop-one.in"
    assert len(pa.read_jsonl(sdir / "price_history.jsonl")) == 2
    writes = []
    orig = pa.write_product_archive
    monkeypatch.setattr(pa, "write_product_archive", lambda *a, **k: (writes.append(1), orig(*a, **k))[1])
    for i in range(5):                                  # a burst of commits: only a history row added
        async with factory() as s:
            s.add(PriceHistory(store_product_id=sp_id, price=90.0 - i, currency="INR", recorded_at=datetime(2026, 10, 5 + i, tzinfo=timezone.utc)))
            await s.commit()
    await pa.drain()
    assert len(pa.read_jsonl(sdir / "price_history.jsonl")) == 7
    assert 1 <= len(writes) < 5
    async with factory() as s:                          # rolled back work is never archived
        s.add(PriceHistory(store_product_id=sp_id, price=1.0, currency="INR"))
        await s.rollback()
    await pa.drain()
    assert len(pa.read_jsonl(sdir / "price_history.jsonl")) == 7


async def test_missing_columns_do_not_break_archive(env):
    from sqlalchemy import text
    factory, root = env
    pid, _ = await _seed(factory)
    async with factory() as s:                       # an older DB that predates the newest columns
        for stmt in ("ALTER TABLE store_products DROP COLUMN ships_to_location", "ALTER TABLE price_histories DROP COLUMN confirm_count",
                     "ALTER TABLE price_histories DROP COLUMN confirmed_until", "DROP INDEX ix_products_mpn", "ALTER TABLE products DROP COLUMN mpn"):
            await s.execute(text(stmt))
        await s.commit()
    assert (await pa.rebuild_all(factory, root=root)) == {"products": 1, "failed": 0}
    listing = pa.read_product_archive(pid, root)["stores"]["shop-one.in"]["listing"]
    assert listing["provenance"]["ships_to_location"] is None
