import io
import time
import logging
from typing import Dict, Optional
from fastapi import APIRouter, Query, Response, HTTPException

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from app.services.image_resolver import is_valid_product_image_url, upgrade_cdn_image_url

logger = logging.getLogger("pricehound.api.image_proxy")
router = APIRouter(prefix="/images", tags=["Image Proxy"])

# In-memory LRU cache for processed images to ensure lightning-fast <5ms subsequent responses
_PROCESSED_IMAGE_CACHE: Dict[str, tuple[bytes, str]] = {}
_MAX_CACHE_ENTRIES = 300


def _remove_outer_light_background(content: bytes, max_dim: int = 1000, tolerance: int = 35) -> tuple[bytes, str]:
    """
    Universally removes light/neutral studio backgrounds from both exterior boundaries
    and enclosed interior negative spaces (e.g. headphone headbands, bag straps, handles, loops).
    Preserves all internal product textures and materials using adaptive variance and perimeter sampling.
    """
    try:
        img = Image.open(io.BytesIO(content)).convert("RGBA")
        w, h = img.size

        # Downscale if excessively large for fast web delivery
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
            w, h = img.size

        # 1. Sample perimeter to dynamically detect studio background color & variance
        perimeter = []
        step = max(1, min(w, h) // 40)
        for x in range(0, w, step):
            perimeter.append(img.getpixel((x, 0))[:3])
            perimeter.append(img.getpixel((x, h - 1))[:3])
        for y in range(0, h, step):
            perimeter.append(img.getpixel((0, y))[:3])
            perimeter.append(img.getpixel((w - 1, y))[:3])

        p_arr = np.array(perimeter)
        median_bg = np.median(p_arr, axis=0)
        std_bg = np.std(p_arr, axis=0)

        # Check if light neutral studio backdrop (luminance > 175 and low color spread)
        is_light_bg = np.all(median_bg > 175) and np.max(std_bg) < 35

        if is_light_bg:
            # 2. Multi-point outer boundary floodfill
            seed_points = [
                (0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
                (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)
            ]
            for pt in seed_points:
                if img.getpixel(pt)[3] != 0:
                    ImageDraw.floodfill(img, xy=pt, value=(0, 0, 0, 0), thresh=tolerance)

            # 3. Dynamic interior negative space / void detection:
            # Scan on an adaptive grid to detect enclosed background pockets
            grid_step = max(4, min(w, h) // 60)
            for y in range(grid_step, h - grid_step, grid_step):
                for x in range(grid_step, w - grid_step, grid_step):
                    px = img.getpixel((x, y))
                    if px[3] == 255:  # Candidate non-transparent pixel
                        diff = np.max(np.abs(np.array(px[:3]) - median_bg))
                        if diff <= 16:  # Strict match to sampled studio background
                            # Check local patch uniformity (5x5 neighborhood)
                            patch = []
                            for dy in range(-2, 3):
                                for dx in range(-2, 3):
                                    nx, ny = x + dx, y + dy
                                    if 0 <= nx < w and 0 <= ny < h:
                                        patch.append(img.getpixel((nx, ny))[:3])
                            patch_diff = np.max(np.abs(np.array(patch) - median_bg))
                            if patch_diff <= 22:
                                ImageDraw.floodfill(img, xy=(x, y), value=(0, 0, 0, 0), thresh=tolerance)

            # 4. Alpha channel smoothing & edge anti-aliasing
            alpha = np.array(img.split()[3])
            mask_img = Image.fromarray(alpha, mode="L")
            smooth_mask = mask_img.filter(ImageFilter.GaussianBlur(radius=0.5))

            r, g, b, _ = img.split()
            img = Image.merge("RGBA", (r, g, b, smooth_mask))

            out_io = io.BytesIO()
            img.save(out_io, format="WEBP", quality=92, method=4)
            return out_io.getvalue(), "image/webp"
    except Exception as e:
        logger.warning(f"Background removal failed: {e}. Falling back to raw image.")

    return content, "image/jpeg"



@router.get("/proxy")
async def proxy_product_image(
    url: str = Query(..., description="Target image URL to proxy and optimize"),
    transparent: bool = Query(True, description="Whether to apply smart edge-preserving background transparency"),
    v: Optional[str] = Query(None, description="Cache buster version key")
):
    """
    Proxies and optimizes an authentic product photo:
    1. Strips CDN thumbnail constraints (upgrading to master studio resolution).
    2. Universally removes white/light studio backgrounds (both exterior and interior voids).
    3. Converts to high-efficiency WebP format with soft anti-aliased alpha.
    4. Caches in memory for instant delivery.
    """
    clean_url = upgrade_cdn_image_url(url.strip())
    if not is_valid_product_image_url(clean_url):
        raise HTTPException(status_code=400, detail="Invalid or non-compliant product image URL")

    cache_key = f"{clean_url}__trans_{transparent}__v_{v}"
    if cache_key in _PROCESSED_IMAGE_CACHE:
        cached_bytes, media_type = _PROCESSED_IMAGE_CACHE[cache_key]
        return Response(
            content=cached_bytes,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=86400, immutable"}
        )


    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(clean_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail="Could not fetch image from source CDN")

            raw_bytes = resp.content
            content_type = resp.headers.get("content-type", "image/jpeg")

            if transparent:
                processed_bytes, out_type = _remove_outer_light_background(raw_bytes)
            else:
                processed_bytes, out_type = raw_bytes, content_type

            # Manage cache size
            if len(_PROCESSED_IMAGE_CACHE) >= _MAX_CACHE_ENTRIES:
                _PROCESSED_IMAGE_CACHE.pop(next(iter(_PROCESSED_IMAGE_CACHE)))

            _PROCESSED_IMAGE_CACHE[cache_key] = (processed_bytes, out_type)

            return Response(
                content=processed_bytes,
                media_type=out_type,
                headers={"Cache-Control": "public, max-age=86400, immutable"}
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Image proxy failure for {clean_url}: {e}")
        raise HTTPException(status_code=502, detail=f"Image proxy failed: {e}")
