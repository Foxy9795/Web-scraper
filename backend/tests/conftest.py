import asyncio
import os
import sys
from pathlib import Path

# Ensure backend root is always on sys.path across all platforms, CI runners, and test executors
backend_root = str(Path(__file__).resolve().parent.parent)
if backend_root not in sys.path:
    sys.path.insert(0, backend_root)

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

# On Windows, use WindowsSelectorEventLoopPolicy to provide add_reader for curl_cffi
if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    except Exception:
        pass

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.base import Base
from app.models.store import Store
from app.models.enums import StoreStatus, StoreTier, CountryCode
from app.services.store_registry import CANONICAL_STORES
from app.main import app

# Disable slowapi rate limiting in unit test suite
limiter.enabled = False

@pytest.fixture(autouse=True)
def reset_rate_limiter_state():
    limiter.enabled = False
    yield
    limiter.enabled = False

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


test_engine = create_async_engine(TEST_DB_URL, echo=False)
TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)


@pytest_asyncio.fixture(scope="function")
async def test_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestingSessionLocal() as session:
        for s in CANONICAL_STORES[:15]:
            store = Store(
                name=s["name"],
                domain=s["domain"],
                slug=s["slug"],
                country=s["country"],
                tier=s["tier"],
                status=StoreStatus.UNVERIFIED,
                verified_product_count=0
            )
            session.add(store)
        await session.commit()

    async with TestingSessionLocal() as session:
        yield session

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(scope="function")
async def db_session(test_db):
    yield test_db


@pytest_asyncio.fixture(scope="function")
async def client(test_db):
    async def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def auth_headers(client):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "authenticated-user@example.com",
            "password": "SecurePassword123!",
            "full_name": "Authenticated Test User",
            "preferred_currency": "USD",
        },
    )
    assert response.status_code == 201
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
