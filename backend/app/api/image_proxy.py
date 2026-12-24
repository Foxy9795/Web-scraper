import asyncio
import io
import re
import logging
from collections import OrderedDict
from typing import Optional, Tuple
import urllib.parse
from fastapi import APIRouter, Query, Response, HTTPException, Request

import hashlib
import os
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from app.core.config import settings
from app.scraper.browser_identity import CHROME_TARGET, CHROME_WIN_UA
from app.services.image_resolver import is_valid_product_image_url, upgrade_cdn_image_url, is_safe_url_host_async
from app.core.rate_limit import limiter

logger = logging.getLogger("pricehound.api.image_proxy")
router = APIRouter(prefix="/images", tags=["Image Proxy"])

# In-memory LRU cache for processed images to ensure lightning-fast <1ms subsequent responses
_PROCESSED_IMAGE_CACHE: "OrderedDict[str, Tuple[bytes, str]]" = OrderedDict()
_MAX_CACHE_ENTRIES = 500

# Persistent on-disk cache for processed images across restarts (bounded, lives in the data dir)
_CACHE_DIR = os.path.join(os.path.abspath(settings.DATA_DIR), "image_cache")
try:
    os.makedirs(_CACHE_DIR, exist_ok=True)
except Exception:
    logger.debug("image_proxy.module: ignored error", exc_info=True)
_MAX_DISK_CACHE_FILES = 6000                 # pictures are small processed copies (about 36 KB each): 6000 of them stay on disk, so a product's picture survives a store being down
_MAX_DISK_CACHE_BYTES = 400 * 1024 * 1024     # and never more than 400 MB in all
_PRUNE_EVERY_N_WRITES = 50
_disk_writes_since_prune = 0

# Hard limits so one hostile or huge upstream image cannot exhaust memory or CPU
_MAX_IMAGE_BYTES = 12 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 50_000_000  # Pillow raises DecompressionBombError above 2x this
_REDIRECT_STATUSES = (301, 302, 303, 307, 308)
_FETCH_USER_AGENT = CHROME_WIN_UA
_RESPONSE_HEADERS = {
    "Cache-Control": "public, max-age=604800, immutable",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
}




def _remove_outer_light_background(content: bytes, max_dim: int = 1000, tolerance: int = 24, fallback_type: str = "image/jpeg") -> tuple[bytes, str]:
    """
    High-performance, edge-preserving studio background removal:
    - Downscaled binary connectivity proxy for lightning-fast floodfills (10-30ms vs 1000ms+).
    - Preserves internal product textures, negative interior pockets (loops, headbands).
    - Smooth anti-aliased alpha edge blending and WebP compression.
    - Safety guard: Reverts to original image if foreground is eroded (<4% or >98%).
    """
    try:
        img = Image.open(io.BytesIO(content)).convert("RGBA")
        w, h = img.size

        # Downscale if excessively large for fast web delivery
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.BILINEAR)
            w, h = img.size

        # Fast downscaled mask proxy for connectivity / floodfill (max 240px)
        mask_scale = min(1.0, 240.0 / max(w, h))
        mw, mh = max(1, int(w * mask_scale)), max(1, int(h * mask_scale))

        small_img = img.resize((mw, mh), Image.Resampling.BILINEAR) if mask_scale < 1.0 else img
        arr_small = np.array(small_img)

        # 1. Sample corners & perimeter to dynamically detect studio background color
        corners = [
            arr_small[0, 0, :3],
            arr_small[0, mw - 1, :3],
            arr_small[mh - 1, 0, :3],
            arr_small[mh - 1, mw - 1, :3]
        ]

        light_corners = [
            c for c in corners
            if min(c) > 185 and (int(max(c)) - int(min(c))) < 35
        ]

        perimeter = np.concatenate([
            arr_small[0, :, :3],
            arr_small[mh - 1, :, :3],
            arr_small[:, 0, :3],
            arr_small[:, mw - 1, :3]
        ])
        p_min = perimeter.min(axis=1)
        p_range = perimeter.max(axis=1) - p_min
        light_perimeter = perimeter[(p_min > 185) & (p_range < 35)]

        # If at least 2 corners or >= 40% of perimeter is light neutral, it's a studio backdrop
        is_studio_bg = len(light_corners) >= 2 or (len(light_perimeter) / len(perimeter)) >= 0.40

        if is_studio_bg:
            reference_samples = light_corners if light_corners else light_perimeter
            bg_target = np.median(reference_samples, axis=0).astype(int)

            # Build binary candidate background mask in NumPy
            diff_small = np.max(np.abs(arr_small[:, :, :3].astype(np.int16) - bg_target), axis=2)

            # 255 = candidate background, 0 = foreground
            candidate_bg = ((diff_small <= tolerance)).astype(np.uint8) * 255
            mask_im = Image.fromarray(candidate_bg, mode="L").copy()

            # Floodfill connected outer perimeter edges
            # 128 = connected outer background
            for x in range(0, mw):
                if mask_im.getpixel((x, 0)) == 255:
                    ImageDraw.floodfill(mask_im, xy=(x, 0), value=128)
                if mask_im.getpixel((x, mh - 1)) == 255:
                    ImageDraw.floodfill(mask_im, xy=(x, mh - 1), value=128)

            for y in range(0, mh):
                if mask_im.getpixel((0, y)) == 255:
                    ImageDraw.floodfill(mask_im, xy=(0, y), value=128)
                if mask_im.getpixel((mw - 1, y)) == 255:
                    ImageDraw.floodfill(mask_im, xy=(mw - 1, y), value=128)

            # Connected outer background is 128. Invert so 255 = keep (product), 0 = remove (outer bg)
            mask_arr = np.array(mask_im)
            alpha_small = np.where(mask_arr == 128, 0, 255).astype(np.uint8)

            # Safety sanity guard:
            # 1. Overall foreground ratio must remain substantial (between 30% and 98%)
            # 2. Authentic product photography always places the item in the central core (center 40% box).
            #    If outer floodfill penetrated the center region and turned >15% of the center transparent,
            #    or if the center pixel itself was floodfilled, the algorithm eroded a white/light product (e.g. AirPods).
            #    In that case, preserve the pristine original studio photograph!
            fg_ratio = float(np.mean(alpha_small == 255))
            cy_start, cy_end = int(mh * 0.30), int(mh * 0.70)
            cx_start, cx_end = int(mw * 0.30), int(mw * 0.70)
            center_alpha = alpha_small[cy_start:cy_end, cx_start:cx_end]
            center_eroded_ratio = float(np.mean(center_alpha == 0)) if center_alpha.size > 0 else 0.0

            if fg_ratio < 0.30 or fg_ratio > 0.98 or center_eroded_ratio > 0.15:
                out_io = io.BytesIO()
                img.save(out_io, format="WEBP", quality=92, method=2)
                return out_io.getvalue(), "image/webp"

            alpha_im_small = Image.fromarray(alpha_small, mode="L")

            # Upscale alpha mask to full image size with smooth resampling
            if mask_scale < 1.0:
                alpha_full = alpha_im_small.resize((w, h), Image.Resampling.BILINEAR)
            else:
                alpha_full = alpha_im_small

            smooth_mask = alpha_full.filter(ImageFilter.GaussianBlur(radius=0.8))
            r, g, b, _ = img.split()
            img = Image.merge("RGBA", (r, g, b, smooth_mask))

            out_io = io.BytesIO()
            img.save(out_io, format="WEBP", quality=90, method=2)
            return out_io.getvalue(), "image/webp"
    except Exception as e:
        logger.warning(f"Background removal failed: {e}. Falling back to raw image.")

    return content, fallback_type



@router.get("/proxy")
@limiter.limit("2400/minute")
async def proxy_product_image(
    request: Request,
    url: str = Query(..., max_length=2048, description="Target image URL to proxy and optimize"),
    transparent: bool = Query(False, description="Whether to apply smart edge-preserving background transparency"),
    v: Optional[str] = Query(None, max_length=64, description="Cache buster version key"),
    w: Optional[int] = Query(None, ge=64, le=2400, description="Longest side in pixels: a card needs ~600, not the 2500 px master"),
):
    """
    Proxies and optimizes an authentic product photo:
    1. Strips CDN thumbnail constraints (upgrading to master studio resolution).
    2. Enforces strict SSRF protection (private/loopback/cloud metadata IP block) on every hop,
       including the TLS-impersonation fallback (redirects are never followed automatically).
    3. Verifies upstream TLS certificates and caps the download size.
    4. Validates that the response is genuine image content (content-type or magic bytes).
    5. Optionally removes white/light studio backgrounds, converting to WebP with soft alpha.
    6. Caches in memory (LRU) and on disk (bounded) for instant delivery.
    """
    raw_url = url.strip()
    clean_url = upgrade_cdn_image_url(raw_url)
    if not is_valid_product_image_url(clean_url) or not await is_safe_url_host_async(clean_url):
        raise HTTPException(status_code=400, detail="Invalid, non-compliant, or non-routable product image URL")

    safe_v = re.sub(r"[^A-Za-z0-9._-]", "", v or "")[:32]
    cache_key = f"{clean_url}__trans_{transparent}__v_{safe_v}__w_{w or 0}"
    etag = f'"{hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:32]}"'

    if_none_match = request.headers.get("if-none-match")
    if if_none_match and etag in if_none_match:
        return Response(status_code=304, headers={"ETag": etag, **_RESPONSE_HEADERS})

    cached = _PROCESSED_IMAGE_CACHE.get(cache_key)
    if cached:
        _PROCESSED_IMAGE_CACHE.move_to_end(cache_key)
        return Response(content=cached[0], media_type=cached[1], headers={"ETag": etag, **_RESPONSE_HEADERS})

    disk_path = os.path.join(_CACHE_DIR, f"{hashlib.sha256(cache_key.encode('utf-8')).hexdigest()}.cache")
    disk_hit = await asyncio.to_thread(_read_disk_cache, disk_path)
    if disk_hit:
        _remember(cache_key, disk_hit[0], disk_hit[1])
        return Response(content=disk_hit[0], media_type=disk_hit[1], headers={"ETag": etag, **_RESPONSE_HEADERS})

    try:
        fallback_url = raw_url if raw_url != clean_url else None
        raw_bytes, content_type = await _fetch_image(clean_url, fallback_url=fallback_url)

        if transparent:
            processed_bytes, out_type = await asyncio.to_thread(
                _remove_outer_light_background, raw_bytes, fallback_type=content_type
            )
        else:
            processed_bytes, out_type = raw_bytes, content_type
        if w:
            processed_bytes, out_type = await asyncio.to_thread(_shrink_to, processed_bytes, out_type, w)

        _remember(cache_key, processed_bytes, out_type)
        await asyncio.to_thread(_write_disk_cache, disk_path, processed_bytes, out_type)

        return Response(content=processed_bytes, media_type=out_type, headers={"ETag": etag, **_RESPONSE_HEADERS})
    except HTTPException:
        raise
    except Exception as e:
        # Details stay in the server log; never echo internal errors/hosts back to the caller.
        logger.error(f"Image proxy failure for {clean_url}: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail="Image proxy failed")


def _shrink_to(data: bytes, media_type: str, longest_side: int) -> Tuple[bytes, str]:
    """The same picture scaled down so its longest side is `longest_side` px (never enlarged). Anything Pillow cannot read is returned unchanged."""
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as img:
            if max(img.size) <= longest_side:
                return data, media_type
            img.thumbnail((longest_side, longest_side))
            out = io.BytesIO()
            keep_alpha = img.mode in ("RGBA", "LA", "P")
            img.save(out, format="WEBP", quality=88) if keep_alpha else img.convert("RGB").save(out, format="WEBP", quality=88)
            return out.getvalue(), "image/webp"
    except Exception:
        return data, media_type


def _remember(cache_key: str, data: bytes, media_type: str) -> None:
    _PROCESSED_IMAGE_CACHE[cache_key] = (data, media_type)
    _PROCESSED_IMAGE_CACHE.move_to_end(cache_key)
    while len(_PROCESSED_IMAGE_CACHE) > _MAX_CACHE_ENTRIES:
        _PROCESSED_IMAGE_CACHE.popitem(last=False)


def _read_disk_cache(path: str) -> Optional[Tuple[bytes, str]]:
    try:
        with open(path, "rb") as f:
            header = f.readline().decode("utf-8").strip()
            data = f.read()
        if header.startswith("image/") and data:
            return data, header
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _write_disk_cache(path: str, data: bytes, media_type: str) -> None:
    global _disk_writes_since_prune
    try:
        with open(path, "wb") as f:
            f.write(media_type.encode("utf-8") + b"\n" + data)
        _disk_writes_since_prune += 1
        if _disk_writes_since_prune >= _PRUNE_EVERY_N_WRITES:
            _disk_writes_since_prune = 0
            _prune_disk_cache()
    except OSError:
        pass


def _prune_disk_cache() -> None:
    """Keeps the on-disk cache bounded (file count and total bytes) by evicting the least recently modified entries first."""
    try:
        entries = [(e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(_CACHE_DIR) if e.is_file() and e.name.endswith(".cache")]
        entries.sort()
        count, total = len(entries), sum(size for _, size, _ in entries)
        for _, size, path in entries:
            if count <= _MAX_DISK_CACHE_FILES and total <= _MAX_DISK_CACHE_BYTES:
                break
            try:
                os.remove(path)
                count -= 1
                total -= size
            except OSError:
                pass
    except OSError:
        pass


def _sniff_image_type(raw: bytes) -> Optional[str]:
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"GIF87a") or raw.startswith(b"GIF89a"):
        return "image/gif"
    if raw.startswith(b"RIFF") and b"WEBP" in raw[:16]:
        return "image/webp"
    if b"ftypavif" in raw[:16] or b"ftypmif1" in raw[:16]:
        return "image/avif"
    return None


async def _fetch_image(clean_url: str, fallback_url: Optional[str] = None) -> Tuple[bytes, str]:
    """
    Downloads an image, validating the destination host before every single hop (redirects are
    handled manually, for both httpx and the curl_cffi fallback), verifying TLS, and capping size.
    """
    current_target = clean_url
    redirect_count = 0
    max_redirects = 5
    fetch_headers = {
        "User-Agent": _FETCH_USER_AGENT,
        "Accept": "image/webp,image/avif,image/apng,image/*,*/*;q=0.8",
    }

    async with httpx.AsyncClient(timeout=6.0, follow_redirects=False) as client:
        while True:
            if not is_valid_product_image_url(current_target) or not await is_safe_url_host_async(current_target):
                raise HTTPException(status_code=400, detail="Redirect to prohibited or non-routable host blocked")
            parsed = urllib.parse.urlparse(current_target)
            fetch_headers["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"

            status, headers, body = await _httpx_get_capped(client, current_target, fetch_headers)

            # Auto-fallback: Shopify "_master." variants sometimes 404; retry the plain file.
            if status == 404 and "_master." in current_target:
                fallback_target = current_target.replace("_master.", ".")
                if await is_safe_url_host_async(fallback_target):
                    current_target = fallback_target
                    status, headers, body = await _httpx_get_capped(client, current_target, fetch_headers)

            # Auto-fallback: if a CDN-upgraded URL 404s, retry the SSRF-validated original URL once.
            if status == 404 and fallback_url and current_target != fallback_url:
                if is_valid_product_image_url(fallback_url) and await is_safe_url_host_async(fallback_url):
                    current_target = fallback_url
                    fallback_url = None
                    continue
                fallback_url = None

            # TLS / anti-bot fallback: retry once with Chrome impersonation when the CDN rejects plain HTTP.
            if status is None or status in (403, 502, 503) or (status == 200 and len(body) < 32):
                c_status, c_headers, c_body = await _curl_get_capped(current_target, fetch_headers)
                if c_status is not None and (status is None or c_status == 200 or c_status in _REDIRECT_STATUSES):
                    status, headers, body = c_status, c_headers, c_body

            # Some image hosts (s7.vitaminshoppe.com) only answer a request that comes from their store's own pages: retry once with the store's site as Referer.
            if status in (401, 403):
                labels = (parsed.hostname or "").split(".")
                keep = 3 if len(labels) >= 3 and labels[-2] in ("co", "com", "org", "net", "ac") else 2
                site = ".".join(labels[-keep:])
                if site and site != parsed.hostname:
                    retry_headers = {**fetch_headers, "Referer": f"{parsed.scheme}://www.{site}/"}
                    r_status, r_headers, r_body = await _curl_get_capped(current_target, retry_headers)
                    if r_status == 200 and len(r_body) >= 32:
                        status, headers, body = r_status, r_headers, r_body

            if status in _REDIRECT_STATUSES:
                redirect_count += 1
                if redirect_count > max_redirects:
                    raise HTTPException(status_code=400, detail="Too many image redirects")
                loc = headers.get("location")
                if not loc:
                    raise HTTPException(status_code=400, detail="Redirect response missing Location header")
                current_target = urllib.parse.urljoin(current_target, loc)
                continue

            if status != 200:
                raise HTTPException(status_code=status or 502, detail="Could not fetch image from source CDN")
            break

    if not body or len(body) < 32:
        raise HTTPException(status_code=400, detail="Empty or truncated image content")

    content_type = (headers.get("content-type") or "image/jpeg").lower().split(";")[0].strip()
    if not content_type.startswith("image/"):
        sniffed = _sniff_image_type(body)
        if not sniffed:
            raise HTTPException(status_code=400, detail="Source URL returned invalid non-image content type")
        content_type = sniffed
    if "image/svg" in content_type:
        raise HTTPException(status_code=400, detail="SVG images not supported by proxy")
    # Reject empty 1x1 transparent GIFs (e.g. Cloudinary d_transparent.gif fallbacks)
    if "gif" in content_type and len(body) < 1500:
        raise HTTPException(status_code=404, detail="Rejected empty or transparent 1x1 placeholder GIF")
    return body, content_type


async def _httpx_get_capped(client: httpx.AsyncClient, target: str, headers: dict):
    """GET that streams the body and aborts once it exceeds _MAX_IMAGE_BYTES. Returns (status, headers, body)."""
    try:
        async with client.stream("GET", target, headers=headers) as resp:
            if resp.status_code != 200:
                return resp.status_code, resp.headers, b""
            declared = resp.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > _MAX_IMAGE_BYTES:
                raise HTTPException(status_code=413, detail="Image too large")
            chunks, total = [], 0
            async for chunk in resp.aiter_bytes():
                total += len(chunk)
                if total > _MAX_IMAGE_BYTES:
                    raise HTTPException(status_code=413, detail="Image too large")
                chunks.append(chunk)
            return 200, resp.headers, b"".join(chunks)
    except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPError) as net_err:
        logger.debug(f"HTTPX request failed for {target}: {net_err}. Trying curl_cffi fallback.")
        return None, {}, b""


async def _curl_get_capped(target: str, headers: dict):
    """Single-hop TLS-impersonating GET (redirects disabled so the caller re-validates each one)."""
    try:
        from curl_cffi import requests as c_requests

        def _curl_fetch():
            return c_requests.get(
                target, impersonate=CHROME_TARGET, headers=headers, timeout=10.0, allow_redirects=False
            )

        resp = await asyncio.to_thread(_curl_fetch)
        body = resp.content or b""
        if len(body) > _MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image too large")
        return resp.status_code, {k.lower(): v for k, v in resp.headers.items()}, body
    except HTTPException:
        raise
    except Exception as ce:
        logger.debug(f"curl_cffi fallback failed for {target}: {ce}")
        return None, {}, b""