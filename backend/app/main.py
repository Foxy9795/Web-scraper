import asyncio
import sys

from pathlib import Path



# Ensure scraper root and backend directories are always in sys.path

_MAIN_FILE = Path(__file__).resolve()

_APP_DIR = _MAIN_FILE.parent

_BACKEND_DIR = _APP_DIR.parent

_SCRAPER_ROOT = _BACKEND_DIR.parent



for _p in (str(_SCRAPER_ROOT), str(_BACKEND_DIR)):

    if _p not in sys.path:

        sys.path.insert(0, _p)



import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from starlette.middleware.gzip import GZipMiddleware

from sqlalchemy import select



from app.core.config import settings

from app.core.database import engine, async_session_factory

from app.core.migrate import run_migrations

from app.models.store import Store

from app.models.enums import StoreStatus

from app.services.store_registry import CANONICAL_STORES

from app.api.router import api_router



def _log_handlers():
    """Console plus a size-capped rotating file in the data directory (10 MB x 5): logs no longer grow without limit."""
    import os
    handlers = [logging.StreamHandler()]
    try:
        from logging.handlers import RotatingFileHandler
        log_path = settings.data_path("logs", "pricehound.log")
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        handlers.append(RotatingFileHandler(log_path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"))
    except Exception:
        pass      # a read-only data directory must never stop the server from starting
    return handlers


logging.basicConfig(

    level=logging.INFO,

    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",

    handlers=_log_handlers(),

)

logger = logging.getLogger("pricehound.main")

from app.services import change_feed
change_feed.install()      # the dashboard hears about every saved change, whoever made it





from slowapi import _rate_limit_exceeded_handler

from slowapi.errors import RateLimitExceeded

from slowapi.middleware import SlowAPIMiddleware

from app.core.rate_limit import limiter



async def init_database():

    """Applies the schema migrations and seeds canonical stores."""

    # Schema = Alembic migrations (backend/migrations): creates missing tables, then adds any column an older database lacks.

    # A failure here stops startup on purpose: the old inline ALTER block swallowed errors, leaving a half-migrated schema.

    await run_migrations(engine.url.render_as_string(hide_password=False))   # the engine the app really uses (tests swap it)

    logger.info("Database schema initialized.")



    # Reconcile the catalog on every startup. Older databases were seeded with
    # only the first 850 stores, so an empty-table-only check left newer
    # registry entries invisible in the Store Directory.

    async with async_session_factory() as session:

        existing = (await session.execute(select(Store))).scalars().all()
        existing_domains = {
            str(store.domain or "").strip().lower().removeprefix("www.")
            for store in existing
        }
        used_names = {store.name for store in existing}
        added = 0

        for store_meta in CANONICAL_STORES:
            domain = str(store_meta.get("domain") or "").strip().lower().removeprefix("www.")
            if not domain or domain in existing_domains:
                continue

            # `stores.name` is unique and the registry has a few duplicate
            # display names. Keep the domain suffix only when necessary.
            base_name = store_meta.get("name") or domain
            store_name = base_name if base_name not in used_names else f"{base_name} ({domain})"
            used_names.add(store_name)
            session.add(Store(
                name=store_name,
                domain=domain,
                slug=store_meta.get("slug") or domain.replace(".", "-"),
                country=store_meta["country"],
                tier=store_meta["tier"],
                status=StoreStatus.UNVERIFIED,
                verified_product_count=0,
            ))
            existing_domains.add(domain)
            added += 1

        if added:
            await session.commit()
            logger.info("Added %s missing catalog stores; directory now tracks the full registry.", added)





from app.services.scheduler import start_scheduler, stop_scheduler



_STARTUP_TASKS: set = set()


def _spawn_startup_task(coro) -> None:
    """Fire-and-forget start-up work (asyncio keeps only a weak reference to a task, so it is held here until done)."""
    task = asyncio.ensure_future(coro)
    _STARTUP_TASKS.add(task)
    task.add_done_callback(_STARTUP_TASKS.discard)






@asynccontextmanager

async def lifespan(app: FastAPI):

    try:

        from app.scraper.browser_setup import log_startup_status

        # The browser check runs `playwright install --dry-run` (up to 60 s): after /health answers, never before.
        _spawn_startup_task(asyncio.to_thread(log_startup_status))

    except Exception as e:

        logger.warning(f"Browser readiness check failed: {e}")

    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")

    settings.validate_security()

    await init_database()

    try:
        from app.services.search_archive import recover_partials
        recovered = recover_partials()      # a search that was running when the server stopped is saved with what it had found
        if recovered:
            logger.info("Recovered %d interrupted store search(es) from their checkpoints", recovered)
    except Exception as e:
        logger.warning(f"Search recovery failed: {e}")

    try:
        from app.services.product_archive import install as install_product_archive
        install_product_archive()   # permanent per-product data tree under DATA_DIR/products (listeners; DB stays the source of truth)
    except Exception as e:
        logger.warning(f"Product archive not installed: {e}")

    try:

        from app.services.currency import refresh_exchange_rates

        _spawn_startup_task(refresh_exchange_rates())      # a slow or blocked network must not hold /health back; the 6-hourly job and the saved rates cover the gap

    except Exception as e:

        logger.warning(f"FX startup refresh failed: {e}")

    try:

        start_scheduler()

    except Exception as e:

        logger.warning(f"Scheduler startup deferred: {e}")

    watchdog_task = None
    try:
        from app.services import loop_watchdog
        watchdog_task = loop_watchdog.start()      # logs the code that blocks the event loop for more than 0.8 s
    except Exception as e:
        logger.warning(f"Loop watchdog not started: {e}")

    runtime_task = None
    try:
        from app.services import app_runtime
        runtime_task = app_runtime.start()      # ends the servers when the last dashboard tab is closed (launcher-started copies only)
    except Exception as e:
        logger.warning(f"App runtime watch not started: {e}")

    warm_task = None
    try:
        import asyncio as _asyncio
        from app.services.image_warmup import warm_once

        async def _warm_images():
            await _asyncio.sleep(20)
            while True:
                try:
                    await warm_once()
                except Exception:
                    logger.debug("image warm-up failed", exc_info=True)
                await _asyncio.sleep(3 * 3600)

        warm_task = _asyncio.ensure_future(_warm_images())      # kept in this variable: asyncio only holds a weak reference
    except Exception as e:
        logger.warning(f"Image warm-up not started: {e}")

    yield

    if warm_task is not None:
        warm_task.cancel()
    if runtime_task is not None:
        runtime_task.cancel()
    if watchdog_task is not None:
        watchdog_task.cancel()

    logger.info(f"Shutting down {settings.PROJECT_NAME}...")

    stop_scheduler()

    await engine.dispose()





app = FastAPI(

    title=settings.PROJECT_NAME,

    version=settings.VERSION,

    lifespan=lifespan

)



# SlowAPI Rate Limiter

app.state.limiter = limiter

app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(SlowAPIMiddleware)



# High-Performance GZip Compression (Reduces wire payload by ~75%)

app.add_middleware(GZipMiddleware, minimum_size=500)



# Host header guard: a website that points its own domain at 127.0.0.1 (DNS rebinding) reaches this server with ITS name in the Host header; only loopback names are answered.
from starlette.middleware.trustedhost import TrustedHostMiddleware

_ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]", "::1"] + ([] if settings.ENVIRONMENT == "production" else ["testserver", "test"]) + [h.strip() for h in (settings.ALLOWED_HOSTS_EXTRA or "").split(",") if h.strip()]

# CORS Middleware configuration

app.add_middleware(

    CORSMiddleware,

    allow_origins=settings.ALLOWED_ORIGINS,      # only the dashboard's own addresses (config.ALLOWED_ORIGINS): a regex for "any http(s) origin" let every website the owner visited read and write local data

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],

)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=_ALLOWED_HOSTS)


@app.middleware("http")
async def reject_cross_site_writes(request, call_next):
    """A page on another website can make the browser send a "simple" POST (a form, text/plain) to this local API, which would then answer as the local user. Browsers always attach
    `Origin` to such a request, so a state-changing request whose Origin is neither the dashboard (config.ALLOWED_ORIGINS) nor a browser extension is refused. Requests with NO Origin
    (scripts, the dashboard's own server-side calls, curl, tests) are not browser cross-site requests and pass."""
    from fastapi.responses import JSONResponse
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin not in settings.ALLOWED_ORIGINS and not origin.startswith(("chrome-extension://", "moz-extension://", "edge-extension://")):
            return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
    return await call_next(request)




# Mount API routes

app.include_router(api_router, prefix=settings.API_V1_PREFIX)







from app.scraper.polite_scraper import circuit_breaker

from app.services.scheduler import get_scheduler_status





@app.get("/health")

@app.get(f"{settings.API_V1_PREFIX}/health")

async def health_check():

    if settings.is_production:

        # Liveness only: scraper/scheduler internals are not for anonymous callers (see /audit/* for admins).

        return {"status": "healthy", "version": settings.VERSION}

    cb_metrics = circuit_breaker.get_metrics()

    sched_status = get_scheduler_status()

    return {

        "status": "healthy",

        "project": settings.PROJECT_NAME,

        "version": settings.VERSION,

        "environment": settings.ENVIRONMENT,

        "scheduler": sched_status,

        "circuit_breaker": cb_metrics,

        "database": "sqlite_wal_active"

    }

