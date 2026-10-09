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

_P = "/api/v1"
_CATALOG = "public catalogue/price data, read-only"
_TOKEN = "protected by an unguessable share token in the URL (capability link), not by a login"
_AUTH = "must be reachable before a session exists"

# (METHOD, path) -> reason it is deliberately reachable without a login. Adding a route here is a security decision: say why.
PUBLIC_ROUTES: dict = {
    ("GET", "/health"): "liveness probe",
    ("GET", f"{_P}/health"): "liveness probe",
    ("POST", f"{_P}/auth/login"): _AUTH,
    ("POST", f"{_P}/auth/login-json"): _AUTH,
    ("POST", f"{_P}/auth/register"): _AUTH,
    ("POST", f"{_P}/auth/logout"): "revokes the caller's own token if one is sent; harmless without one",
    ("POST", f"{_P}/integrations/telegram/webhook"): "verifies X-Telegram-Bot-Api-Secret-Token itself and refuses to run in production without a configured secret",
    ("GET", f"{_P}/images/proxy"): "serves product photos to <img> tags; SSRF-checked, size-capped, rate-limited",
    ("GET", f"{_P}/products/"): _CATALOG,
    ("GET", f"{_P}/products/{{product_id}}"): _CATALOG,
    ("GET", f"{_P}/products/{{product_id}}/variants"): _CATALOG,
    ("GET", f"{_P}/stores/"): _CATALOG,
    ("GET", f"{_P}/stores/{{store_id}}"): _CATALOG,
    ("GET", f"{_P}/compare/"): _CATALOG,
    ("GET", f"{_P}/compare/discover"): _CATALOG,
    ("GET", f"{_P}/deals/"): _CATALOG,
    ("GET", f"{_P}/deals/feed"): _CATALOG,
    ("GET", f"{_P}/deals/feed.json"): _CATALOG,
    ("GET", f"{_P}/deals/feed.xml"): "public RSS feed",
    ("GET", f"{_P}/groups/suggestions"): "product clusters from the public catalogue (optional user only personalises)",
    ("GET", f"{_P}/intelligence/{{product_id}}/suite"): "computed from public price history; never calls Gemini",
    ("GET", f"{_P}/intelligence/{{product_id}}/forecast"): "computed from public price history",
    ("GET", f"{_P}/intelligence/{{product_id}}/variants"): "reads the store page on request; same data as the public product page",
    ("GET", f"{_P}/reviews/product/{{product_id}}"): _CATALOG,
    ("GET", f"{_P}/deal-notes/listing/{{store_product_id}}"): "community notes; exposes only the author's display name",
    ("GET", f"{_P}/wishlist/shared/{{share_token}}"): _TOKEN,
    ("POST", f"{_P}/wishlist/shared/{{share_token}}/claim/{{product_id}}"): _TOKEN,
    ("POST", f"{_P}/wishlist/shared/{{share_token}}/unclaim/{{product_id}}"): _TOKEN,
}


def _requires_login(dependant) -> bool:
    if dependant.call in AUTH_DEPENDENCIES:
        return True
    return any(_requires_login(sub) for sub in dependant.dependencies)


def _api_routes():
    """(METHOD, full path, object with .dependant) for every API route, including those behind include_router()."""
    for route in app.routes:
        if isinstance(route, APIRoute):
            candidates = [route]
        elif hasattr(route, "effective_route_contexts"):   # FastAPI >= 0.14x keeps included routers nested, not flattened
            candidates = list(route.effective_route_contexts())
        else:
            continue
        for item in candidates:
            for method in sorted(item.methods - {"HEAD", "OPTIONS"}):
                yield method, item.path, item


def test_sweep_actually_sees_the_api():
    """Guard: if a FastAPI upgrade changes how routes are exposed, fail here instead of passing on an empty list."""
    assert len(list(_api_routes())) > 80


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
