"""
Live progress of one scrape, for the "Track a product" dialog.

A caller (the streaming endpoint) installs a callback in `SCRAPE_PROGRESS`; the scraper and the ingestion service call `report(stage, label)` at the
moment a step really starts. Nothing is reported for a step that does not run, so the dialog never shows work that is not happening. With no callback
installed (every other caller) `report` does nothing.
"""
from contextvars import ContextVar
from typing import Callable, Optional
import logging
logger = logging.getLogger(__name__)

SCRAPE_PROGRESS: ContextVar[Optional[Callable[[str, str], None]]] = ContextVar("scrape_progress", default=None)


def report(stage: str, label: str) -> None:
    callback = SCRAPE_PROGRESS.get()
    if callback is None:
        return
    try:
        callback(stage, label)
    except Exception:
        logger.debug("progress.report: ignored error", exc_info=True)   # progress is cosmetic: it must never break a scrape
