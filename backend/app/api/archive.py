"""Read-only views of the permanent data archive: DATA_DIR/store_archive (per store) and DATA_DIR/product_groups (same product across stores).
Login required. Nothing here touches a store or the database; it reads the plain files the archive keeps."""
import re
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.auth import get_current_user
from app.core.config import settings
from app.core.rate_limit import limiter
from app.models.user import User
from app.services.product_archive import read_json, read_jsonl
from app.services.store_archive import annotate_reading, domain_dirname, norm_domain

router = APIRouter(prefix="/archive", tags=["archive"])

_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")   # must start with a letter/digit: "..", ".x" can never name a folder


def _data() -> Path:
    return Path(settings.DATA_DIR)


@router.get("/stores")
@limiter.limit("60/minute")
async def archive_stores(request: Request, q: Optional[str] = Query(None, max_length=80), outcome: Optional[str] = Query(None, max_length=40),
                         limit: int = Query(1000, ge=1, le=5000), current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    idx = read_json(_data() / "store_archive" / "INDEX.json", None) or {"stores": [], "store_count": 0}
    rows = idx.get("stores", [])
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in str(r.get("domain", "")).lower() or ql in str(r.get("name", "")).lower()]
    if outcome:
        rows = [r for r in rows if str(r.get("latest_outcome") or "").lower() == outcome.lower()]
    return {"store_count": idx.get("store_count", 0), "reading_total": idx.get("reading_total", 0), "product_total": idx.get("product_total", 0),
            "updated_at": idx.get("updated_at"), "stores": rows[:limit], "matched": len(rows)}


@router.get("/stores/{domain}")
@limiter.limit("60/minute")
async def archive_store(request: Request, domain: str, readings: int = Query(100, ge=0, le=2000), products: int = Query(200, ge=0, le=2000),
                        current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    d = norm_domain(domain)
    if not d or not re.match(r"^[a-z0-9.-]{1,120}$", d):
        raise HTTPException(status_code=400, detail="Invalid domain")
    sdir = _data() / "store_archive" / domain_dirname(d)
    store = read_json(sdir / "store.json", None)
    if not isinstance(store, dict):
        raise HTTPException(status_code=404, detail="No archive for that store")
    rows = read_jsonl(sdir / "readings.jsonl")
    recent = [annotate_reading(r) for r in rows[-readings:][::-1]] if readings else []     # price_status / currency_display added on read; stored rows untouched
    plist = []
    pdir = sdir / "products"
    if pdir.is_dir() and products:
        for p in sorted(pdir.iterdir())[:products]:
            j = read_json(p / "product.json", None)
            if isinstance(j, dict):
                plist.append({"product_key": j.get("product_key"), "title": j.get("title"), "reading_count": j.get("reading_count"),
                              "latest": j.get("latest"), "last_seen": j.get("last_seen"), "folder": p.name})
    pages = read_json(sdir / "pages" / "index.json", None)
    return {"store": store, "recent_readings": recent, "products": plist, "raw_page_count": len((pages or {}).get("pages", {})) if isinstance(pages, dict) else 0}


@router.get("/groups")
@limiter.limit("60/minute")
async def archive_groups(request: Request, q: Optional[str] = Query(None, max_length=80), min_stores: int = Query(1, ge=1, le=100),
                         tracked: Optional[bool] = Query(None), limit: int = Query(500, ge=1, le=5000),
                         current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    idx = read_json(_data() / "product_groups" / "INDEX.json", None) or {"groups": [], "group_count": 0}
    rows = [g for g in idx.get("groups", []) if int(g.get("store_count") or 0) >= min_stores]
    if q:
        ql = q.lower()
        rows = [g for g in rows if ql in str(g.get("title", "")).lower() or ql in str(g.get("key", "")).lower()]
    if tracked is not None:
        rows = [g for g in rows if (g.get("tracked_product_id") is not None) == tracked]
    return {"group_count": idx.get("group_count", 0), "possible_matches": idx.get("possible_matches", 0), "updated_at": idx.get("updated_at"),
            "groups": rows[:limit], "matched": len(rows)}


@router.get("/groups/{key}")
@limiter.limit("60/minute")
async def archive_group(request: Request, key: str, current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    if not _KEY_RE.match(key):
        raise HTTPException(status_code=400, detail="Invalid group key")
    root = _data() / "product_groups"
    idx = read_json(root / "INDEX.json", None) or {}
    folder = next((g.get("folder") for g in idx.get("groups", []) if g.get("key") == key), key)
    doc = read_json(root / str(folder) / "group.json", None)
    if not isinstance(doc, dict):
        raise HTTPException(status_code=404, detail="No such group")
    return doc
