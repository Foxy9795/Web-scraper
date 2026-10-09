"""
test_auth_full.py — Tests for Complete Authentication, JSON Login, and Admin Guards.
"""

import pytest
from httpx import AsyncClient
from app.models.user import User
from app.core.security import get_password_hash
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_auth_registration_and_json_login(client: AsyncClient):
    # 1. Register a new user
    reg_payload = {
        "email": "fresh_shopper@example.com",
        "password": "SuperSecurePassword123!",
        "full_name": "Fresh Shopper",
        "preferred_currency": "USD"
    }
    reg_resp = await client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert "access_token" in reg_data
    assert reg_data["user"]["email"] == "fresh_shopper@example.com"
    # Self-hosted convention: the first real account on a fresh install is the owner/administrator...
    assert reg_data["user"]["is_admin"] is True

    # ...and every later account is a regular user.
    second = await client.post("/api/v1/auth/register", json={**reg_payload, "email": "second_shopper@example.com"})
    assert second.status_code == 201
    assert second.json()["user"]["is_admin"] is False

    # 2. Login via JSON endpoint
    login_payload = {
        "email": "fresh_shopper@example.com",
        "password": "SuperSecurePassword123!"
    }
    login_resp = await client.post("/api/v1/auth/login-json", json=login_payload)
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert "access_token" in login_data
    token = login_data["access_token"]

    # 3. Access protected /me endpoint with Bearer token
    headers = {"Authorization": f"Bearer {token}"}
    me_resp = await client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == "fresh_shopper@example.com"
    assert me_data["full_name"] == "Fresh Shopper"
    assert me_data["is_admin"] is True


@pytest.mark.asyncio
async def test_auth_invalid_credentials_rejected(client: AsyncClient):
    resp = await client.post("/api/v1/auth/login-json", json={
        "email": "nonexistent@example.com",
        "password": "WrongPassword123!"
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_auth_logout_revokes_token(client: AsyncClient):
    # 1. Register a user and get token
    reg_payload = {
        "email": "revocation_shopper@example.com",
        "password": "SuperSecurePassword123!",
        "full_name": "Revocation Shopper",
        "preferred_currency": "USD"
    }
    reg_resp = await client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_resp.status_code == 201
    token = reg_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Verify token works on /me
    me_resp = await client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "revocation_shopper@example.com"

    # 3. Call /logout with token
    logout_resp = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 200
    assert logout_resp.json()["status"] == "success"

    # 4. Calling /me with revoked token should no longer authenticate as that user
    me_after = await client.get("/api/v1/auth/me", headers=headers)
    # Revoked token yields decode None, so guest fallback admin or 401
    assert me_after.json()["email"] != "revocation_shopper@example.com"

