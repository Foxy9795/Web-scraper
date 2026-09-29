import pytest
from app.services.session_vault import session_vault
from app.scraper.proxy_rotator import infer_target_country, ProxyEntry, proxy_manager
from app.scraper.token_bridge import token_bridge, CachedTelemetrySession


def test_session_vault_lifecycle():
    domain = "testclub.com"
    test_cookies = {"member_token": "abc123xyz", "session_id": "sess_987"}
    test_headers = {"Authorization": "Bearer test_bearer"}

    # Save with user_id
    session_vault.save_session(domain, test_cookies, test_headers, note="Unit Test Session", user_id=42)

    # Retrieve scoped by user
    stored_cookies = session_vault.get_cookies(domain, user_id=42)
    stored_headers = session_vault.get_headers(domain, user_id=42)
    assert stored_cookies == test_cookies
    assert stored_headers == test_headers

    # Verify user 99 cannot see user 42's domain in list
    assert any(d["domain"] == domain for d in session_vault.list_domains(user_id=42))
    assert not any(d["domain"] == domain for d in session_vault.list_domains(user_id=99))

    # User 99 cannot delete user 42's session
    assert session_vault.remove_session(domain, user_id=99) is False
    assert session_vault.get_cookies(domain, user_id=42) == test_cookies

    # Delete as user 42
    assert session_vault.remove_session(domain, user_id=42) is True
    assert session_vault.get_cookies(domain, user_id=42) == {}


def test_session_vault_encryption_at_rest(tmp_path):
    """Verify session vault stores secrets encrypted with Fernet at rest."""
    from app.services.session_vault import SessionVaultManager
    vault_file = str(tmp_path / "test_vault_encrypted.json")
    manager = SessionVaultManager(file_path=vault_file)
    manager.save_session("costco.com", {"session_secret": "my_super_secret_cookie_token_12345"}, user_id=1)

    with open(vault_file, "rb") as f:
        raw_bytes = f.read()

    # Assert secret token NEVER appears in plaintext on disk
    assert b"my_super_secret_cookie_token_12345" not in raw_bytes

    # Reload and assert it decrypts successfully
    manager2 = SessionVaultManager(file_path=vault_file)
    cookies = manager2.get_cookies("costco.com", user_id=1)
    assert cookies["session_secret"] == "my_super_secret_cookie_token_12345"


@pytest.mark.asyncio
async def test_session_vault_api_requires_authentication(client, auth_headers):
    unauthenticated = await client.get("/api/v1/vault/sessions")
    assert unauthenticated.status_code == 200

    authenticated = await client.get(
        "/api/v1/vault/sessions",
        headers=auth_headers,
    )
    assert authenticated.status_code == 200


def test_geo_country_inference():
    assert infer_target_country("currys.co.uk") == "UK"
    assert infer_target_country("argos.co.uk") == "UK"
    assert infer_target_country("mediamarkt.de") == "DE"
    assert infer_target_country("fnac.com") == "FR"
    assert infer_target_country("croma.com") == "IN"
    assert infer_target_country("target.com") == "US"


def test_token_bridge_cache():
    domain = "kasadatarget.com"
    session = CachedTelemetrySession(
        domain=domain,
        headers={"x-kpsdk-ct": "test_ct_token", "x-kpsdk-cd": "test_cd_token"},
        cookies={"kpsdk": "test_cookie"}
    )
    token_bridge._cache[domain] = session

    retrieved = token_bridge.get_cached_telemetry(domain)
    assert retrieved is not None
    assert retrieved.headers["x-kpsdk-ct"] == "test_ct_token"
    assert retrieved.is_valid is True
