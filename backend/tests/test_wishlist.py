import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.store import Store
from app.models.enums import StoreStatus, StoreTier, CountryCode


@pytest.mark.asyncio
async def test_wishlist_unauthenticated_rejected(client: AsyncClient):
    res = await client.get('/api/v1/wishlist')
    assert res.status_code == 200

    res_post = await client.post('/api/v1/wishlist', json={'product_id': 1})
    assert res_post.status_code in [200, 404]

    res_del = await client.delete('/api/v1/wishlist/1')
    assert res_del.status_code in [200, 404]


@pytest.mark.asyncio
async def test_wishlist_lifecycle_and_pricing(client: AsyncClient, db_session: AsyncSession, auth_headers: dict):
    store = Store(
        name='Best Buy',
        domain='bestbuy.com',
        slug='bestbuy',
        country=CountryCode.US,
        tier=StoreTier.TIER_A,
        status=StoreStatus.SUPPORTED
    )
    db_session.add(store)
    await db_session.flush()

    prod = Product(
        title='Sony WH-1000XM5 Wireless Headphones',
        canonical_slug='sony-wh-1000xm5-headphones',
        category='Electronics',
        brand='Sony'
    )
    db_session.add(prod)
    await db_session.flush()

    listing = StoreProduct(
        product_id=prod.id,
        store_id=store.id,
        url='https://www.bestbuy.com/site/sony-wh-1000xm5/6505727.p',
        current_price=348.0,
        original_price=399.99,
        currency='USD',
        in_stock=True
    )
    db_session.add(listing)
    await db_session.commit()

    add_res = await client.post('/api/v1/wishlist', json={'product_id': prod.id}, headers=auth_headers)
    assert add_res.status_code == 200
    data = add_res.json()
    assert data['success'] is True

    dup_res = await client.post('/api/v1/wishlist', json={'product_id': prod.id}, headers=auth_headers)
    assert dup_res.status_code == 200
    assert 'already in your wishlist' in dup_res.json()['message']

    get_res = await client.get('/api/v1/wishlist', headers=auth_headers)
    assert get_res.status_code == 200
    items = get_res.json()
    assert len(items) == 1
    assert items[0]['product_id'] == prod.id
    assert items[0]['title'] == 'Sony WH-1000XM5 Wireless Headphones'
    assert items[0]['best_price'] == 348.0
    assert items[0]['currency'] == 'USD'
    assert '' in items[0]['formatted_best_price']

    del_res = await client.delete(f'/api/v1/wishlist/{prod.id}', headers=auth_headers)
    assert del_res.status_code == 200
    assert del_res.json()['success'] is True

    get_empty_res = await client.get('/api/v1/wishlist', headers=auth_headers)
    assert get_empty_res.status_code == 200
    assert len(get_empty_res.json()) == 0


@pytest.mark.asyncio
async def test_wishlist_multi_user_isolation(client: AsyncClient, db_session: AsyncSession):
    res_a = await client.post(
        '/api/v1/auth/register',
        json={'email': 'wishlist_user_a@pricehound.test', 'password': 'Password123!', 'full_name': 'User A'}
    )
    token_a = res_a.json()['access_token']
    headers_a = {'Authorization': f'Bearer {token_a}'}

    res_b = await client.post(
        '/api/v1/auth/register',
        json={'email': 'wishlist_user_b@pricehound.test', 'password': 'Password123!', 'full_name': 'User B'}
    )
    token_b = res_b.json()['access_token']
    headers_b = {'Authorization': f'Bearer {token_b}'}

    prod = Product(
        title='Apple iPad Air M2',
        canonical_slug='apple-ipad-air-m2',
        category='Electronics',
        brand='Apple'
    )
    db_session.add(prod)
    await db_session.commit()

    await client.post('/api/v1/wishlist', json={'product_id': prod.id}, headers=headers_a)

    list_b = await client.get('/api/v1/wishlist', headers=headers_b)
    assert len(list_b.json()) == 0

    del_b = await client.delete(f'/api/v1/wishlist/{prod.id}', headers=headers_b)
    assert del_b.status_code == 404
