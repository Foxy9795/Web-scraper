"""
test_security_hardening.py — regression tests for the security & integrity fixes made on top of the
three source variants (Antigravity / Codex / Cursor).

Every test here fails on the original code:
  * unauthenticated callers silently became the root admin (hardcoded password) in every mode
  * .env `PRICEHOUND_ENV=production` was ignored, so the production secret-key guard never ran
  * user-supplied product URLs were fetched without any SSRF check
  * personal API keys were stored in plaintext
  * the extension ingest endpoint was anonymous and accepted markup in the hostname
  * the custom-rule scraper ran on a layer *name* instead of HTML and accepted ReDoS patterns
"""

import pytest
from sqlalchemy import select

from app.core.config import Settings, settings
from app.core.security import hash_api_key, get_password_hash
from app.models.user import User


# ─────────────────────────── configuration ───────────────────────────

def test_env_file_aliases_are_honoured(tmp_path, monkeypatch):
    """`PRICEHOUND_ENV` / `PRICEHOUND_CUSTOM_PROXIES` documented in .env.example must actually be read."""
    # The suite pins these via real environment variables (which outrank a .env file); clear them here.
    for name in ("PRICEHOUND_ENV", "ENVIRONMENT", "SECRET_KEY", "PRICEHOUND_ALLOW_GUEST", "PRICEHOUND_CUSTOM_PROXIES"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "PRICEHOUND_ENV=production\n"
        "SECRET_KEY=" + "k" * 48 + "\n"
        "PRICEHOUND_CUSTOM_PROXIES=http://proxy.example:8080\n"
        "PRICEHOUND_ALLOW_GUEST=true\n",
        encoding="utf-8",
    )
    cfg = Settings(_env_file=str(env_file))
    assert cfg.ENVIRONMENT == "production"
    assert cfg.CUSTOM_PROXIES == "http://proxy.example:8080"
    assert cfg.is_production is True
    # guest access can never be enabled in production, even when explicitly requested
    assert cfg.ALLOW_GUEST_ACCESS is True
    assert cfg.guest_access_enabled is False


def test_production_rejects_placeholder_secret(tmp_path, monkeypatch):
    for name in ("PRICEHOUND_ENV", "ENVIRONMENT", "SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("PRICEHOUND_ENV=production\nSECRET_KEY=replace_with_a_secure_random_hex_token_min_32_chars\n")
    with pytest.raises(RuntimeError, match="insecure"):
        Settings(_env_file=str(env_file)).validate_security()


def test_dev_secret_is_random_and_persisted(tmp_path, monkeypatch):
    from app.core import config

    monkeypatch.delenv("SECRET_KEY", raising=False)
    first = config._load_or_create_dev_secret(str(tmp_path))
    second = config._load_or_create_dev_secret(str(tmp_path))
    assert first == second and len(first) >= 64
    assert first not in config.INSECURE_DEFAULT_SECRET_KEYS


# ─────────────────────────── authentication ───────────────────────────

@pytest.mark.asyncio
async def test_guest_session_has_no_known_password(client, db_session):
    me = await client.get("/api/v1/auth/me")  # dev mode: guest session
    assert me.status_code == 200 and me.json()["email"] == "admin@pricehound.local"

    login = await client.post(
        "/api/v1/auth/login-json",
        json={"email": "admin@pricehound.local", "password": "PriceHoundMasterAdmin2026!"},
    )
    assert login.status_code == 401


@pytest.mark.asyncio
async def test_legacy_default_admin_password_is_rotated(client, db_session):
    legacy = User(
        email="admin@pricehound.local",
        hashed_password=get_password_hash("PriceHoundMasterAdmin2026!"),
        is_admin=True,
    )
    db_session.add(legacy)
    await db_session.commit()

    assert (await client.get("/api/v1/auth/me")).status_code == 200  # touches the guest identity -> rotation
    login = await client.post(
        "/api/v1/auth/login-json",
        json={"email": "admin@pricehound.local", "password": "PriceHoundMasterAdmin2026!"},
    )
    assert login.status_code == 401


@pytest.mark.asyncio
async def test_guest_access_is_disabled_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (await client.post("/api/v1/products/scrape", json={"url": "https://example.com/p/1"})).status_code == 401
    # a token-less caller also cannot delete or rescrape catalog items
    assert (await client.delete("/api/v1/products/1")).status_code == 401
    assert (await client.post("/api/v1/products/1/rescrape")).status_code == 401


@pytest.mark.asyncio
async def test_reserved_guest_email_cannot_be_registered(client):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": "admin@pricehound.local", "password": "SecurePassword123!"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_deactivated_user_cannot_log_in(client, db_session):
    await client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "SecurePassword123!"})
    await client.post("/api/v1/auth/register", json={"email": "gone@example.com", "password": "SecurePassword123!"})
    user = (await db_session.execute(select(User).where(User.email == "gone@example.com"))).scalar_one()
    user.is_active = False
    await db_session.commit()
    resp = await client.post("/api/v1/auth/login-json", json={"email": "gone@example.com", "password": "SecurePassword123!"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_only_routes_reject_regular_users(client):
    await client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "SecurePassword123!"})
    reg = await client.post("/api/v1/auth/register", json={"email": "regular@example.com", "password": "SecurePassword123!"})
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert reg.json()["user"]["is_admin"] is False

    assert (await client.get("/api/v1/scraper/proxies", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/audit/health", headers=headers)).status_code == 403
    assert (await client.delete("/api/v1/products/1", headers=headers)).status_code == 403


# ─────────────────────────── API keys ───────────────────────────

@pytest.mark.asyncio
async def test_api_key_is_stored_hashed_and_still_authenticates(client, db_session):
    gen = await client.post("/api/v1/user/api-key")
    raw = gen.json()["api_key"]
    stored = (await db_session.execute(select(User).where(User.api_key.is_not(None)))).scalar_one()
    assert stored.api_key == hash_api_key(raw) and raw not in stored.api_key

    ok = await client.get("/api/v1/data/history", headers={"X-API-Key": raw})
    assert ok.status_code == 200
    bad = await client.get("/api/v1/data/history", headers={"X-API-Key": raw + "x"})
    assert bad.status_code == 401


@pytest.mark.asyncio
async def test_legacy_plaintext_api_key_is_upgraded_on_first_use(client, db_session):
    legacy_key = "ph_live_legacyplaintextkey_0123456789"
    db_session.add(User(email="legacy@example.com", hashed_password="x", api_key=legacy_key))
    await db_session.commit()

    resp = await client.get("/api/v1/data/history", headers={"X-API-Key": legacy_key})
    assert resp.status_code == 200
    user = (await db_session.execute(select(User).where(User.email == "legacy@example.com"))).scalar_one()
    assert user.api_key == hash_api_key(legacy_key)


# ─────────────────────────── SSRF ───────────────────────────

@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://localhost:8000/x",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://100.64.0.1/",          # CGNAT / shared address space (is_private is False for this one)
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",  # IPv4-mapped IPv6 loopback
        "http://metadata.google.internal/",
        "ftp://example.com/file",
        "file:///etc/passwd",
    ],
)
def test_ssrf_guard_blocks_non_public_targets(url):
    from app.services.image_resolver import is_safe_url_host

    assert is_safe_url_host(url) is False


def test_ssrf_guard_allows_public_ip_literal():
    from app.services.image_resolver import is_safe_url_host

    assert is_safe_url_host("https://93.184.216.34/product") is True


@pytest.mark.asyncio
async def test_scrape_endpoint_rejects_internal_addresses(client):
    for url in ("http://127.0.0.1:8000/api/v1/health", "http://169.254.169.254/latest/meta-data/", "http://10.1.2.3/p"):
        resp = await client.post("/api/v1/products/scrape", json={"url": url})
        assert resp.status_code == 422, url
        assert "public" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_cascade_refuses_internal_urls_without_any_network_io(monkeypatch):
    from app.scraper.cascade import ScraperCascade

    async def boom(*_a, **_k):  # any real fetch would be a SSRF
        raise AssertionError("no layer may run for a non-public URL")

    cascade = ScraperCascade()
    monkeypatch.setattr(cascade, "_execute_cascade", boom)
    assert await cascade.scrape("http://127.0.0.1:8000/secret") == (None, "FAILED")
    assert await cascade.fetch_html("http://10.0.0.1/") == (None, "FAILED")


@pytest.mark.asyncio
async def test_bulk_import_is_bounded(client):
    too_many = {"urls": [f"https://example.com/p/{i}" for i in range(26)]}
    assert (await client.post("/api/v1/products/bulk-import", json=too_many)).status_code == 422


# ─────────────────────────── extension ingest ───────────────────────────

@pytest.mark.asyncio
async def test_extension_ingest_requires_auth_when_guests_are_off(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    resp = await client.post("/api/v1/extension/ingest", json={"url": "https://shop.example.com/p", "html": "<html></html>"})
    assert resp.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_url",
    [
        "https://<img src=x onerror=alert(1)>.com/p",   # markup in the hostname -> stored XSS via Store.name
        "http://127.0.0.1:8000/p",
        "javascript:alert(1)",
        "https://localhost/p",
    ],
)
async def test_extension_ingest_rejects_hostile_urls(client, bad_url):
    resp = await client.post("/api/v1/extension/ingest", json={"url": bad_url, "html": "<html><h1>x</h1></html>"})
    assert resp.status_code == 400


# ─────────────────────────── scraper gateway & custom rules ───────────────────────────

@pytest.mark.asyncio
async def test_gateway_rejects_internal_urls_and_bad_proxies(client):
    resp = await client.post("/api/v1/scraper/extract", json={"url": "http://127.0.0.1/x"})
    assert resp.status_code == 400
    bad_proxy = await client.post("/api/v1/scraper/proxies", json={"proxy_url": "file:///etc/passwd"})
    assert bad_proxy.status_code == 400
    ok_proxy = await client.post("/api/v1/scraper/proxies", json={"proxy_url": "http://user:secret@proxy.example:8080"})
    assert ok_proxy.status_code == 200
    assert "secret" not in ok_proxy.text  # credentials are never echoed back
    await client.delete("/api/v1/scraper/proxies")


def test_custom_rule_regex_redos_is_rejected():
    from app.services.custom_rule_extractor import _safe_regex_search

    assert _safe_regex_search(r"(a+)+$", "a" * 40 + "!") is None            # nested quantifier -> refused
    assert _safe_regex_search("x" * 500, "x") is None                        # oversized -> refused
    assert _safe_regex_search("(", "text") is None                           # invalid -> no match, no crash
    match = _safe_regex_search(r"\$([0-9,]+\.[0-9]{2})", "Now only $1,299.00 today")
    assert match and match.group(1) == "1,299.00"


@pytest.mark.asyncio
async def test_custom_rule_scraper_runs_on_raw_html_not_layer_name(monkeypatch):
    """Regression: test_live_custom_rule unpacked scrape()'s (data, LAYER_NAME) and ran selectors on the layer name."""
    from app.scraper.cascade import ScraperCascade
    from app.services.custom_rule_extractor import test_live_custom_rule as run_custom_rule

    html = '<html><head><title>Widget</title></head><body><span class="amt">$49.99</span></body></html>'

    async def fake_fetch(_self, _url):
        return html, "L1_HTTPX"

    monkeypatch.setattr(ScraperCascade, "fetch_html", fake_fetch)
    result = await run_custom_rule("https://shop.example.com/widget", {"price_selector": "span.amt"})
    assert result["ok"] is True
    assert result["data"]["price"] == 49.99 and result["data"]["title"] == "Widget"


# ─────────────────────────── telegram webhook ───────────────────────────

@pytest.mark.asyncio
async def test_telegram_webhook_requires_matching_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_WEBHOOK_SECRET", "s3cret-token")
    payload = {"message": {"chat": {"id": 1}, "text": "/help"}}
    assert (await client.post("/api/v1/integrations/telegram/webhook", json=payload)).status_code == 403
    wrong = await client.post("/api/v1/integrations/telegram/webhook", json=payload, headers={"X-Telegram-Bot-Api-Secret-Token": "nope"})
    assert wrong.status_code == 403
    right = await client.post("/api/v1/integrations/telegram/webhook", json=payload, headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret-token"})
    assert right.status_code == 200


@pytest.mark.asyncio
async def test_telegram_webhook_closed_in_production_without_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "TELEGRAM_WEBHOOK_SECRET", "")
    resp = await client.post("/api/v1/integrations/telegram/webhook", json={"message": {"chat": {"id": 1}, "text": "/help"}})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_health_endpoint_is_minimal_in_production(client, monkeypatch):
    dev = (await client.get("/health")).json()
    assert "circuit_breaker" in dev and "scheduler" in dev   # full diagnostics for local development

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    prod = (await client.get("/health")).json()
    assert prod == {"status": "healthy", "version": settings.VERSION}


@pytest.mark.asyncio
async def test_registration_can_be_closed(client, monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_REGISTRATION", False)
    resp = await client.post("/api/v1/auth/register", json={"email": "late@example.com", "password": "SecurePassword123!"})
    assert resp.status_code == 403
    # existing accounts keep working
    monkeypatch.setattr(settings, "ALLOW_REGISTRATION", True)
    assert (await client.post("/api/v1/auth/register", json={"email": "ok@example.com", "password": "SecurePassword123!"})).status_code == 201


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("http://localhost:3000", ["http://localhost:3000"]),
        ("http://a.example, http://b.example", ["http://a.example", "http://b.example"]),
        ('["http://a.example","http://b.example"]', ["http://a.example", "http://b.example"]),
    ],
)
def test_allowed_origins_accepts_plain_comma_separated_and_json(raw, expected, monkeypatch):
    """docker-compose passes ALLOWED_ORIGINS as a plain string; it must not crash settings parsing."""
    monkeypatch.setenv("ALLOWED_ORIGINS", raw)
    assert Settings().ALLOWED_ORIGINS == expected



def test_logout_survives_a_server_restart(tmp_path, monkeypatch):
    """A revoked token must stay revoked after the process restarts (the registry used to live only in memory)."""
    from app.core import security
    monkeypatch.setattr(security.settings, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(security, "_REVOKED_TOKENS", {})
    monkeypatch.setattr(security, "_revocations_loaded", False)
    token = security.create_access_token({"sub": "42"})
    assert security.decode_access_token(token) is not None
    security.revoke_token(token)
    assert security.decode_access_token(token) is None

    # simulate a restart: empty memory, nothing loaded yet
    monkeypatch.setattr(security, "_REVOKED_TOKENS", {})
    monkeypatch.setattr(security, "_revocations_loaded", False)
    assert security.is_token_revoked(token) is True
    assert security.decode_access_token(token) is None
    other = security.create_access_token({"sub": "43"})
    assert security.decode_access_token(other) is not None
