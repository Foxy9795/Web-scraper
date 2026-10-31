"""Puts a product's FRONT picture first by looking at the pixels, not only the file name.

Stores order their pictures differently (Newegg's "-01" file is the back-of-box specs card, Amazon puts the box front first, others the back first), and file-name hints cannot
tell. A back-of-box / specs / label picture has two measurable traits: almost no colour (90th-percentile saturation under 0.20) and dense fine text edges (more than 9% of
pixels). Measured on the stored AMD Ryzen 7 7800X3D pictures: back card saturation p90 0.08 and edges 0.127; the three front shots saturation p90 0.99 and edges 0.05-0.07.

Only a CLEARLY text-heavy picture is moved behind the others; everything else keeps its order, and when every picture looks alike nothing moves.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
from typing import Dict, List, Optional

logger = logging.getLogger("pricehound.image_front_pick")

SAT_MAX = 0.20
EDGE_MIN = 0.09
CHECK_FIRST = 10      # the real photo can sit behind several banners


def image_metrics(img) -> Dict[str, float]:
    """Colourfulness and text-edge density of a picture (any PIL image), measured on a 160 px thumbnail."""
    import numpy as np
    a = np.asarray(img.convert("RGB").resize((160, 160))).astype("float32") / 255.0
    mx, mn = a.max(2), a.min(2)
    sat = np.where(mx > 0.05, (mx - mn) / np.maximum(mx, 1e-6), 0)
    lum = a.mean(2)
    gx = np.abs(np.diff(lum, axis=1))[:-1]
    gy = np.abs(np.diff(lum, axis=0))[:, :-1]
    fg = a.min(2) < 0.93                      # anything that is not near-white
    ys, xs = np.where(fg)
    fg_frac = float(fg.mean())
    aspect = (float(xs.max() - xs.min() + 1) / float(ys.max() - ys.min() + 1)) if len(xs) else 1.0
    return {"sat": float(sat.mean()), "sat_p90": float(np.percentile(sat, 90)), "edge": float((((gx + gy) > 0.25).mean())), "dark": float((lum < 0.35).mean()),
            "fg_frac": fg_frac, "aspect": aspect}


def is_good_photo(m: Dict[str, float]) -> bool:
    """A usable lead picture: a product photo on a white / plain background (the product covers 12-75% of the frame, so it is not a full-bleed banner or a speck) whose shape is not
    a sliver. Measured on the ASUS Dual RTX 5060 Ti: the side view of the port bracket is aspect 0.36 (a sliver, fill 0.28); the card + box photo is 0.92 (fill 0.47)."""
    if is_text_heavy(m):
        return False
    return 0.12 <= m.get("fg_frac", 1.0) <= 0.75 and 0.55 <= m.get("aspect", 1.0) <= 2.2


def is_text_heavy(m: Dict[str, float]) -> bool:
    """Not a product photo: (1) a back-of-box, specs or label card: nearly colourless and full of fine text; or (2) a marketing banner / brand-content tile (Amazon A+ content such as
    "SFF-Ready design", "Cooling", "Reliability"): a uniformly DARK, strongly coloured background (about 90% dark pixels, mean saturation over 0.55). Measured on the stored ASUS Prime
    RTX 5060 Ti pictures: the six banners are dark 0.89-0.96 / saturation 0.70-0.76; the two real photos on white are dark 0.33 / saturation 0.04."""
    if m["sat_p90"] < SAT_MAX and m["edge"] > EDGE_MIN and m.get("dark", 1.0) > 0.5:      # dark as well: a product photo on a white background (dark 0.33) can have 9-10% edges
        return True
    return m.get("dark", 0.0) > 0.88 and m["sat"] > 0.55


def front_first(urls: List[str], text_heavy: Dict[str, bool]) -> List[str]:
    """Stable order with the clearly text-heavy pictures moved behind the rest. Nothing changes when all (or none) of them are text-heavy."""
    flagged = [u for u in urls if text_heavy.get(u)]
    if not flagged or len(flagged) == len(urls):
        return list(urls)
    return [u for u in urls if not text_heavy.get(u)] + flagged


async def _metrics_of(url: str) -> Optional[Dict[str, float]]:
    try:
        from PIL import Image

        from app.api import image_proxy as ip
        from app.services.image_resolver import is_safe_url_host_async, is_valid_product_image_url, upgrade_cdn_image_url
        clean = upgrade_cdn_image_url(url.strip())
        if not is_valid_product_image_url(clean) or not await is_safe_url_host_async(clean):
            return None
        raw, ctype = await ip._fetch_image(clean)
        data, _out = await asyncio.to_thread(ip._shrink_to, raw, ctype, 320)
        return await asyncio.to_thread(lambda: image_metrics(Image.open(io.BytesIO(data))))
    except Exception:
        logger.debug("could not measure %s", url, exc_info=True)
        return None


async def ensure_front_first(product) -> bool:
    """Re-orders one product's stored gallery by the pixel rule and sets `image_url` to the first picture. True when something changed; the caller commits."""
    try:
        current = list(product.images_list or [])
    except Exception:
        current = []
    main = getattr(product, "image_url", None)
    if main and main not in current:
        current.append(main)
    if len(current) < 2:
        return False
    head = current[:CHECK_FIRST]
    results = await asyncio.gather(*[_metrics_of(u) for u in head])
    flags = {u: bool(m and is_text_heavy(m)) for u, m in zip(head, results)}
    good = {u: bool(m and is_good_photo(m)) for u, m in zip(head, results)}
    ordered = front_first(head, flags)
    if not good.get(ordered[0]) and any(good.values()):        # the lead is a banner, a sliver view or a lifestyle shot, and a clean product photo exists
        ordered = [u for u in ordered if good.get(u)] + [u for u in ordered if not good.get(u)]
    ordered = ordered + current[CHECK_FIRST:]
    if ordered == current[: len(ordered)] and (not main or main == ordered[0]):
        return False
    product.images = json.dumps(ordered)
    product.image_url = ordered[0]
    return True


_RECENT: Dict[int, float] = {}
RECHECK_SECONDS = 600


async def fix_product_in_background(product_id: int) -> None:
    """Right after a product is saved or re-read: its own session, the front picture first, committed. At most once per product every 10 minutes (a re-scrape of the same
    product must not download its pictures again and again). Never raises."""
    import time
    now = time.time()
    if now - _RECENT.get(product_id, 0) < RECHECK_SECONDS:
        return
    _RECENT[product_id] = now
    try:
        from app.core.database import AsyncSessionLocal
        from app.models.product import Product
        async with AsyncSessionLocal() as db:
            product = await db.get(Product, product_id)
            if product is not None and await ensure_front_first(product):
                await db.commit()
                logger.info("Front picture moved first for product %s", product_id)
    except Exception:
        logger.debug("front-picture fix skipped for product %s", product_id, exc_info=True)
