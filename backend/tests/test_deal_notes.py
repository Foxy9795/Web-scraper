import pytest
from sqlalchemy import select
from app.models.product import Product

from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.enums import DataSource


@pytest.mark.asyncio
async def test_deal_notes_workflow(client, db_session):
    stmt = select(Store).where(Store.domain == "target.com")
    store = (await db_session.execute(stmt)).scalar_one_or_none()
    if not store:
        store = Store(name="Target", domain="target.com", slug="target")
        db_session.add(store)
        await db_session.flush()


    p = Product(title="KitchenAid Stand Mixer", canonical_name="kitchenaid-mixer", category="Appliances")
    db_session.add(p)
    await db_session.flush()

    sp = StoreProduct(
        store_id=store.id,
        product_id=p.id,
        url="https://target.com/kitchenaid",
        current_price=299.99,
        currency="USD",
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE
    )
    db_session.add(sp)
    await db_session.commit()

    # 1. Post a deal note
    note_payload = {
        "store_product_id": sp.id,
        "note_type": "PRICE_MATCH",
        "content": "Customer service price-matched Amazon price of $249.99 via online chat!"
    }
    post_res = await client.post("/api/v1/deal-notes", json=note_payload)
    assert post_res.status_code == 201
    note_id = post_res.json()["id"]

    # 2. Cast an upvote
    upvote_res = await client.post(f"/api/v1/deal-notes/{note_id}/vote", json={"vote_type": "upvote"})
    assert upvote_res.status_code == 200
    assert upvote_res.json()["upvotes"] == 1

    # 3. Cast a 'Worked for me' verification
    worked_res = await client.post(f"/api/v1/deal-notes/{note_id}/vote", json={"vote_type": "worked_for_me"})
    assert worked_res.status_code == 200
    assert worked_res.json()["verified_count"] == 1

    # 4. Fetch notes for listing
    get_res = await client.get(f"/api/v1/deal-notes/listing/{sp.id}")
    assert get_res.status_code == 200
    notes = get_res.json()
    assert len(notes) == 1
    assert notes[0]["id"] == note_id
    assert notes[0]["verified_count"] == 1
    # Helpfulness score = upvotes (1) + verified (1*2) - downvotes (0) = 3
    assert notes[0]["helpfulness_score"] == 3

    # 5. Delete note
    del_res = await client.delete(f"/api/v1/deal-notes/{note_id}")
    assert del_res.status_code == 200

    # 6. Verify empty listing notes
    check_empty = await client.get(f"/api/v1/deal-notes/listing/{sp.id}")
    assert len(check_empty.json()) == 0
