"""Background jobs for one product: "re-scrape all stores" and "discover more stores".

A job runs in its own asyncio task with its own database session, so leaving the page (or closing the tab) does not stop it. It records an ordered list of
events as real steps happen (a source was searched, a store was found, a store was re-read); the dashboard polls `events_since` and shows them, and on
coming back to the page it asks for the product's active job and picks the progress up where it is.

Jobs are held in memory (the last MAX_JOBS): a restart of the backend ends them, and the dashboard then simply shows no active job.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger("pricehound.jobs")

KINDS = ("rescrape", "discover")
MAX_JOBS = 60
MAX_EVENTS = 1500   # one progress event per registered store (about 830) plus the matches must all stay available to a page that re-attaches


class Job:
    def __init__(self, product_id: int, kind: str):
        self.id = uuid.uuid4().hex[:12]
        self.product_id = product_id
        self.kind = kind
        self.status = "running"          # running | done | failed | cancelled
        self.started_at = datetime.now(timezone.utc)
        self.finished_at: Optional[datetime] = None
        self.events: List[Dict[str, Any]] = []
        self.result: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.task: Optional["asyncio.Task"] = None
        self._seq = 0

    def emit(self, event: Dict[str, Any]) -> None:
        self._seq += 1
        event = dict(event)
        event["seq"] = self._seq
        event["at"] = datetime.now(timezone.utc).isoformat()
        self.events.append(event)
        if len(self.events) > MAX_EVENTS:
            del self.events[: len(self.events) - MAX_EVENTS]

    def to_dict(self, since: int = 0) -> Dict[str, Any]:
        return {
            "id": self.id, "product_id": self.product_id, "kind": self.kind, "status": self.status,
            "started_at": self.started_at.isoformat(), "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "events": [e for e in self.events if e["seq"] > since], "last_seq": self._seq,
            "result": self.result, "error": self.error,
        }


JOBS: Dict[str, Job] = {}


def _active(product_id: int, kind: str) -> Optional[Job]:
    return next((j for j in JOBS.values() if j.product_id == product_id and j.kind == kind and j.status == "running"), None)


def active_jobs_for(product_id: int) -> List[Job]:
    return [j for j in JOBS.values() if j.product_id == product_id and j.status == "running"]


def latest_job_for(product_id: int, kind: Optional[str] = None) -> Optional[Job]:
    jobs = [j for j in JOBS.values() if j.product_id == product_id and (kind is None or j.kind == kind)]
    return max(jobs, key=lambda j: j.started_at) if jobs else None


def _trim() -> None:
    finished = sorted((j for j in JOBS.values() if j.status != "running"), key=lambda j: j.started_at)
    while len(JOBS) > MAX_JOBS and finished:
        JOBS.pop(finished.pop(0).id, None)


async def _run(job: Job) -> None:
    from app.core.database import async_session_factory
    try:
        async with async_session_factory() as db:
            if job.kind == "rescrape":
                from app.services.rescrape import rescrape_product
                job.result = await rescrape_product(db, job.product_id, on_event=job.emit)
                if job.result is None:
                    job.status, job.error = "failed", "Product not found."
                    return
            else:
                from app.services.cross_store_discovery import auto_discover_competitors_for_product
                job.result = await auto_discover_competitors_for_product(db, job.product_id, on_event=job.emit)
        job.status = "done"
    except asyncio.CancelledError:
        job.status = "cancelled"
        raise
    except Exception as exc:
        logger.exception("Job %s (%s, product %s) failed", job.id, job.kind, job.product_id)
        job.status, job.error = "failed", (str(exc) or type(exc).__name__)[:300]
    finally:
        job.finished_at = datetime.now(timezone.utc)
        job.emit({"type": "finished", "status": job.status})
        try:
            from app.api.products import invalidate_products_cache
            invalidate_products_cache()
        except Exception:
            logger.debug("could not clear the product cache after a job", exc_info=True)


def start_job(product_id: int, kind: str) -> Job:
    """Starts the job, or returns the one already running for this product and kind (pressing the button twice must not scan twice)."""
    if kind not in KINDS:
        raise ValueError(f"Unknown job kind: {kind}")
    existing = _active(product_id, kind)
    if existing:
        return existing
    from app.api.integrations import _spawn_background
    job = Job(product_id, kind)
    JOBS[job.id] = job
    job.emit({"type": "started", "kind": kind})
    job.task = _spawn_background(_run(job))
    _trim()
    return job


def cancel_job(job_id: str) -> Optional[Job]:
    job = JOBS.get(job_id)
    if job and job.status == "running" and job.task is not None:
        job.task.cancel()
    if job and job.kind == "discover":
        try:
            from app.services.cross_store_discovery import cancel_background
            cancel_background(job.product_id)      # the page checks started by this search run as separate tasks: they stop with it
        except Exception:
            logger.debug("could not stop the background checks", exc_info=True)
    return job
