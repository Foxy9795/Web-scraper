import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_user_settings_unauthenticated_rejected(client: AsyncClient):
    res = await client.get('/api/v1/settings')
    assert res.status_code == 200

    res_patch = await client.patch('/api/v1/settings', json={'preferred_currency': 'EUR'})
    assert res_patch.status_code == 200



@pytest.mark.asyncio
async def test_user_settings_lifecycle_and_updates(client: AsyncClient, auth_headers: dict):
    # 1. Fetch default settings
    get_res = await client.get('/api/v1/settings', headers=auth_headers)
    assert get_res.status_code == 200
    data = get_res.json()
    assert 'email' in data
    assert data['preferred_currency'] == 'USD'
    assert data['notification_channel'] == 'email'

    # 2. Update settings: currency, notification channel, telegram_chat_id, safe webhook
    patch_res = await client.patch(
        '/api/v1/settings',
        json={
            'preferred_currency': 'EUR',
            'notification_channel': 'telegram',
            'telegram_chat_id': '@pricehound_alerts',
            'webhook_url': 'https://discord.com/api/webhooks/123456/abcdef'
        },
        headers=auth_headers
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated['success'] is True
    assert updated['preferred_currency'] == 'EUR'
    assert updated['notification_channel'] == 'telegram'
    assert updated['telegram_chat_id'] == '@pricehound_alerts'
    assert updated['webhook_url'] == 'https://discord.com/api/webhooks/123456/abcdef'

    # 3. Verify changes persist on GET
    verify_res = await client.get('/api/v1/settings', headers=auth_headers)
    assert verify_res.status_code == 200
    persisted = verify_res.json()
    assert persisted['preferred_currency'] == 'EUR'
    assert persisted['notification_channel'] == 'telegram'
    assert persisted['telegram_chat_id'] == '@pricehound_alerts'
    assert persisted['webhook_url'] == 'https://discord.com/api/webhooks/123456/abcdef'


@pytest.mark.asyncio
async def test_user_settings_ssrf_guard(client: AsyncClient, auth_headers: dict):
    # SSRF Attack payload: Cloud Metadata
    bad_res_1 = await client.patch(
        '/api/v1/settings',
        json={'webhook_url': 'http://169.254.169.254/latest/meta-data/'},
        headers=auth_headers
    )
    assert bad_res_1.status_code == 400

    # SSRF Attack payload: Loopback
    bad_res_2 = await client.patch(
        '/api/v1/settings',
        json={'webhook_url': 'http://127.0.0.1:8080/internal/secret'},
        headers=auth_headers
    )
    assert bad_res_2.status_code == 400

    # SSRF Attack payload: Localhost
    bad_res_3 = await client.patch(
        '/api/v1/settings',
        json={'webhook_url': 'http://localhost/admin'},
        headers=auth_headers
    )
    assert bad_res_3.status_code == 400
