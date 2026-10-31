"""/extension/due lists the tracked listings the server could not refresh, so the extension can read them in the user's own browser."""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct


async def _listing(db, n, **fields):
    store = Store(name=f"Store {n}", domain=f"store{n}.example.com", slug=f"store-{n}")
    product = Product(title=f"Product {n}", canonical_slug=f"product-{n}")
    db.add_all([store, product])
    await db.flush()
    listing = StoreProduct(product_id=product.id, store_id=store.id, url=f"https://store{n}.example.com/products/item-{n}", **fields)
    db.add(listing)
    await db.commit()
    return listing


@pytest.mark.asyncio
async def test_failing_and_stale_listings_are_due_failures_first(client, db_session, auth_headers):
    now = datetime.now(timezone.utc)
    await _listing(db_session, 1, last_scraped_at=now - timedelta(hours=1))                                    # fresh: not due
    await _listing(db_session, 2, last_scraped_at=now - timedelta(hours=48))                                   # stale
    await _listing(db_session, 3, last_scraped_at=now - timedelta(hours=2), scrape_error="CAPTCHA_TRIGGERED")  # the server was refused
    await _listing(db_session, 4)                                                                              # never read
    resp = await client.get("/api/v1/extension/due", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert [i["url"].split("/")[-1] for i in items][0] == "item-3"          # failing first
    assert {i["url"].split("/")[-1]: i["reason"] for i in items} == {"item-3": "server_failed", "item-2": "stale", "item-4": "never_read"}


@pytest.mark.asyncio
async def test_limit_is_respected_and_bounded(client, db_session, auth_headers):
    for n in range(1, 4):
        await _listing(db_session, n)
    assert len((await client.get("/api/v1/extension/due?limit=2", headers=auth_headers)).json()) == 2
    assert (await client.get("/api/v1/extension/due?limit=500", headers=auth_headers)).status_code == 422


@pytest.mark.asyncio
async def test_search_card_prices_are_due_after_a_few_hours_so_the_browser_can_verify_them(client, db_session, auth_headers):
    now = datetime.now(timezone.utc)
    await _listing(db_session, 1, last_scraped_at=now - timedelta(hours=1), price_source="SEARCH_CARD")      # too recent
    await _listing(db_session, 2, last_scraped_at=now - timedelta(hours=5), price_source="SEARCH_CARD")      # unverified and a few hours old
    await _listing(db_session, 3, last_scraped_at=now - timedelta(hours=5), price_source="PAGE_DOM")         # verified: not due
    items = (await client.get("/api/v1/extension/due", headers=auth_headers)).json()
    assert {i["url"].split("/")[-1]: i["reason"] for i in items} == {"item-2": "unverified"}


@pytest.mark.asyncio
async def test_a_server_side_out_of_stock_is_due_so_the_owners_own_address_can_check_it(client, db_session, auth_headers):
    now = datetime.now(timezone.utc)
    await _listing(db_session, 1, last_scraped_at=now - timedelta(hours=1), in_stock=False, price_source="PAGE_DOM")     # too recent
    await _listing(db_session, 2, last_scraped_at=now - timedelta(hours=5), in_stock=False, price_source="PAGE_DOM")     # out of stock as the server saw it
    await _listing(db_session, 3, last_scraped_at=now - timedelta(hours=5), in_stock=True, price_source="PAGE_DOM")      # in stock: not due
    items = (await client.get("/api/v1/extension/due", headers=auth_headers)).json()
    assert {i["url"].split("/")[-1]: i["reason"] for i in items} == {"item-2": "stock_unconfirmed"}
