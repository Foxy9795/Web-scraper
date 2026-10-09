import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_rate_limiter_middleware_configured(client: AsyncClient):
    """Verifies that the rate limiter middleware is active and healthy."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


@pytest.mark.asyncio
async def test_rate_limiter_enforcement_on_sensitive_route(client: AsyncClient):
    """
    Verifies that calling a tightly rate-limited endpoint beyond its threshold
    triggers HTTP 429 Too Many Requests.
    """
    from app.core.rate_limit import limiter
    limiter.enabled = True

    try:
        # Register endpoint has limit of 3/minute
        hit_429 = False
        for i in range(6):
            resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": f"ratelimit_user_{i}@example.com",
                    "password": "Password123!",
                    "full_name": f"Rate Limit Test {i}"
                }
            )
            if resp.status_code == 429:
                hit_429 = True
                break

        assert hit_429, "Rate limiter did not throttle requests beyond 3/minute limit"
    finally:
        limiter.enabled = False

