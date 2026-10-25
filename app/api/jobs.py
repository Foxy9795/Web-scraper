"""Background jobs (re-scrape all stores, discover more stores) that keep running when the page is closed. See services/scrape_jobs.py."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user_or_api_key
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.user import User
from app.services import scrape_jobs

router = APIRouter(tags=["jobs"])


class StartJobSchema(BaseModel):
    kind: Literal["rescrape", "discover"]


@router.post("/products/{product_id}/jobs", status_code=202)
@limiter.limit("20/minute")
async def start_product_job(
    request: Request,
    product_id: int,
    body: StartJobSchema,
    _user: User = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Starts the job (or returns the one already running for this product and kind) and answers at once; follow it with GET /jobs/{id}."""
    if (await db.execute(select(Product.id).where(Product.id == product_id))).scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return scrape_jobs.start_job(product_id, body.kind).to_dict()


@router.get("/products/{product_id}/jobs/active")
@limiter.limit("120/minute")
async def product_jobs(request: Request, product_id: int, _user: User = Depends(get_current_user_or_api_key)):
    """The jobs running for this product and the latest finished one of each kind, so a page opened later can pick the progress up."""
    running = [j.to_dict() for j in scrape_jobs.active_jobs_for(product_id)]
    latest = {}
    for kind in scrape_jobs.KINDS:
        job = scrape_jobs.latest_job_for(product_id, kind)
        if job and job.status != "running":
            latest[kind] = job.to_dict()
    return {"running": running, "latest": latest}


@router.get("/jobs/{job_id}")
@limiter.limit("240/minute")
async def get_job(request: Request, job_id: str, since: int = Query(0, ge=0), _user: User = Depends(get_current_user_or_api_key)):
    """The job's state and the events after `since` (pass the previous answer's `last_seq`)."""
    job = scrape_jobs.JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found (the backend may have restarted).")
    return job.to_dict(since=since)


@router.delete("/jobs/{job_id}")
@limiter.limit("30/minute")
async def cancel_job(request: Request, job_id: str, _user: User = Depends(get_current_user_or_api_key)):
    job = scrape_jobs.cancel_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()
