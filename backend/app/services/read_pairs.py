"""A running accuracy record: the server's reading of a page against the owner's own browser reading of the same listing.

When the extension reads a listing that the SERVER read within the last `MAX_GAP_HOURS`, the two prices are saved as one pair (`read_pairs/<YYYY-MM>.jsonl` in the data folder: domain, both prices,
currency, which layer the server used, the gap in hours, whether they agree). `summary()` turns the pairs into per-store agreement with a 95% Wilson interval, so the owner (and any reviewer)
sees how often the server's reading matched what a real browser showed, with no human labelling. It records only what both readings state; nothing is estimated and no store is contacted.

Agreement: same currency and prices within 1% (a store re-pricing between the two reads is counted as a disagreement too: the gap in hours is stored so a reviewer can discount long gaps).
"""
from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

logger = logging.getLogger("pricehound.read_pairs")

MAX_GAP_HOURS = 48
TOLERANCE = 0.01


def wilson(k: int, n: int, z: float = 1.96) -> List[float]:
    """95% Wilson score interval for k successes in n trials, in percent."""
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0.0, centre - half), 1), round(100 * min(1.0, centre + half), 1)]


def agrees(server_price: float, browser_price: float, server_currency: Optional[str], browser_currency: Optional[str]) -> bool:
    if server_currency and browser_currency and server_currency.upper() != browser_currency.upper():
        return False
    if server_price <= 0 or browser_price <= 0:
        return False
    return abs(server_price - browser_price) / max(server_price, browser_price) <= TOLERANCE


def _folder() -> Path:
    from app.core.config import settings
    return Path(settings.data_path("read_pairs", ".keep")).parent


def note_pair(domain: str, url: str, server_price: Optional[float], server_currency: Optional[str], server_layer: Optional[str], server_read_at: Optional[datetime],
              browser_price: Optional[float], browser_currency: Optional[str], now: Optional[datetime] = None) -> Optional[dict]:
    """Saves one pair when the server's reading is recent enough to compare; returns the saved row (None when nothing was saved). Never raises."""
    try:
        if not server_price or not browser_price or not server_read_at:
            return None
        now = now or datetime.now(timezone.utc)
        if server_read_at.tzinfo is None:
            server_read_at = server_read_at.replace(tzinfo=timezone.utc)
        gap = (now - server_read_at).total_seconds() / 3600.0
        if gap < 0 or gap > MAX_GAP_HOURS:
            return None
        row = {"at": now.isoformat(timespec="seconds"), "domain": (domain or "").lower(), "url": url, "server_price": float(server_price), "browser_price": float(browser_price),
               "server_currency": server_currency, "browser_currency": browser_currency, "server_layer": server_layer, "gap_hours": round(gap, 1),
               "agree": agrees(float(server_price), float(browser_price), server_currency, browser_currency)}
        with open(_folder() / f"{now:%Y-%m}.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:
        logger.debug("read pair not saved", exc_info=True)
        return None


def load_pairs(folder: Optional[Path] = None) -> List[dict]:
    rows: List[dict] = []
    for path in sorted((folder or _folder()).glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def summarize(rows: Iterable[dict]) -> dict:
    """Overall and per-store agreement with 95% intervals; stores with fewer than 3 pairs are listed but marked too few."""
    by_store: Dict[str, List[bool]] = defaultdict(list)
    layers: Dict[str, List[bool]] = defaultdict(list)
    for r in rows:
        by_store[r.get("domain") or "?"].append(bool(r.get("agree")))
        layers[r.get("server_layer") or "?"].append(bool(r.get("agree")))
    total = sum(len(v) for v in by_store.values())
    agree = sum(sum(v) for v in by_store.values())

    def line(vals: List[bool]) -> dict:
        n, k = len(vals), sum(vals)
        return {"pairs": n, "agree": k, "agree_pct": round(100 * k / n, 1) if n else None, "ci95_pct": wilson(k, n), "too_few": n < 3}

    return {"pairs": total, "agree": agree, "agree_pct": round(100 * agree / total, 1) if total else None, "ci95_pct": wilson(agree, total),
            "stores": {d: line(v) for d, v in sorted(by_store.items(), key=lambda kv: (sum(kv[1]) / len(kv[1]), -len(kv[1])))},
            "by_server_layer": {d: line(v) for d, v in sorted(layers.items())},
            "note": f"Same currency and prices within {int(TOLERANCE * 100)}%; server read within {MAX_GAP_HOURS} h of the browser read. A re-pricing in between counts as a disagreement."}
