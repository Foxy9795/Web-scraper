"""Server-side headless confirmation of unconfirmed prices: one product page every INTERVAL_SECONDS.

A listing is unconfirmed when its price came from a search card or a third-party reader (UNVERIFIED_SOURCES in api/extension.py), or when its last server
attempt failed (scrape_error). Until now only the owner's browser extension confirmed them. This job reads one such page in ONE headless browser, through the
same extractor and trust gate the extension uses (ScraperCascade.extract_from_rendered_html), and stores it through
ProductIngestionService.persist_scraped. Nothing is invented: a page without a trusted price leaves the listing as it was.

Pacing: one listing per pass; never two listings of the same host within HOST_SPACING_SECONDS; a listing is attempted at most once per RETRY_SECONDS and
at most MAX_ATTEMPTS times in total while it keeps failing. A challenge page is never worked around: the listing is left for the owner's browser for
WALL_HOLD_SECONDS. The attempt times live in a JSON file in the data directory, written before each read, so a restart does not restart the spacing.
"""
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.store_product import StoreProduct
from app.scraper import browser_setup, browser_tools, memory_guard
from app.scraper.cascade import ScraperCascade, is_challenge_page
from app.scraper.fetch_policy import redirect_is_suspicious
from app.services.product_ingestion import ProductIngestionService

logger = logging.getLogger("pricehound.service.unconfirmed_verifier")

JOB_ID = "unconfirmed_verifier"
INTERVAL_SECONDS = 120
HOST_SPACING_SECONDS = 30 * 60
RETRY_SECONDS = 12 * 3600
MAX_FAILURES = 3              # the first read plus two retries
WALL_HOLD_SECONDS = 7 * 24 * 3600
STATE_FILE = "unconfirmed_verifier.json"
WALL_NOTE = "Left for the owner's browser: the store showed a challenge page to the headless read."

# Built-in browsers are driven by the cascade's own layer methods (which also own the browser setup checks).
_BUILTIN_READY = {"camoufox": "camoufox_ready", "playwright": "playwright_ready", "zendriver": "zendriver_ready"}
_BUILTIN_LAYER = {"camoufox": "_layer_4_camoufox", "playwright": "_layer_4_playwright", "zendriver": "_layer_4_zendriver"}


@dataclass(frozen=True)
class Candidate:
    listing_id: int
    url: str
    last_scraped_at: Optional[datetime]


@dataclass
class ReadOutcome:
    kind: str                  # "ok" | "wall" | "failed"
    data: Any = None
    layer: str = ""
    error: str = ""


def _state_path() -> str:
    return settings.data_file(STATE_FILE)


def _load() -> Dict[str, Any]:
    try:
        with open(_state_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            data.setdefault("listings", {})
            data.setdefault("hosts", {})
            return data
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        logger.warning("[Verifier] state file unreadable; starting the spacing again", exc_info=True)
    return {"listings": {}, "hosts": {}}


def _save(state: Dict[str, Any]) -> None:
    path = _state_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, path)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _parse(value: Optional[str]) -> Optional[datetime]:
    return _utc(datetime.fromisoformat(value)) if value else None


def host_of(url: str) -> str:
    return (urlparse(url).netloc or "").lower().removeprefix("www.")


def _held(rec: Optional[Dict[str, Any]], now: datetime) -> bool:
    """True while a listing is left for the owner's browser (a wall was met and the 7-day hold has not run out)."""
    until = _parse((rec or {}).get("until"))
    return rec is not None and rec.get("status") == "left_for_browser" and until is not None and until > now


def pick_due(candidates: List[Candidate], state: Dict[str, Any], now: datetime) -> Optional[Candidate]:
    """The one listing this pass may read: oldest reading first (never read first), out of its hold, not retried within RETRY_SECONDS,
    under MAX_FAILURES, and its host not touched within HOST_SPACING_SECONDS."""
    listings = state["listings"]
    hosts = state["hosts"]
    eligible = []
    for c in candidates:
        rec = listings.get(str(c.listing_id))
        if _held(rec, now):
            continue
        last_attempt = _parse((rec or {}).get("last_attempt"))
        if last_attempt and now - last_attempt < timedelta(seconds=RETRY_SECONDS):
            continue
        if int((rec or {}).get("failures", 0)) >= MAX_FAILURES:
            continue
        last_touch = _parse(hosts.get(host_of(c.url)))
        if last_touch and now - last_touch < timedelta(seconds=HOST_SPACING_SECONDS):
            continue
        eligible.append(c)
    if not eligible:
        return None
    return min(eligible, key=lambda c: (c.last_scraped_at is not None, c.last_scraped_at or datetime.min.replace(tzinfo=timezone.utc)))


def _browser_for(domain: str) -> Optional[str]:
    """The first headless tool that can run here (in the registry's order), or None."""
    for name in browser_tools.ordered(domain):
        if name in browser_tools.BUILTIN:
            if getattr(browser_setup, _BUILTIN_READY[name])():
                return name
            continue
        return name
    return None


async def _render(name: str, url: str) -> tuple:
    """(html, status) from one headless tool; nothing else is tried for this listing."""
    if name in browser_tools.BUILTIN:
        html = await getattr(ScraperCascade(), _BUILTIN_LAYER[name])(url, None)
        return html or "", 200
    res = await browser_tools.fetch(name, url, None, is_challenge_page, timeout=settings.BROWSER_TOOL_TIMEOUT)
    if res.final_url and redirect_is_suspicious(url, res.final_url):
        return "", 0
    return res.html or "", getattr(res, "status", 200)


async def _read(url: str, name: str) -> ReadOutcome:
    try:
        html, status = await _render(name, url)
    except Exception as e:  # noqa: BLE001 - a browser that cannot start is a failed attempt, not a crash of the job
        logger.info("[Verifier] %s could not load %s: %s", name, url[:120], type(e).__name__)
        return ReadOutcome("failed", error=f"{name} could not load the page ({type(e).__name__})")
    if not html:
        return ReadOutcome("failed", error=f"{name} returned no page (status {status})")
    if is_challenge_page(html, status):
        return ReadOutcome("wall")
    if status >= 400:
        return ReadOutcome("failed", error=f"the page answered with status {status}")
    try:
        data, tag = ScraperCascade().extract_from_rendered_html(html, url)
    except Exception as e:  # noqa: BLE001
        logger.warning("[Verifier] extraction failed for %s", url[:120], exc_info=True)
        return ReadOutcome("failed", error=f"extraction failed ({type(e).__name__})")
    if data is None:
        return ReadOutcome("failed", error=f"no trusted price on the page ({tag})")
    return ReadOutcome("ok", data=data, layer=f"VERIFIER_{name.upper()}")


async def _candidates(db: AsyncSession) -> List[Candidate]:
    from app.api.extension import UNVERIFIED_SOURCES     # imported here: the extension router imports this module for its status endpoint
    rows = (await db.execute(
        select(StoreProduct.id, StoreProduct.url, StoreProduct.last_scraped_at)
        .where(or_(StoreProduct.price_source.in_(UNVERIFIED_SOURCES), StoreProduct.scrape_error.is_not(None)))
    )).all()
    return [Candidate(r.id, r.url, _utc(r.last_scraped_at) if r.last_scraped_at else None) for r in rows]


async def run_once(db: AsyncSession, now: Optional[datetime] = None) -> str:
    """One pass. Returns what happened: 'skipped:<reason>', 'none_due', 'confirmed', 'left_for_browser', 'failed' or 'gone'."""
    now = now or datetime.now(timezone.utc)
    if not (settings.ENABLE_BROWSER_FALLBACK and settings.ENABLE_BROWSER_TOOLS):
        return "skipped:browser_tier_off"
    if memory_guard.low_memory():
        return "skipped:low_memory"
    if memory_guard.cpu_busy():
        return "skipped:cpu_busy"
    candidates = await _candidates(db)
    state = _load()
    pick = pick_due(candidates, state, now)
    if pick is None:
        return "none_due"
    domain = host_of(pick.url)
    name = _browser_for(domain)
    if name is None:
        return "skipped:no_browser"

    rec = state["listings"].setdefault(str(pick.listing_id), {"attempts": 0, "failures": 0})
    rec["attempts"] = int(rec.get("attempts", 0)) + 1
    rec["last_attempt"] = now.isoformat()
    state["hosts"][domain] = now.isoformat()
    _save(state)            # before the read: a restart or a crash must not restart the spacing

    outcome = await _read(pick.url, name)
    listing = await db.get(StoreProduct, pick.listing_id)
    if listing is None:
        rec["status"] = "gone"
        _save(state)
        return "gone"

    if outcome.kind == "ok":
        try:
            await ProductIngestionService.persist_scraped(db, pick.url, domain, outcome.data, outcome.layer)
        except ValueError as e:
            await db.rollback()
            outcome = ReadOutcome("failed", error=str(e))
        await db.refresh(listing)
        if outcome.kind == "ok":
            if listing.price_source in ("SEARCH_CARD", "THIRD_PARTY_READER") or listing.scrape_error:
                outcome = ReadOutcome("failed", error="the trust gate held the reading (not stored as confirmed)")
            else:
                rec.update(status="confirmed", failures=0, error=None)
                rec.pop("until", None)
                _save(state)
                logger.info("[Verifier] confirmed listing %s from %s", pick.listing_id, domain)
                return "confirmed"

    if outcome.kind == "wall":
        listing.scrape_error = WALL_NOTE
        await db.commit()
        rec.update(status="left_for_browser", error=WALL_NOTE, until=(now + timedelta(seconds=WALL_HOLD_SECONDS)).isoformat())
        _save(state)
        logger.info("[Verifier] %s met a challenge page; left for the owner's browser for 7 days", domain)
        return "left_for_browser"

    listing.scrape_error = outcome.error[:500]
    await db.commit()
    rec.update(status="failed", error=outcome.error[:500], failures=int(rec.get("failures", 0)) + 1)
    rec.pop("until", None)
    _save(state)
    logger.info("[Verifier] %s not confirmed: %s", domain, outcome.error[:120])
    return "failed"


async def tick() -> str:
    """Scheduler entry point: one pass in its own session. Never raises into the scheduler."""
    from app.core.database import AsyncSessionLocal
    try:
        async with AsyncSessionLocal() as db:
            return await run_once(db)
    except Exception:  # noqa: BLE001
        logger.exception("[Verifier] pass failed")
        return "error"


def next_run_at() -> Optional[datetime]:
    from app.services import scheduler
    sched = getattr(scheduler, "_scheduler", None)
    if sched is None or not sched.running:
        return None
    job = sched.get_job(JOB_ID)
    return job.next_run_time if job else None


async def status(db: AsyncSession, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Read-only counts for GET /extension/verifier-status.
    waiting: unconfirmed listings the job has not yet put on hold. tried: listings this job has attempted. confirmed: listings it confirmed.
    left_for_browser: unconfirmed listings on a 7-day hold after a challenge page."""
    now = now or datetime.now(timezone.utc)
    candidates = await _candidates(db)
    state = _load()
    listings = state["listings"]
    held = sum(1 for c in candidates if _held(listings.get(str(c.listing_id)), now))
    return {
        "waiting": len(candidates) - held,
        "tried": sum(1 for r in listings.values() if int(r.get("attempts", 0)) > 0),
        "confirmed": sum(1 for r in listings.values() if r.get("status") == "confirmed"),
        "left_for_browser": held,
        "next_run_at": next_run_at(),
    }
