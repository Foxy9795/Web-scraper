"""Only PriceHound's own dashboard addresses may read the local API from a browser page; any other website must get no CORS permission."""
import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["https://evil.example", "http://evil.example", "http://localhost.evil.example", "http://127.0.0.1.evil.example:3010", "null"])
async def test_a_foreign_website_gets_no_cors_permission(client, origin):
    res = await client.get("/health", headers={"Origin": origin})
    assert "access-control-allow-origin" not in res.headers
    pre = await client.options("/api/v1/changes", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["http://localhost:3010", "http://127.0.0.1:3010"])
async def test_the_dashboards_own_addresses_are_allowed(client, origin):
    res = await client.get("/health", headers={"Origin": origin})
    assert res.headers.get("access-control-allow-origin") == origin
    assert res.headers.get("access-control-allow-credentials") == "true"


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["evil-rebind.example", "127.0.0.1.evil.example", "localhost.evil.example:8010"])
async def test_a_foreign_host_name_is_refused(client, host):
    """DNS rebinding: a website that points its own domain at 127.0.0.1 reaches the server with its own name in the Host header."""
    for path in ("/health", "/api/v1/health", "/api/v1/changes"):
        res = await client.get(path, headers={"Host": host})
        assert res.status_code == 400, (path, host, res.status_code)


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["127.0.0.1:8010", "localhost:8010", "localhost", "[::1]:8010"])
async def test_the_loopback_names_are_answered(client, host):
    res = await client.get("/health", headers={"Host": host})
    assert res.status_code == 200


def test_the_third_party_reader_is_off_unless_turned_on():
    from app.core.config import Settings
    assert Settings.model_fields["ALLOW_THIRD_PARTY_READERS"].default is False


def test_the_test_host_names_are_not_accepted_in_production():
    import importlib
    import os
    import subprocess
    import sys
    code = "import os; os.environ['PRICEHOUND_ENV']='production'; os.environ['SECRET_KEY']='x'*40; import app.main as m; print(sorted(m._ALLOWED_HOSTS))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__)), timeout=120)
    assert "testserver" not in out.stdout and "'test'" not in out.stdout and "127.0.0.1" in out.stdout, out.stdout + out.stderr[-400:]
    assert importlib  # keeps the import list honest for linters


@pytest.mark.asyncio
async def test_a_cross_site_write_is_refused_but_the_dashboard_and_scripts_pass(client, auth_headers):
    """Second advisor review (2026-11-01): a form on another website could POST to the local API; state-changing requests need no Origin or an allowed one."""
    from app.core.config import settings
    url = "/api/v1/products/999999/merge-into/999998"
    assert (await client.post(url, headers={**auth_headers, "Origin": "https://evil.example"})).status_code == 403
    for origin in (settings.ALLOWED_ORIGINS[0], "chrome-extension://abcdef", None):
        headers = dict(auth_headers)
        if origin:
            headers["Origin"] = origin
        assert (await client.post(url, headers=headers)).status_code != 403
