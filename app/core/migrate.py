"""Run the Alembic migrations (alembic upgrade head) from application code."""
import asyncio
import logging
from pathlib import Path
from typing import Optional

from alembic import command
from alembic.config import Config

logger = logging.getLogger("pricehound.migrate")
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _config(url: Optional[str]) -> Config:
    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    if url:
        cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def upgrade_to_head(url: Optional[str] = None) -> None:
    command.upgrade(_config(url), "head")


async def run_migrations(url: Optional[str] = None) -> None:
    """Alembic's env uses asyncio.run, so it must run in a worker thread when called from the running event loop. Errors propagate: a half-migrated schema must stop startup."""
    await asyncio.to_thread(upgrade_to_head, url)
    logger.info("Database migrations applied (alembic head).")
