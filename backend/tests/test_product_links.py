"""Weak matches are suggestions the person confirms; a confirmed merge moves listings without losing any and never merges two known-different part numbers."""
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.enums import CountryCode, StoreStatus, StoreTier
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct


async def _setup(db):
    a_store = Store(name="Shop A", domain="shop-a.example", slug="shop-a", country=CountryCode.US, tier=StoreTier.TIER_A, status=StoreStatus.SUPPORTED)
    n_store = Store(name="Shop N", domain="shop-n.example", slug="shop-n", country=CountryCode.US, tier=StoreTier.TIER_A, status=StoreStatus.SUPPORTED)
    b_store = Store(name="Shop B", domain="shop-b.example", slug="shop-b", country=CountryCode.US, tier=StoreTier.TIER_A, status=StoreStatus.SUPPORTED)
    p1 = Product(canonical_name="ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 Graphics Card", brand="Asus", category="Computers")
    p2 = Product(canonical_name="ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 PCIe 5.0 x8 Video Card DUAL-RTX5060TI-16G", brand="Asus", category="Computers")
    p3 = Product(canonical_name="ASUS Dual GeForce RTX 5060 Ti 8GB GDDR7 Graphics Card", brand="Asus", category="Computers")
    db.add_all([a_store, n_store, b_store, p1, p2, p3])
    await db.flush()
    db.add_all([
        StoreProduct(product_id=p1.id, store_id=a_store.id, url="https://shop-a.example/p/A1", current_price=799.0, currency="USD", in_stock=True),
        StoreProduct(product_id=p2.id, store_id=n_store.id, url="https://shop-n.example/p/N1", current_price=799.99, currency="USD", in_stock=True),
        StoreProduct(product_id=p3.id, store_id=b_store.id, url="https://shop-b.example/p/1", current_price=499.0, currency="USD", in_stock=True),
    ])
    ids = tuple(SimpleNamespace(id=p.id) for p in (p1, p2, p3))      # plain ids: the ORM objects expire on commit
    await db.commit()
    return ids


@pytest.mark.asyncio
async def test_a_look_alike_is_suggested_with_what_differs_and_nothing_is_merged(client, db_session):
    p1, p2, p3 = await _setup(db_session)
    body = (await client.get(f"/api/v1/products/{p1.id}/possible-matches")).json()
    ids = [s["id"] for s in body["suggestions"]]
    assert p2.id in ids
    assert p3.id in ids and all(s_["difference"] for s_ in body["suggestions"])        # both look-alikes carry what differs; the person decides, nothing is merged
    assert len((await db_session.execute(select(Product))).scalars().all()) == 3


@pytest.mark.asyncio
async def test_a_confirmed_merge_moves_the_listing_and_removes_the_emptied_product(client, db_session):
    p1, p2, _p3 = await _setup(db_session)
    result = (await client.post(f"/api/v1/products/{p2.id}/merge-into/{p1.id}")).json()
    assert result["moved_listings"] == 1 and result["source_removed"] is True and result["skipped"] == []
    db_session.expire_all()
    listings = (await db_session.execute(select(StoreProduct).where(StoreProduct.product_id == p1.id))).scalars().all()
    assert sorted(l.url for l in listings) == ["https://shop-a.example/p/A1", "https://shop-n.example/p/N1"]
    assert (await db_session.execute(select(Product).where(Product.id == p2.id))).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_two_different_part_numbers_cannot_be_merged_and_a_shared_store_is_never_lost(client, db_session):
    p1, p2, p3 = await _setup(db_session)
    for pid, mpn in ((p1.id, "DUALRTX5060TI16G"), (p3.id, "DUALRTX5060TI8G")):
        (await db_session.execute(select(Product).where(Product.id == pid))).scalar_one().mpn = mpn
    await db_session.commit()
    assert (await client.post(f"/api/v1/products/{p3.id}/merge-into/{p1.id}")).status_code == 409

    store_id = (await db_session.execute(select(StoreProduct.store_id).where(StoreProduct.product_id == p1.id))).scalar_one()
    db_session.add(StoreProduct(product_id=p2.id, store_id=store_id, url="https://shop-a.example/p/A2", current_price=810.0, currency="USD", in_stock=True))
    await db_session.commit()
    result = (await client.post(f"/api/v1/products/{p2.id}/merge-into/{p1.id}")).json()
    assert result["moved_listings"] == 1 and len(result["skipped"]) == 1 and result["source_removed"] is False       # the same-store listing stays, nothing deleted
    db_session.expire_all()
    assert (await db_session.execute(select(StoreProduct).where(StoreProduct.url == "https://shop-a.example/p/A2"))).scalar_one().product_id == p2.id
