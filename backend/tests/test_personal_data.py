"""Export and erase of one account's personal data."""
import json

import pytest
from sqlalchemy import func, select

from app.models.product import Product
from app.models.purchase import UserPurchase
from app.models.user import User


async def _seed(db_session):
    user = (await db_session.execute(select(User).where(User.email == "authenticated-user@example.com"))).scalar_one()
    product = Product(title="Test product", canonical_slug="test-product")
    db_session.add(product)
    await db_session.flush()
    db_session.add(UserPurchase(user_id=user.id, product_id=product.id, store_name="Shop", purchase_price=12.5, currency="USD", notes="my note"))
    user.webhook_url = "https://discord.com/api/webhooks/123/SECRET-TOKEN"
    user.telegram_chat_id = "555"
    user.api_key = "ph_secret_key_value"
    await db_session.commit()
    return user, product


@pytest.mark.asyncio
async def test_export_has_the_personal_rows_and_no_secrets(client, db_session, auth_headers):
    await _seed(db_session)
    res = await client.get("/api/v1/personal-data/export", headers=auth_headers)
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    text = res.text
    body = json.loads(text)
    assert body["tables"]["user_purchases"][0]["notes"] == "my note"
    assert body["account"]["webhook_host"] == "discord.com" and body["account"]["api_key_set"] is True
    for secret in ("SECRET-TOKEN", "ph_secret_key_value", "hashed_password", "SecurePassword123"):
        assert secret not in text


@pytest.mark.asyncio
async def test_erase_needs_the_confirmation_word(client, db_session, auth_headers):
    await _seed(db_session)
    assert (await client.post("/api/v1/personal-data/erase", json={"confirm": "yes"}, headers=auth_headers)).status_code == 400
    assert (await db_session.execute(select(func.count()).select_from(UserPurchase))).scalar_one() == 1


@pytest.mark.asyncio
async def test_erase_removes_personal_rows_and_contact_fields_but_keeps_products_and_the_account(client, db_session, auth_headers):
    user, product = await _seed(db_session)
    user_id = user.id
    res = await client.post("/api/v1/personal-data/erase", json={"confirm": "ERASE"}, headers=auth_headers)
    assert res.status_code == 200 and res.json()["rows_removed"]["user_purchases"] == 1
    db_session.expire_all()
    assert (await db_session.execute(select(func.count()).select_from(UserPurchase))).scalar_one() == 0
    assert (await db_session.execute(select(func.count()).select_from(Product))).scalar_one() == 1        # public store data stays
    kept = (await db_session.execute(select(User).where(User.id == user_id))).scalar_one()
    assert kept.email == "authenticated-user@example.com" and kept.webhook_url is None and kept.telegram_chat_id is None and kept.api_key is None


@pytest.mark.asyncio
async def test_erase_never_touches_another_users_rows(client, db_session, auth_headers):
    from app.models.user import User as _U
    user, product = await _seed(db_session)
    other = _U(email="someone-else@example.com", hashed_password="x", full_name="Other")
    db_session.add(other)
    await db_session.flush()
    db_session.add(UserPurchase(user_id=other.id, product_id=product.id, store_name="Other shop", purchase_price=3.0, currency="USD"))
    await db_session.commit()
    res = await client.post("/api/v1/personal-data/erase", json={"confirm": "ERASE"}, headers=auth_headers)
    assert res.status_code == 200 and res.json()["rows_removed"]["user_purchases"] == 1 and res.json()["not_erased"]
    db_session.expire_all()
    left = (await db_session.execute(select(UserPurchase))).scalars().all()
    assert len(left) == 1 and left[0].store_name == "Other shop"
