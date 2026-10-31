"""Staged product images: the photo lifted off its white backdrop and placed on the theme background.

GET /images/staged?url=<image url>&product_id=<id>&theme=midnight-dark&size=640
    ready   -> 200 image/webp (long cache)
    not yet -> starts a background job and answers 307 to /images/proxy?url=... (no-store), so an <img src> always shows
               a picture: the plain photo on the first view, the staged one on the next.
GET /images/staged/status?...   -> {"status": "ready|pending|failed|none", "src": "<url the img should use>"}
GET /images/staged/themes       -> theme ids that have a staging palette

The request path never does image work: it only checks the disk cache and schedules the job.
"""
from __future__ import annotations

import urllib.parse
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse

from app.core.rate_limit import limiter
from app.services import image_staging as staging

router = APIRouter(prefix="/images/staged", tags=["Image Staging"])

_READY_HEADERS = {
    "Cache-Control": "public, max-age=604800, immutable",
    "X-Content-Type-Options": "nosniff",
    "X-Image-Staging": "ready",
}


async def _fetch(url: str):
    # Reuse the proxy's hardened fetcher (SSRF checks per hop, size cap, magic-byte validation) instead of a second copy.
    from app.api.image_proxy import _fetch_image
    return await _fetch_image(url)


async def _validated_url(url: str) -> str:
    from app.services.image_resolver import is_safe_url_host_async, is_valid_product_image_url, upgrade_cdn_image_url
    clean = upgrade_cdn_image_url(url.strip())
    if not is_valid_product_image_url(clean) or not await is_safe_url_host_async(clean):
        raise HTTPException(status_code=400, detail="Invalid, non-compliant, or non-routable product image URL")
    return clean


def _proxy_url(request: Request, clean: str) -> str:
    base = request.url.path.rsplit("/staged", 1)[0]
    return f"{base}/proxy?url={urllib.parse.quote(clean, safe='')}"


@router.get("/themes")
async def staging_themes() -> Dict[str, Any]:
    return {"default": staging.DEFAULT_THEME, "themes": sorted(staging.THEMES), "algorithm": staging.ALGORITHM_VERSION}


@router.get("/status")
@limiter.limit("2400/minute")
async def staged_status(
    request: Request,
    url: str = Query(..., max_length=2048),
    product_id: Optional[int] = Query(None, ge=1),
    theme: str = Query(staging.DEFAULT_THEME, max_length=32),
    size: int = Query(staging.DEFAULT_SIZE, ge=staging.MIN_SIZE, le=staging.MAX_SIZE),
) -> Dict[str, Any]:
    clean = await _validated_url(url)
    st = staging.status_of(staging.staged_path(clean, product_id, theme, size))
    own = str(request.url.replace(path=request.url.path.rsplit("/status", 1)[0]))
    return {"status": st, "src": own if st == "ready" else _proxy_url(request, clean)}


@router.get("")
@limiter.limit("2400/minute")
async def staged_image(
    request: Request,
    url: str = Query(..., max_length=2048, description="Product image URL"),
    product_id: Optional[int] = Query(None, ge=1, description="Stores the result in that product's archive folder"),
    theme: str = Query(staging.DEFAULT_THEME, max_length=32),
    size: int = Query(staging.DEFAULT_SIZE, ge=staging.MIN_SIZE, le=staging.MAX_SIZE, description="Square canvas side in px"),
):
    clean = await _validated_url(url)
    path = staging.staged_path(clean, product_id, theme, size)
    if path.is_file():
        try:
            return Response(content=path.read_bytes(), media_type="image/webp", headers=_READY_HEADERS)
        except OSError:
            pass
    status = staging.ensure_staged_async(clean, product_id, theme, size, _fetch)
    return RedirectResponse(
        _proxy_url(request, clean), status_code=307,
        headers={"Cache-Control": "no-store", "X-Image-Staging": status},
    )
