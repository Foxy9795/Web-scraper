"""A counter that goes up every time a commit changes a price, a listing, a product or a stock reading, whoever made it (the scheduler, the browser extension,
a re-scrape, the dashboard). The dashboard asks `GET /api/v1/changes` every few seconds and re-reads its data when the number moved, so what the extension or
the scheduler saved shows up on an open page without a reload. No data travels through it: only a number."""
from __future__ import annotations

import logging
import time

from sqlalchemy import event
from sqlalchemy.orm import Session

logger = logging.getLogger("pricehound.change_feed")
_state = {"version": 0, "at": 0.0, "installed": False}
_WATCHED = ("StoreProduct", "PriceHistory", "Product", "StockEvent", "PriceAlert")


def version() -> dict:
    return {"version": _state["version"], "changed_at": _state["at"]}


def bump() -> None:
    _state["version"] += 1
    _state["at"] = time.time()


def install() -> None:
    """Listens to every SQLAlchemy session: a flush that touched a watched table marks the session, and its commit raises the counter."""
    if _state["installed"]:
        return
    _state["installed"] = True

    @event.listens_for(Session, "after_flush")
    def _after_flush(session, _ctx):      # noqa: ANN001
        for group in (session.new, session.dirty, session.deleted):
            if any(type(obj).__name__ in _WATCHED for obj in group):
                session.info["ph_changed"] = True
                return

    @event.listens_for(Session, "after_commit")
    def _after_commit(session):      # noqa: ANN001
        if session.info.pop("ph_changed", False):
            bump()

    @event.listens_for(Session, "after_rollback")
    def _after_rollback(session):      # noqa: ANN001
        session.info.pop("ph_changed", None)
