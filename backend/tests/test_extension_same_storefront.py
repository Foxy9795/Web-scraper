"""A read of one Amazon storefront must touch only that storefront's listings (second advisor review, 2026-11-01: a 404 on amazon.com deleted the .com.br and .com.mx listings)."""
import pytest
from sqlalchemy import select

from app.api.extension import _note_failed_read, _same_storefront_listings
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct

ASIN = "B0F7WB6LSH"


async def _seed(db):
    product = Product(title="ASUS Dual GeForce RTX 5060 Ti 16GB")
    db.add(product)
    await db.flush()
    rows = {}
    for key, domain, path in (("com", "amazon.com", f"/dp/{ASIN}"), ("br", "amazon.com.br", f"/dp/{ASIN}"), ("mx", "amazon.com.mx", f"/ASUS-Card/dp/{ASIN}?th=1"), ("au", "amazon.com.au", f"/dp/{ASIN}/ref=x")):
        store = (await db.execute(select(Store).where(Store.domain == domain))).scalars().first()
        if store is None:
            store = Store(name=f"Amazon {key} test", domain=domain, slug=f"amazon-{key}-test")
            db.add(store)
            await db.flush()
        listing = StoreProduct(product_id=product.id, store_id=store.id, url=f"https://www.{domain}{path}", current_price=100.0, currency="USD", in_stock=True)
        db.add(listing)
        await db.flush()
        rows[key] = listing.id
    await db.commit()
    return product.id, rows


@pytest.mark.asyncio
async def test_a_page_gone_read_removes_only_that_storefronts_listing(db_session):
    product_id, rows = await _seed(db_session)
    await _note_failed_read(db_session, f"https://www.amazon.com/dp/{ASIN}", "page_gone")
    ids = set((await db_session.execute(select(StoreProduct.id))).scalars().all())
    assert rows["com"] not in ids
    assert {rows["br"], rows["mx"], rows["au"]} <= ids                       # the other countries keep their listings and history
    assert (await db_session.get(Product, product_id)) is not None


@pytest.mark.asyncio
async def test_same_storefront_lookup_finds_the_address_with_or_without_a_query(db_session):
    _product_id, rows = await _seed(db_session)
    found = await _same_storefront_listings(db_session, f"https://www.amazon.com.mx/dp/{ASIN}")
    assert [l.id for l in found] == [rows["mx"]]                              # /dp/ASIN?th=1 style addresses are found, and only on that host
