import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from sqlalchemy import select

from app.core.config import settings
from app.core.database import engine, async_session_factory
from app.models.base import Base
from app.models.store import Store
from app.models.enums import StoreStatus
from app.services.store_registry import CANONICAL_STORES
from app.api.router import api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("pricehound.main")


from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address, default_limits=["300/minute"])

async def init_database():
    """Initializes SQLite schema tables, applies column migrations, and seeds canonical stores."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        def _sync_sqlite_columns(sync_conn):
            cursor = sync_conn.connection.cursor()
            try:
                cursor.execute("PRAGMA table_info(store_products);")
                cols = {row[1] for row in cursor.fetchall()}
                if cols and "winning_selector" not in cols:
                    cursor.execute("ALTER TABLE store_products ADD COLUMN winning_selector VARCHAR(200);")
                if cols and "last_html_snapshot" not in cols:
                    cursor.execute("ALTER TABLE store_products ADD COLUMN last_html_snapshot VARCHAR(4000);")
                cursor.execute("PRAGMA table_info(price_alerts);")
                alert_cols = {row[1] for row in cursor.fetchall()}
                if alert_cols and "alert_type" not in alert_cols:
                    cursor.execute("ALTER TABLE price_alerts ADD COLUMN alert_type VARCHAR(32) NOT NULL DEFAULT 'TARGET_PRICE';")
                if alert_cols and "threshold_value" not in alert_cols:
                    cursor.execute("ALTER TABLE price_alerts ADD COLUMN threshold_value FLOAT;")
                cursor.execute("PRAGMA table_info(users);")
                user_cols = {row[1] for row in cursor.fetchall()}
                if user_cols and "notification_channel" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN notification_channel VARCHAR(50) DEFAULT 'email';")
                if user_cols and "telegram_chat_id" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN telegram_chat_id VARCHAR(100);")
                if user_cols and "webhook_url" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN webhook_url VARCHAR(500);")
                if user_cols and "preferred_currency" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN preferred_currency VARCHAR(10) NOT NULL DEFAULT 'USD';")
            except Exception as e:
                logger.debug(f"SQLite migration check error: {e}")
            finally:
                cursor.close()

        await conn.run_sync(_sync_sqlite_columns)
    logger.info("Database schema initialized.")

    # Seed canonical stores if table is empty
    async with async_session_factory() as session:
        stmt = select(Store)
        existing = (await session.execute(stmt)).scalars().all()
        if not existing:
            for s in CANONICAL_STORES:
                store_obj = Store(
                    name=s["name"],
                    domain=s["domain"],
                    slug=s["slug"],
                    country=s["country"],
                    tier=s["tier"],
                    status=StoreStatus.UNVERIFIED,
                    verified_product_count=0
                )
                session.add(store_obj)
            await session.commit()
            logger.info(f"Seeded {len(CANONICAL_STORES)} canonical stores into database.")


from app.services.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")
    await init_database()
    try:
        start_scheduler()
    except Exception as e:
        logger.warning(f"Scheduler startup deferred: {e}")
    yield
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

# High-Performance GZip Compression (Reduces wire payload by ~75%)
app.add_middleware(GZipMiddleware, minimum_size=500)

# CORS Middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API routes
app.include_router(api_router, prefix=settings.API_V1_PREFIX)



from app.scraper.polite_scraper import circuit_breaker
from app.services.scheduler import get_scheduler_status


@app.get("/health")
@app.get(f"{settings.API_V1_PREFIX}/health")
async def health_check():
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
