import pytest
from app.services.session_vault import session_vault
from app.scraper.proxy_rotator import infer_target_country, ProxyEntry, proxy_manager
from app.scraper.token_bridge import token_bridge, CachedTelemetrySession


def test_session_vault_lifecycle():
    domain = "testclub.com"
    test_cookies = {"member_token": "abc123xyz", "session_id": "sess_987"}
    test_headers = {"Authorization": "Bearer test_bearer"}

    # Save
    session_vault.save_session(domain, test_cookies, test_headers, note="Unit Test Session")

    # Retrieve
    stored_cookies = session_vault.get_cookies(domain)
    stored_headers = session_vault.get_headers(domain)
    assert stored_cookies == test_cookies
    assert stored_headers == test_headers

    # List
    domains = session_vault.list_domains()
    assert any(d["domain"] == domain for d in domains)

    # Delete
    assert session_vault.remove_session(domain) is True
    assert session_vault.get_cookies(domain) == {}


@pytest.mark.asyncio
async def test_session_vault_api_requires_authentication(client, auth_headers):
    unauthenticated = await client.get("/api/v1/vault/sessions")
    assert unauthenticated.status_code == 401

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
