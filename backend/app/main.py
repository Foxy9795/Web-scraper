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


from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from app.core.rate_limit import limiter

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
                if cols and "discount_percent" not in cols:
                    cursor.execute("ALTER TABLE store_products ADD COLUMN discount_percent FLOAT;")
                if cols and "price_source" not in cols:
                    cursor.execute("ALTER TABLE store_products ADD COLUMN price_source VARCHAR(32);")
                if cols and "price_corroboration" not in cols:
                    cursor.execute("ALTER TABLE store_products ADD COLUMN price_corroboration VARCHAR(16);")
                if cols and "stock_status" not in cols:
                    cursor.execute("ALTER TABLE store_products ADD COLUMN stock_status VARCHAR(16);")
                from app.scraper.offer_details import OFFER_DETAIL_COLUMNS
                for _col, _type in OFFER_DETAIL_COLUMNS:
                    if cols and _col not in cols:
                        cursor.execute(f"ALTER TABLE store_products ADD COLUMN {_col} {_type};")
                cursor.execute("PRAGMA table_info(products);")
                prod_cols = {row[1] for row in cursor.fetchall()}
                if prod_cols and "images" not in prod_cols:
                    cursor.execute("ALTER TABLE products ADD COLUMN images TEXT;")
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
                if user_cols and "digest_frequency" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN digest_frequency VARCHAR(20) NOT NULL DEFAULT 'instant';")
                if user_cols and "api_key" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN api_key VARCHAR(128);")
                if user_cols and "api_key_created_at" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN api_key_created_at DATETIME;")
                if user_cols and "wishlist_share_token" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN wishlist_share_token VARCHAR(64);")
                if user_cols and "wishlist_is_shared" not in user_cols:
                    cursor.execute("ALTER TABLE users ADD COLUMN wishlist_is_shared BOOLEAN NOT NULL DEFAULT 0;")
                cursor.execute("PRAGMA table_info(product_groups);")
                group_cols = {row[1] for row in cursor.fetchall()}
                if group_cols and "user_id" not in group_cols:
                    cursor.execute("ALTER TABLE product_groups ADD COLUMN user_id INTEGER REFERENCES users(id);")
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS wishlists (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                        added_at DATETIME NOT NULL,
                        is_claimed BOOLEAN NOT NULL DEFAULT 0,
                        claimed_by_name VARCHAR(100),
                        claimed_at DATETIME,
                        CONSTRAINT uq_user_wishlist_product UNIQUE (user_id, product_id)
                    );
                """)
                cursor.execute("PRAGMA table_info(wishlists);")
                w_cols = {row[1] for row in cursor.fetchall()}
                if w_cols and "is_claimed" not in w_cols:
                    cursor.execute("ALTER TABLE wishlists ADD COLUMN is_claimed BOOLEAN NOT NULL DEFAULT 0;")
                if w_cols and "claimed_by_name" not in w_cols:
                    cursor.execute("ALTER TABLE wishlists ADD COLUMN claimed_by_name VARCHAR(100);")
                if w_cols and "claimed_at" not in w_cols:
                    cursor.execute("ALTER TABLE wishlists ADD COLUMN claimed_at DATETIME;")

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
    try:
        from app.scraper.browser_setup import log_startup_status
        log_startup_status()
    except Exception as e:
        logger.warning(f"Browser readiness check failed: {e}")
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION}...")
    settings.validate_security()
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
app.add_middleware(SlowAPIMiddleware)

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
