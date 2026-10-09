"""
Route-auth sweep: every API route must either require a logged-in user or be listed in PUBLIC_ROUTES with a reason.

A new route that forgets its auth dependency fails here, instead of shipping as an anonymous endpoint.
The check is static (it inspects FastAPI's dependency tree), so it needs no network, database or credentials.
"""
import pytest
from fastapi.routing import APIRoute

from app.api import auth as auth_module
from app.core.config import settings
from app.main import app

AUTH_DEPENDENCIES = {
    auth_module.get_current_user,
    auth_module.get_current_user_or_api_key,
    auth_module.require_admin_user,
    auth_module.require_current_user_id,
}

# (METHOD, path) -> reason it is deliberately reachable without a login.
PUBLIC_ROUTES: dict = {}


def _requires_login(dependant) -> bool:
    if dependant.call in AUTH_DEPENDENCIES:
        return True
    return any(_requires_login(sub) for sub in dependant.dependencies)


def _api_routes():
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                yield method, route.path, route


def test_every_route_requires_login_or_is_listed_as_public():
    unprotected = sorted(
        f"{method} {path}"
        for method, path, route in _api_routes()
        if not _requires_login(route.dependant) and (method, path) not in PUBLIC_ROUTES
    )
    assert not unprotected, (
        "These routes have no login dependency and are not in PUBLIC_ROUTES. Add Depends(get_current_user) "
        "(or require_admin_user), or list them as public with a reason:\n  " + "\n  ".join(unprotected)
    )


def test_public_allowlist_has_no_stale_entries():
    existing = {(method, path) for method, path, _ in _api_routes()}
    stale = sorted(f"{m} {p}" for (m, p) in PUBLIC_ROUTES if (m, p) not in existing)
    assert not stale, "PUBLIC_ROUTES lists routes that no longer exist:\n  " + "\n  ".join(stale)


@pytest.fixture
def guest_off(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_GUEST_ACCESS", False)


@pytest.mark.asyncio
async def test_ai_dossier_rejects_anonymous_callers(client, guest_off):
    """The Gemini-spending endpoint must never answer an anonymous request."""
    response = await client.post("/api/v1/intelligence/1/ai-dossier")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_ai_dossier_accepts_logged_in_users(client, guest_off, auth_headers):
    """A logged-in user gets past auth (404/409 for a missing product or unset Gemini key is fine; 401 is not)."""
    response = await client.post("/api/v1/intelligence/1/ai-dossier", headers=auth_headers)
    assert response.status_code != 401
