"""Keeps everything that is scraped, when the person turned that on (Settings -> Developer -> "Store all scraped data"; off by default).

`DATA_DIR/all_scraped/<YYYY-MM>/<domain>/records.jsonl` gets one JSON line per saved reading (every field the scraper produced); every page the browser extension sent is kept
as `<YYYYMMDD-HHMMSS>_<digest>.html.gz`. Nothing here is capped: the person asked for all of it, and the settings page says it grows without limit. Never raises, never blocks a scrape.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("pricehound.data_hoard")


def enabled() -> bool:
    try:
        from app.services import app_runtime
        return bool(app_runtime.load_settings()["store_all_data"])
    except Exception:
        return False


def _folder(domain: str) -> Path:
    from app.core.config import settings
    now = datetime.now(timezone.utc)
    safe = "".join(c for c in (domain or "unknown").lower() if c.isalnum() or c in ".-") or "unknown"
    folder = Path(settings.data_path("all_scraped", now.strftime("%Y-%m"), safe))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _plain(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        try:
            return _plain(value.to_dict())
        except Exception:
            pass
    if hasattr(value, "__dict__") and not isinstance(value, type):
        return {k: _plain(v) for k, v in vars(value).items() if not k.startswith("_")}
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_plain(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def note_record(url: str, domain: str, scraped_data: Any, layer: str) -> None:
    if not enabled():
        return
    try:
        line = {"saved_at": datetime.now(timezone.utc).isoformat(), "url": url, "domain": domain, "layer": layer, "data": _plain(scraped_data)}
        with open(_folder(domain) / "records.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception:
        logger.debug("could not keep the scraped record", exc_info=True)


def note_page(url: str, domain: str, html: str) -> None:
    if not enabled() or not html:
        return
    from app.services.page_scrub import scrub_personal
    html = scrub_personal(html)
    if not html:
        return
    try:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        with gzip.open(_folder(domain) / f"{stamp}_{digest}.html.gz", "wt", encoding="utf-8") as fh:
            fh.write(f"<!-- source: {url} -->\n{html}")
    except Exception:
        logger.debug("could not keep the scraped page", exc_info=True)


def note_search_page(search_id: str, domain: str, url: str, html: str) -> None:
    """The whole search page a store answered with (the normal archive keeps only the first 400 KB of the last 5 searches)."""
    if not enabled() or not html:
        return
    try:
        folder = _folder("searches") / "pages" / "".join(c for c in search_id if c.isalnum() or c in "._-")
        folder.mkdir(parents=True, exist_ok=True)
        safe = "".join(c for c in (domain or "unknown").lower() if c.isalnum() or c in ".-") or "unknown"
        with gzip.open(folder / f"{safe}.html.gz", "wt", encoding="utf-8") as fh:
            fh.write(f"<!-- source: {url} -->\n{html}")
    except Exception:
        logger.debug("could not keep the search page", exc_info=True)


def note_arrivals(domain: str, items: Any) -> None:
    """Every product a new-arrivals read of one store returned (the sweep itself keeps only the best few per store)."""
    if not enabled() or not items:
        return
    try:
        stamp = datetime.now(timezone.utc).isoformat()
        with open(_folder("new_arrivals") / f"{''.join(c for c in (domain or 'unknown').lower() if c.isalnum() or c in '.-')}.jsonl", "a", encoding="utf-8") as fh:
            for item in items:
                fh.write(json.dumps({"read_at": stamp, "domain": domain, "item": _plain(item)}, ensure_ascii=False) + "\n")
    except Exception:
        logger.debug("could not keep the new arrivals", exc_info=True)
