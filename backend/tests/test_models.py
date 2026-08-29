import pytest
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Product, StorePrice, PriceHistory, User, PriceAlert, VaultSession


@pytest.mark.asyncio
async def test_product_store_price_history_cascade(db_session: AsyncSession):
    # 1. Create Product
    product = Product(
        canonical_name="Sony PlayStation 5 Console Slim",
        category="Gaming",
        image_url="https://images.example.com/ps5.jpg",
        description="Next-gen gaming console"
    )
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)

    assert product.id is not None
    assert product.canonical_name == "Sony PlayStation 5 Console Slim"

    # 2. Add StorePrice
    sp = StorePrice(
        product_id=product.id,
        store_domain="bestbuy.com",
        url="https://www.bestbuy.com/site/ps5-slim/6564756.p",
        price=449.99,
        currency="USD",
        in_stock=True,
        resolution_layer="layer2_curl_cffi"
    )
    db_session.add(sp)
    await db_session.commit()
    await db_session.refresh(sp)

    assert sp.id is not None
    assert sp.price == 449.99
    assert sp.resolution_layer == "layer2_curl_cffi"

    # 3. Add PriceHistory
    ph = PriceHistory(
        store_price_id=sp.id,
        price=449.99,
        recorded_at=datetime.now(timezone.utc)
    )
    db_session.add(ph)
    await db_session.commit()
    await db_session.refresh(ph)

    assert ph.id is not None
    assert ph.price == 449.99

    # 4. Add User & PriceAlert
    user = User(
        email="shopper@pricehound.local",
        hashed_password="fakehashedpassword123",
        is_active=True
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    alert = PriceAlert(
        product_id=product.id,
        user_id=user.id,
        target_price=399.99,
        active=True
    )
    db_session.add(alert)
    await db_session.commit()
    await db_session.refresh(alert)

    assert alert.id is not None
    assert alert.target_price == 399.99
    assert alert.active is True

    # 5. Add VaultSession
    vault = VaultSession(
        user_id=user.id,
        domain="costco.com",
        cookies_json='{"membership": "active_gold"}',
        note="Costco Executive Member"
    )
    db_session.add(vault)
    await db_session.commit()
    await db_session.refresh(vault)

    assert vault.id is not None
    assert vault.domain == "costco.com"
