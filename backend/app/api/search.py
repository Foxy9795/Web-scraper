from typing import Dict, List, Optional
from datetime import datetime, timezone
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.auth import get_current_user, get_current_user_id
from app.core.rate_limit import limiter
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.user import User
from app.services.deal_metrics import compute_listing_deal_metrics
from app.services.currency import convert_currency, format_price
import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/search", tags=["search"])


class ProductSummaryOut(BaseModel):
    id: int
    canonical_name: str
    category: Optional[str] = None
    brand: Optional[str] = None
    image_url: Optional[str] = None
    created_at: Optional[datetime] = None
    stores_count: int = 0
    best_price: Optional[float] = None
    currency: str = "USD"
    formatted_best_price: Optional[str] = None
    converted_best_price: Optional[float] = None
    converted_formatted: Optional[str] = None
    preferred_currency: str = "USD"
    deal_rating: Optional[str] = None
    discount_percent: float = 0.0
    is_all_time_low: bool = False


async def _get_user_preferred_currency(user_id: Optional[int], db: AsyncSession) -> str:
    if user_id:
        try:
            u = await db.get(User, user_id)
            if u and getattr(u, "preferred_currency", None):
                return u.preferred_currency
        except Exception:
            logger.debug("search._get_user_preferred_currency: ignored error", exc_info=True)
    return "USD"


@router.get("", response_model=List[ProductSummaryOut])
@limiter.limit("60/minute")
async def search_products(
    request: Request,
    q: str = Query("", description="Search query keywords"),
    category: Optional[str] = Query(None, description="Category filter"),
    min_price: Optional[float] = Query(None, description="Minimum price filter"),
    max_price: Optional[float] = Query(None, description="Maximum price filter"),
    in_stock_only: Optional[bool] = Query(False, description="Filter for in-stock products only"),
    sort: Optional[str] = Query("newest", description="Sort by: newest, price_asc, price_desc, discount"),
    db: AsyncSession = Depends(get_db),
    user_id: Optional[int] = Depends(get_current_user_id)
):
    """
    Search catalog with multi-field filtering, rate limiting, and currency normalization.
    """
    pref_curr = await _get_user_preferred_currency(user_id, db)

    stmt = select(Product).options(
        selectinload(Product.listings).selectinload(StoreProduct.price_histories)
    )

    if q and q.strip():
        search_term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Product.title.ilike(search_term),
                Product.category.ilike(search_term),
                Product.brand.ilike(search_term),
                Product.gtin.ilike(search_term)
            )
        )

    if category and category.strip() and category.lower() != "all":
        stmt = stmt.where(Product.category.ilike(f"%{category.strip()}%"))

    products = (await db.execute(stmt)).scalars().all()
    results: List[ProductSummaryOut] = []

    for p in products:
        all_listings = p.listings or []
        if in_stock_only:
            all_listings = [l for l in all_listings if l.in_stock]

        priced = [l for l in all_listings if l.current_price and l.current_price > 0]
        if not priced:
            continue

        # "Best price" = the cheapest listing AFTER converting to one currency (INR 4,999 is not cheaper than USD 60), preferring new
        # condition, and reported in that listing's own currency (the old code took min() of raw numbers and labelled it with listing #1's currency).
        pool = [l for l in priced if (l.condition or "new") == "new"] or priced
        # A listing whose currency has no exchange rate cannot be ranked against the others (an unknown code used to count as 1.0 USD).
        ranked = [(usd, l) for l in pool for usd in [convert_currency(l.current_price, l.currency or "USD", "USD")] if usd is not None]
        if ranked:
            best_price_usd, best_listing = min(ranked, key=lambda t: t[0])
        else:
            # Nothing converts: the cheapest of the listings quoted in the first listing's currency, by their own prices, with no USD figure.
            first_curr = pool[0].currency or "USD"
            best_listing = min((l for l in pool if (l.currency or "USD") == first_curr), key=lambda l: l.current_price)
            best_price_usd = None
        best_price = best_listing.current_price
        base_curr = best_listing.currency or "USD"

        # Apply price filters (converted to USD for fair comparison); a price that cannot be converted cannot be shown to satisfy a USD filter
        if (min_price is not None or max_price is not None) and best_price_usd is None:
            continue
        if min_price is not None and best_price_usd < min_price:
            continue
        if max_price is not None and best_price_usd > max_price:
            continue

        all_histories = []
        for l in p.listings or []:
            if (l.currency or "USD") == base_curr:        # histories of other currencies would mix INR and USD in one low/high
                all_histories.extend(l.price_histories or [])

        metrics = compute_listing_deal_metrics(
            current_price=best_price,
            original_price=None,
            currency=base_curr,
            price_histories=all_histories
        )

        conv_best = convert_currency(best_price, base_curr, pref_curr)

        results.append(ProductSummaryOut(
            id=p.id,
            canonical_name=p.title,
            category=p.category,
            brand=p.brand,
            image_url=p.image_url,
            created_at=p.created_at,
            stores_count=len(p.listings or []),
            best_price=best_price,
            currency=base_curr,
            formatted_best_price=format_price(best_price, base_curr),
            converted_best_price=conv_best,
            # no exchange rate to the preferred currency: the text shows the listing's own price in its own currency (it carries its symbol)
            converted_formatted=format_price(conv_best, pref_curr) if conv_best is not None else format_price(best_price, base_curr),
            preferred_currency=pref_curr,
            deal_rating=metrics["deal_rating"],
            discount_percent=metrics["discount_percent"],
            is_all_time_low=metrics["is_all_time_low"]
        ))

    # Apply sorting
    if sort == "price_asc":
        results.sort(key=lambda x: (x.converted_best_price or float("inf")))
    elif sort == "price_desc":
        results.sort(key=lambda x: (x.converted_best_price or 0.0), reverse=True)
    elif sort == "discount":
        results.sort(key=lambda x: x.discount_percent, reverse=True)
    else:  # newest
        results.sort(key=lambda x: x.created_at or datetime.min, reverse=True)

    return results



# ── live search across every registered store ────────────────────────────────────────────────────────────────────────────────────────────────
SEARCH_STORE_SECONDS = 60.0          # each store gets one minute; there is no limit on the whole search
# Gentle on the person's address (repeated searches are how an address gets blocked): few stores at once, one store started every 0.5 s (about 7 minutes for 850 stores),
# one search at a time, a pause between searches, and the same words are not asked again for a while (the saved result is shown instead).
SEARCH_CONCURRENCY = 4
SEARCH_START_GAP_SECONDS = 0.5
MIN_SECONDS_BETWEEN_SEARCHES = 600.0
REUSE_SAME_QUERY_HOURS = 6.0
_LIVE: Dict[str, "_LiveSearch"] = {}


class _LiveSearch:
    """A search that runs on the server by itself: leaving the page (or the whole site) does not stop it; the page polls it for what has arrived."""

    def __init__(self, run, total: int):
        self.run = run
        self.total = total
        self.done = 0
        self.status = "running"
        self.task = None
        self.finished_at = 0.0


def _parse_utc(text):
    try:
        return datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _on_site(url: str, domain: str) -> bool:
    from urllib.parse import urlparse
    try:
        p = urlparse(url)
    except ValueError:
        return False
    host = (p.netloc or "").lower().removeprefix("www.")
    dom = domain.lower().removeprefix("www.")
    return p.scheme in ("http", "https") and (host == dom or host.endswith("." + dom))


def _drop_old_live() -> None:
    import time
    for sid in [k for k, v in _LIVE.items() if v.status != "running" and time.monotonic() - v.finished_at > 900]:
        _LIVE.pop(sid, None)       # the finished search stays readable from the saved searches


@router.post("/live/start")
@limiter.limit("12/minute")
async def start_live_search(
    request: Request,
    q: str = Query(..., min_length=2, max_length=80, description="What to look for, e.g. 'rtx 5060'"),
    _user: User = Depends(get_current_user),
):
    """
    Starts a search across the registry's own store search boxes and returns its `search_id` at once. The search runs on the server (each store gets 60 seconds, no limit on the whole)
    and keeps running if the page is closed; read it with `GET /search/live/{id}?since=N`, end it with `POST /search/live/{id}/stop`. Every product is labelled and the whole search
    is saved (services/search_archive.py) so it can be reopened later without asking any store again. Prices are what the store's search showed (never verified readings).
    """
    import asyncio
    import re
    import time
    from app.api.stores import store_region
    from app.services.search_archive import SearchRun, list_runs, mark_running, read_running
    from app.services.search_filters import accessory_kind, canonical_url, title_key
    from app.services.store_country import store_country_code
    from app.services.store_registry import CANONICAL_STORES
    from app.scraper.search_scrapers import search_platform_stores_live

    _drop_old_live()
    query = re.sub(r"\s+", " ", q).strip()
    if len(query) < 2 or not re.search(r"\w", query):
        raise HTTPException(status_code=400, detail="Type at least two characters, with a letter or a number in them.")

    if any(v.status == "running" for v in _LIVE.values()):
        raise HTTPException(status_code=429, detail="A search is already running. One at a time keeps your address from being blocked; wait for it to finish or stop it.")
    now_utc = datetime.now(timezone.utc)
    recent = list_runs(50)
    for row in recent:
        started = _parse_utc(row.get("started_at"))
        if started is None or row.get("status") != "complete":
            continue                      # only a finished search is shown again; a stopped or failed one may be asked again
        age_h = (now_utc - started).total_seconds() / 3600
        if " ".join(str(row.get("query", "")).lower().split()) == query.lower() and age_h < REUSE_SAME_QUERY_HOURS and row.get("products", 0) > 0 and row.get("search_logic", 1) >= 2:
            return {"search_id": row["search_id"], "query": row.get("query"), "reused": True, "started_at": row.get("started_at"), "stores_asked": row.get("stores_asked", 0)}
    running_marker = read_running()
    last_started = [_parse_utc(recent[0].get("started_at"))] if recent else []
    if running_marker and not any(v.status == "running" for v in _LIVE.values()):
        last_started.append(_parse_utc(running_marker.get("started_at")))      # a search that was running when the server restarted still counts
    last_started = [t for t in last_started if t is not None]
    if last_started:
        last = max(last_started)
        wait = MIN_SECONDS_BETWEEN_SEARCHES - (now_utc - last).total_seconds()
        if wait > 0:
            raise HTTPException(status_code=429, detail=f"The stores were asked {int((now_utc - last).total_seconds() // 60)} minutes ago. To keep your address from being blocked, the next new search can start in {int(wait // 60) + 1} minutes.", headers={"Retry-After": str(int(wait))})
    names, meta = {}, {}
    domains: List[str] = []
    for st in CANONICAL_STORES:
        dom = (st.get("domain") or "").lower().strip()
        if not dom or dom in names:
            continue
        names[dom] = st.get("name") or dom
        _c = st.get("country")
        meta[dom] = str(getattr(_c, "value", _c) or "")
        domains.append(dom)           # every registered store is asked

    run = SearchRun(query, "all_stores", len(names), len(domains))
    live = _LiveSearch(run, len(domains))
    _LIVE[run.search_id] = live
    mark_running(run.search_id, run.header("running")["started_at"], query)
    seen_urls: set = set()

    tokens = re.findall(r"\w+", query.casefold())
    need = len(tokens) if len(tokens) <= 2 else -(-len(tokens) * 2 // 3)

    def matches_query(title: str) -> bool:
        low = title.casefold()
        # short words must be whole words ("5" is not "15", "c" is not "case"); longer ones may sit inside a model name ("rtx5060")
        return sum(1 for t in tokens if (t in low if len(t) >= 4 else re.search(rf"(?<!\w){re.escape(t)}(?!\w)", low))) >= max(1, need)   # a store's own search also returns loosely related items: keep the ones that name what was asked for

    def on_hits(domain: str, hits: list) -> None:
        fresh = []
        for h in hits:
            url = h.get("url")
            if not url or not h.get("title") or not matches_query(str(h.get("title"))) or not _on_site(str(url), domain):
                continue                  # an address that leaves the store's own site is not one of its products
            keys = (canonical_url(str(url)),) + ((title_key(domain, str(h.get("title")), h.get("price"), h.get("currency")),) if h.get("price") else ())      # a price-less result is never merged on its title alone
            if any(k in seen_urls for k in keys):
                continue                      # the same product again (another spelling of its address, or the same title and price at the same store)
            seen_urls.update(keys)
            word = accessory_kind(str(h.get("title")), query)
            h["kind"], h["kind_reason"] = ("accessory", word) if word else ("product", None)
            fresh.append(h)
        if fresh:
            region = store_region(domain, meta.get(domain, ""), names.get(domain, domain))
            country = store_country_code(domain, meta.get(domain, ""))
            run.add(domain, fresh[0].get("store_name") or names.get(domain, domain), region, country, fresh)

    def on_progress(ev: dict) -> None:
        if ev.get("type") == "stores_progress":
            run.stores_answered = live.done = int(ev.get("done") or 0)

    async def work() -> None:
        status = "complete"
        try:
            await search_platform_stores_live(query, domains, concurrency=SEARCH_CONCURRENCY, on_progress=on_progress, deadline=6 * 3600.0, on_hits=on_hits, store_budget=SEARCH_STORE_SECONDS, start_gap=SEARCH_START_GAP_SECONDS,
                                              generic_hits=24, page_sink=run.save_page, on_store=lambda d, o: run.add_store(o), render=True)
        except asyncio.CancelledError:
            status = "stopped"
        except Exception:
            logger.exception("[live search] failed")
            status = "failed"
        finally:
            run.finish(status)
            live.status = status
            live.finished_at = time.monotonic()

    live.task = asyncio.ensure_future(work())      # held by _LIVE, so it is not collected while it runs
    return {"search_id": run.search_id, "query": query, "stores_asked": len(domains), "registered": len(names)}


@router.get("/live/{search_id}")
@limiter.limit("240/minute")
async def read_live_search(request: Request, search_id: str, since: int = Query(0, ge=0), _user: User = Depends(get_current_user)):
    """What a running (or just finished) search has found from item number `since` on, with how many stores have answered. 404 once it is no longer held: open it from the saved searches."""
    live = _LIVE.get(search_id)
    if live is None:
        raise HTTPException(status_code=404, detail="That search is not running.")
    items = live.run.items
    return {
        "search_id": search_id, "query": live.run.query, "status": live.status, "done": live.done, "total": live.total,
        "items": items[since:], "next": len(items), "store_status_counts": live.run.header(live.status)["store_status_counts"], "products": len(items), "stores_with_products": len(live.run.stores_with_products),
    }


@router.get("/live")
@limiter.limit("60/minute")
async def list_running_searches(request: Request, _user: User = Depends(get_current_user)):
    """The searches running right now (so a reloaded page can pick one up again)."""
    return {"running": [{"search_id": k, "query": v.run.query, "done": v.done, "total": v.total, "products": len(v.run.items)} for k, v in _LIVE.items() if v.status == "running"]}


@router.post("/live/{search_id}/stop")
@limiter.limit("30/minute")
async def stop_live_search(request: Request, search_id: str, _user: User = Depends(get_current_user)):
    """Ends a running search; what had arrived is kept and saved with status `stopped`."""
    live = _LIVE.get(search_id)
    if live is None:
        raise HTTPException(status_code=404, detail="That search is not running.")
    if live.status == "running" and live.task is not None:
        live.task.cancel()
    return {"search_id": search_id, "status": "stopping" if live.status == "running" else live.status}


class _GroupItem(BaseModel):
    item_id: str
    title: str
    url: Optional[str] = None
    store_domain: str


class _GroupRequest(BaseModel):
    items: List[_GroupItem]


@router.post("/groups")
@limiter.limit("20/minute")
async def group_results(request: Request, body: _GroupRequest, _user: User = Depends(get_current_user)):
    """Which of the given search results are the same product in different stores. Reads no store and saves nothing."""
    import asyncio
    from app.services.search_groups import MAX_ITEMS, group_search_items
    if len(body.items) > MAX_ITEMS:
        raise HTTPException(status_code=413, detail=f"At most {MAX_ITEMS} results can be grouped at once.")
    groups = await asyncio.to_thread(group_search_items, [i.model_dump() for i in body.items])
    return {"groups": groups}


# ── saved searches ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
@router.get("/history")
@limiter.limit("60/minute")
async def list_saved_searches(request: Request, limit: int = Query(50, ge=1, le=500), _user: User = Depends(get_current_user)):
    """The saved searches, newest first: id, query, times, counts and status (no products: open one to read them)."""
    from app.services.search_archive import list_runs
    return {"searches": list_runs(limit)}


@router.get("/history/{search_id}")
@limiter.limit("60/minute")
async def get_saved_search(request: Request, search_id: str, _user: User = Depends(get_current_user)):
    """One saved search with every labelled product. Reading it contacts no store."""
    from app.services.search_archive import load_run
    data = load_run(search_id)
    if data is None:
        raise HTTPException(status_code=404, detail="That search is not saved (it may have been deleted).")
    return data


@router.delete("/history/{search_id}", status_code=204)
@limiter.limit("30/minute")
async def delete_saved_search(request: Request, search_id: str, _user: User = Depends(get_current_user)):
    from app.services.search_archive import delete_run
    if not delete_run(search_id):
        raise HTTPException(status_code=404, detail="That search is not saved.")


@router.get("/history/{search_id}/stores.csv")
@limiter.limit("20/minute")
async def export_saved_search_stores_csv(request: Request, search_id: str, _user: User = Depends(get_current_user)):
    """How every store answered that search (one row per store), as a spreadsheet."""
    import csv
    import io
    from fastapi.responses import Response
    from app.services.exporter import safe_cell
    from app.services.search_archive import load_run
    data = load_run(search_id)
    if data is None:
        raise HTTPException(status_code=404, detail="That search is not saved.")
    cols = ["domain", "path", "status", "products", "seconds"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for o in data.get("store_outcomes", []):
        w.writerow([safe_cell(o.get(c)) if o.get(c) is not None else "" for c in cols])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="search_{search_id}_stores.csv"'})


@router.get("/history/{search_id}/export.csv")
@limiter.limit("20/minute")
async def export_saved_search_csv(request: Request, search_id: str, _user: User = Depends(get_current_user)):
    """The saved products as a spreadsheet file (every cell passes the spreadsheet-formula guard)."""
    import csv
    import io
    from fastapi.responses import Response
    from app.services.exporter import safe_cell
    from app.services.search_archive import load_run
    data = load_run(search_id)
    if data is None:
        raise HTTPException(status_code=404, detail="That search is not saved.")
    cols = ["rank", "title", "store_name", "store_domain", "store_region", "store_country", "price", "currency", "in_stock", "url", "image_url", "found_at", "price_status", "source", "query", "stock", "item_id"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for it in data.get("items", []):
        w.writerow([safe_cell(it.get(c)) if it.get(c) is not None else "" for c in cols])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="search_{search_id}.csv"'})
