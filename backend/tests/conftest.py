import asyncio
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

# ── Test isolation ───────────────────────────────────────────────────────────
# Must run BEFORE the "app" package is imported: point every piece of mutable runtime state (SQLite file, image cache,
# session vault, learned strategies, integration settings, browser profiles) at a throw-away directory so the
# suite can never read or modify a developer's real data or leave artifacts inside the source tree.
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="pricehound-tests-")
atexit.register(shutil.rmtree, _TEST_DATA_DIR, ignore_errors=True)
os.environ["PRICEHOUND_DATA_DIR"] = _TEST_DATA_DIR
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + Path(_TEST_DATA_DIR, "test.db").as_posix()
os.environ["PRICEHOUND_ENV"] = "development"
os.environ["PRICEHOUND_ALLOW_GUEST"] = "true"
os.environ["ENABLE_LOCAL_SLM"] = "false"   # tests never talk to a model on the developer's computer; the local-model tests switch it on themselves
os.environ["SECRET_KEY"] = "pytest-only-secret-key-0123456789abcdef0123456789abcdef"
# Tests must never talk to real third-party services with a developer's real credentials (cost, flakiness, leaks).
for _name in (
    "GEMINI_API_KEY", "GEMINI_MODEL", "MANAGED_SCRAPER_API_KEY", "NOPECHA_API_KEY", "CAPTCHA_SOLVER_SIDECAR_URL",
    "REMOTE_BROWSER_WS_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET", "SMTP_HOST", "SMTP_USER",
    "SMTP_PASSWORD", "REDIS_URL", "PRICEHOUND_CUSTOM_PROXIES", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
):
    os.environ.pop(_name, None)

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
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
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

@pytest.fixture(autouse=True)
def reset_scraper_process_state():
    """The scraper keeps process-wide memory (dedupe cache, Retry-After, circuit breaker, pacing floors); never let it leak between tests."""
    from app.scraper import polite_scraper
    from app.scraper.fetch_policy import retry_after_registry

    def _clear():
        polite_scraper.scrape_cache._memory_cache.clear()
        retry_after_registry._until.clear()
        cb = polite_scraper.circuit_breaker
        for d in (cb._states, cb._failure_counts, cb._cooldown_expiry, cb._cooldown_duration, cb._probe_started, cb._success_counts):
            d.clear()
        polite_scraper.rate_limiter._min_delay.clear()
        from app.scraper import cascade as cascade_module
        from app.scraper.session_manager import session_manager
        cascade_module._WALL_COOLDOWN.clear()   # browser-tier cool-down after a fully challenged store
        cascade_module._LAST_HTML.set("")
        cascade_module.LAST_SEEN_PAGE.set("")
        cascade_module.LAST_FAILURE_REASON.set("")
        for entry in session_manager._domain_strategies.values():
            entry.pop("walled_at", None)       # wall memory: a wall seen in one test must not skip the HTTP tiers in the next

    _clear()
    yield
    _clear()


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
