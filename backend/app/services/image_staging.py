"""Image staging: lift a product photo off its white studio backdrop and place it on the theme's own background.

Ported idea from the Antigravity "image staging" feature (spotlight / pedestal backdrops on the product card), but
done on the server so the result is a finished picture that looks right on any card, with no CSS tricks.

Pipeline (pure Pillow + numpy, no model download, no network except the one image fetch done by the API route):
  1. detect a light, neutral studio backdrop from the corners and the perimeter;
  2. flood-fill only the backdrop that is connected to the picture edge, so white parts INSIDE the product survive;
  3. soft matte (anti-aliased alpha) with the backdrop colour removed from edge pixels, so no white halo on a dark theme;
  4. safety guards: if the matte ate the product (white product on white), keep the photo and stage it on a plate;
  5. composite onto the theme background with a soft glow and a contact shadow, and save as WebP.

Results are cached on disk next to the product archive: DATA_DIR/products/<id>-<slug>/images/staged/.
Nothing here blocks a request: `ensure_staged_async` schedules the work and returns immediately; the API route serves
the cached file when it exists.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Awaitable, Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

logger = logging.getLogger("pricehound.services.image_staging")

ALGORITHM_VERSION = "v1"
DEFAULT_SIZE = 640
MIN_SIZE, MAX_SIZE = 160, 1600
_WORK_DIM = 1000          # longest side the matte is computed on
_MASK_DIM = 240           # the flood fill runs on a thumbnail of the candidate mask

Image.MAX_IMAGE_PIXELS = 50_000_000


@dataclass(frozen=True)
class StageTheme:
    background: Tuple[int, int, int]
    glow: Tuple[int, int, int]
    glow_alpha: float          # 0..1 strength of the centre glow
    shadow_alpha: float        # 0..1 strength of the contact shadow
    plate: Tuple[int, int, int]  # plate colour used when the photo cannot be cut out


# Backgrounds and glow colours mirror frontend/src/context/SettingsContext.tsx (defaultBackgroundColor / imageGlowColor).
THEMES: Dict[str, StageTheme] = {
    "midnight-dark": StageTheme((8, 8, 10), (167, 139, 250), 0.22, 0.55, (244, 244, 247)),
    "pure-light": StageTheme((255, 255, 255), (20, 92, 240), 0.07, 0.16, (255, 255, 255)),
    "nordic-frost": StageTheme((250, 247, 241), (62, 108, 78), 0.08, 0.14, (255, 253, 248)),
    "slate-gray": StageTheme((0, 0, 0), (148, 163, 184), 0.20, 0.55, (244, 245, 247)),
    "oled-stealth": StageTheme((0, 0, 0), (255, 255, 255), 0.10, 0.55, (244, 244, 247)),
    "emerald-green": StageTheme((3, 15, 10), (16, 185, 129), 0.24, 0.55, (244, 247, 245)),
    "sapphire-blue": StageTheme((2, 9, 25), (56, 189, 248), 0.22, 0.55, (244, 247, 250)),
    "cyber-purple": StageTheme((15, 5, 23), (192, 132, 252), 0.26, 0.55, (247, 244, 250)),
    "sunset-amber": StageTheme((16, 10, 2), (251, 191, 36), 0.22, 0.55, (250, 248, 243)),
    "rose-crimson": StageTheme((23, 6, 10), (244, 63, 94), 0.22, 0.55, (250, 244, 245)),
}
DEFAULT_THEME = "midnight-dark"


def normalize_theme(theme: Optional[str]) -> str:
    t = re.sub(r"[^a-z-]", "", (theme or "").lower())
    return t if t in THEMES else DEFAULT_THEME


def clamp_size(size: Optional[int]) -> int:
    try:
        return max(MIN_SIZE, min(MAX_SIZE, int(size or DEFAULT_SIZE)))
    except (TypeError, ValueError):
        return DEFAULT_SIZE


# ------------------------------------------------------------------------------------------------ matte
def _detect_backdrop(arr_small: np.ndarray) -> Optional[np.ndarray]:
    """Median colour of a light neutral studio backdrop, or None when the picture has no such backdrop."""
    h, w = arr_small.shape[:2]
    corners = [arr_small[0, 0, :3], arr_small[0, w - 1, :3], arr_small[h - 1, 0, :3], arr_small[h - 1, w - 1, :3]]
    light_corners = [c for c in corners if int(min(c)) > 185 and int(max(c)) - int(min(c)) < 35]
    perimeter = np.concatenate([arr_small[0, :, :3], arr_small[h - 1, :, :3], arr_small[:, 0, :3], arr_small[:, w - 1, :3]])
    p_min = perimeter.min(axis=1)
    p_rng = perimeter.max(axis=1).astype(int) - p_min.astype(int)
    light_perimeter = perimeter[(p_min > 185) & (p_rng < 35)]
    if len(light_corners) >= 2 or (len(light_perimeter) / max(1, len(perimeter))) >= 0.40:
        samples = np.array(light_corners) if len(light_corners) >= 2 else light_perimeter
        return np.median(samples, axis=0)
    return None


def _outer_background_mask(arr_small: np.ndarray, bg: np.ndarray, tolerance: int) -> np.ndarray:
    """Boolean mask (True = outer backdrop) at thumbnail size: backdrop-coloured pixels connected to the picture edge."""
    h, w = arr_small.shape[:2]
    diff = np.max(np.abs(arr_small[:, :, :3].astype(np.int16) - bg.astype(np.int16)), axis=2)
    candidate = (diff <= tolerance).astype(np.uint8) * 255
    # A 1px candidate frame lets one flood fill from (0,0) reach every border-connected region.
    framed = np.full((h + 2, w + 2), 255, dtype=np.uint8)
    framed[1:-1, 1:-1] = candidate
    im = Image.fromarray(framed, mode="L").copy()
    ImageDraw.floodfill(im, xy=(0, 0), value=128)
    return (np.array(im)[1:-1, 1:-1] == 128)


def cut_out(img: Image.Image, tolerance: int = 24) -> Tuple[Optional[Image.Image], str]:
    """Return (RGBA cut-out, "cutout") or (None, reason) when the photo has no clean backdrop or the matte is unsafe."""
    img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > _WORK_DIM:
        s = _WORK_DIM / max(w, h)
        img = img.resize((max(1, int(w * s)), max(1, int(h * s))), Image.Resampling.LANCZOS)
        w, h = img.size
    ms = min(1.0, _MASK_DIM / max(w, h))
    mw, mh = max(2, int(w * ms)), max(2, int(h * ms))
    small = np.array(img.resize((mw, mh), Image.Resampling.BILINEAR) if ms < 1.0 else img)
    bg = _detect_backdrop(small)
    if bg is None:
        return None, "no-light-backdrop"

    outer = _outer_background_mask(small, bg, tolerance)
    keep = np.where(outer, 0, 255).astype(np.uint8)
    fg_ratio = float(np.mean(keep == 255))
    cy0, cy1, cx0, cx1 = int(mh * 0.30), int(mh * 0.70), int(mw * 0.30), int(mw * 0.70)
    centre = keep[cy0:cy1, cx0:cx1]
    centre_eroded = float(np.mean(centre == 0)) if centre.size else 0.0
    if fg_ratio < 0.04 or fg_ratio > 0.98 or centre_eroded > 0.15:
        return None, "matte-unsafe"

    # Region of influence: the backdrop mask grown a few pixels, so the soft edge only touches the silhouette boundary.
    outer_full = Image.fromarray((outer * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR)
    grow = max(3, int(round(max(w, h) / 160)))
    near_bg = outer_full.filter(ImageFilter.MaxFilter(grow * 2 + 1)).point(lambda v: 255 if v > 40 else 0)

    full = np.array(img).astype(np.float32)
    dist = np.max(np.abs(full - bg.astype(np.float32)), axis=2)
    lo, hi = tolerance * 0.35, tolerance * 2.2
    soft = np.clip((dist - lo) / (hi - lo), 0.0, 1.0)
    in_zone = np.array(near_bg) > 0
    alpha = np.where(in_zone, soft, 1.0)
    # Pixels that are clearly outer backdrop (core of the mask) go fully transparent.
    core = np.array(outer_full.filter(ImageFilter.MinFilter(3))) > 200
    alpha = np.where(core & (dist <= tolerance), 0.0, alpha)

    # Decontaminate edge colour: remove the backdrop contribution so a dark theme shows no white fringe.
    a = np.clip(alpha, 1e-3, 1.0)[..., None]
    edge = (alpha < 0.98)[..., None] & in_zone[..., None]
    decon = np.clip((full - (1.0 - a) * bg.astype(np.float32)) / a, 0, 255)
    rgb = np.where(edge, decon, full)

    a_img = Image.fromarray((alpha * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(0.6))
    out = Image.fromarray(rgb.astype(np.uint8), mode="RGB").convert("RGBA")
    out.putalpha(a_img)
    bbox = a_img.point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        out = out.crop(bbox)
    return out, "cutout"


# ------------------------------------------------------------------------------------------------ composite
def _radial_glow(size: int, colour: Tuple[int, int, int], strength: float) -> Image.Image:
    small = 128
    yy, xx = np.mgrid[0:small, 0:small].astype(np.float32)
    cx, cy = small * 0.5, small * 0.58
    d = np.sqrt(((xx - cx) / (small * 0.62)) ** 2 + ((yy - cy) / (small * 0.62)) ** 2)
    a = np.clip(1.0 - d, 0.0, 1.0) ** 1.6 * strength
    layer = np.zeros((small, small, 4), dtype=np.uint8)
    layer[..., 0], layer[..., 1], layer[..., 2] = colour
    layer[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(layer, mode="RGBA").resize((size, size), Image.Resampling.BICUBIC)


def compose(product: Image.Image, theme_id: str, size: int, plate: bool = False) -> Image.Image:
    """Place `product` (RGBA cut-out, or an opaque photo when plate=True) on the theme's background."""
    theme = THEMES[normalize_theme(theme_id)]
    canvas = Image.new("RGBA", (size, size), theme.background + (255,))
    canvas.alpha_composite(_radial_glow(size, theme.glow, theme.glow_alpha))

    product = product.convert("RGBA")
    if plate:
        pad = max(2, size // 40)
        product = _on_plate(product, theme.plate, pad)
    box = int(size * 0.78)
    pw, ph = product.size
    s = min(box / pw, box / ph)
    nw, nh = max(1, int(pw * s)), max(1, int(ph * s))
    product = product.resize((nw, nh), Image.Resampling.LANCZOS)
    px, py = (size - nw) // 2, (size - nh) // 2 - int(size * 0.015)

    # Contact shadow: a blurred dark ellipse under the product (from the alpha silhouette for cut-outs).
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ell = Image.new("L", (size, size), 0)
    ew, eh = int(nw * 0.78), max(6, int(size * 0.045))
    ex, ey = (size - ew) // 2, py + nh - eh // 2
    ImageDraw.Draw(ell).ellipse([ex, ey, ex + ew, ey + eh], fill=int(255 * theme.shadow_alpha))
    ell = ell.filter(ImageFilter.GaussianBlur(max(3, size // 45)))
    shadow.putalpha(ell)
    canvas.alpha_composite(shadow)
    if not plate:
        drop = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        sil = Image.new("L", (size, size), 0)
        sil.paste(product.getchannel("A").point(lambda v: int(v * theme.shadow_alpha * 0.55)), (px + size // 90, py + size // 60))
        drop.putalpha(sil.filter(ImageFilter.GaussianBlur(max(3, size // 50))))
        canvas.alpha_composite(drop)
    canvas.alpha_composite(product, (px, py))
    return canvas.convert("RGB")


def _on_plate(img: Image.Image, colour: Tuple[int, int, int], pad: int) -> Image.Image:
    """A photo that could not be cut out sits on a rounded plate in a near-white tone so it still reads as intentional."""
    w, h = img.size
    plate = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    mask = Image.new("L", plate.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, plate.size[0] - 1, plate.size[1] - 1], radius=max(8, min(w, h) // 14), fill=255)
    base = Image.new("RGBA", plate.size, colour + (255,))
    plate = Image.composite(base, plate, mask)
    plate.alpha_composite(img, (pad, pad))
    r = Image.new("L", plate.size, 0)
    ImageDraw.Draw(r).rounded_rectangle([0, 0, plate.size[0] - 1, plate.size[1] - 1], radius=max(8, min(w, h) // 14), fill=255)
    plate.putalpha(ImageChops.multiply(plate.getchannel("A"), r))
    return plate


def stage_image_bytes(raw: bytes, theme: str = DEFAULT_THEME, size: int = DEFAULT_SIZE) -> Tuple[bytes, str]:
    """Synchronous core. Returns (webp bytes, method) where method is "cutout" or "plate:<reason>". Raises on unreadable input."""
    size = clamp_size(size)
    theme = normalize_theme(theme)
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        src = im.convert("RGBA")
    if src.getchannel("A").getextrema()[0] < 250:      # already has real transparency: use it as the cut-out
        bbox = src.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        cutout, method = (src.crop(bbox) if bbox else src), "cutout"
    else:
        cutout, method = cut_out(src.convert("RGB"))
    if cutout is None:
        photo = src.convert("RGB")
        if max(photo.size) > _WORK_DIM:
            photo.thumbnail((_WORK_DIM, _WORK_DIM), Image.Resampling.LANCZOS)
        out = compose(photo, theme, size, plate=True)
        method = f"plate:{method}"
    else:
        out = compose(cutout, theme, size, plate=False)
    buf = io.BytesIO()
    out.save(buf, format="WEBP", quality=90, method=4)
    return buf.getvalue(), method


# ------------------------------------------------------------------------------------------------ cache + background
def staged_dir(product_id: Optional[int]) -> Path:
    """DATA_DIR/products/<id>-<slug>/images/staged/ when the archive folder exists, else a shared fallback folder.

    The archive folder is never created here (its slug belongs to product_archive), so a product that is not archived
    yet uses DATA_DIR/image_staging/<id>/ instead.
    """
    from app.core.config import settings
    data = Path(settings.DATA_DIR)
    if product_id is not None:
        root = data / "products"
        prefix = f"{int(product_id)}-"
        if root.is_dir():
            for p in root.iterdir():
                if p.is_dir() and p.name.startswith(prefix):
                    return p / "images" / "staged"
        return data / "image_staging" / str(int(product_id))
    return data / "image_staging" / "shared"


def staged_path(url: str, product_id: Optional[int], theme: str, size: int) -> Path:
    key = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    return staged_dir(product_id) / f"{key}_{normalize_theme(theme)}_{clamp_size(size)}_{ALGORITHM_VERSION}.webp"


_IN_FLIGHT: Dict[str, "asyncio.Task[None]"] = {}
_FAILED: Dict[str, float] = {}
_FAIL_TTL_S = 600.0
_SEM: Optional[asyncio.Semaphore] = None
Fetcher = Callable[[str], Awaitable[Tuple[bytes, str]]]


def status_of(path: Path) -> str:
    key = str(path)
    if path.is_file():
        return "ready"
    if key in _IN_FLIGHT and not _IN_FLIGHT[key].done():
        return "pending"
    if time.time() - _FAILED.get(key, 0.0) < _FAIL_TTL_S:
        return "failed"
    return "none"


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


async def _run(path: Path, url: str, theme: str, size: int, fetch: Fetcher, product_id: Optional[int] = None) -> None:
    global _SEM
    if _SEM is None:
        _SEM = asyncio.Semaphore(2)
    try:
        async with _SEM:
            raw, _ctype = await fetch(url)
            data, method = await asyncio.to_thread(stage_image_bytes, raw, theme, size)
            await asyncio.to_thread(_write_atomic, path, data)
            try:      # additive archive hook: keep the original by hash and record the staged file in images/index.json (queued; never raises)
                from app.services import archive_hooks
                archive_hooks.note_staged_image(product_id, url, raw, _ctype, path)
            except Exception:
                logger.debug("archive image hook failed", exc_info=True)
            logger.info("staged %s (%s) -> %s", url[:80], method, path.name)
    except Exception as exc:
        _FAILED[str(path)] = time.time()
        logger.warning("image staging failed for %s: %s: %s", url[:80], type(exc).__name__, exc)
    finally:
        _IN_FLIGHT.pop(str(path), None)


def ensure_staged_async(url: str, product_id: Optional[int], theme: str, size: int, fetch: Fetcher) -> str:
    """Start (once) a background job for this picture and return its status immediately. Never waits for the work."""
    path = staged_path(url, product_id, theme, size)
    st = status_of(path)
    if st != "none":
        return st
    _IN_FLIGHT[str(path)] = asyncio.get_running_loop().create_task(_run(path, url, normalize_theme(theme), clamp_size(size), fetch, product_id))
    return "pending"
