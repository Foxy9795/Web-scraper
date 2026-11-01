"""
A small local copy of the pages the owner's own browser sent to /extension/ingest, newest 60 only.

It exists so a wrong or missing price can be investigated and turned into a regression fixture from the real page, without asking the owner to save it again.
The files stay on this computer in the data directory (never uploaded, never part of the source tree); pages are rendered in the owner's own session,
so the folder can be deleted at any time without side effects. Writing is best-effort: a failure never affects the ingest.
"""
import hashlib
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import settings

logger = logging.getLogger("pricehound.page_archive")
KEEP_NEWEST = 120
PER_HOST = 10      # one busy store cannot push every other store's only copy out


def archive_rendered_page(url: str, html: str, outcome: str, root: Path = None, reason: str = None) -> None:
    try:
        from app.services.page_scrub import scrub_personal
        html = scrub_personal(html)         # the shopper's name, delivery PIN, session tokens and e-mail never reach the disk
        folder = Path(root) if root else Path(settings.data_path("extension_pages", ".keep")).parent
        folder.mkdir(parents=True, exist_ok=True)
        host = re.sub(r"[^a-z0-9.-]", "", (urlparse(url).hostname or "page").lower())[:60] or "page"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        digest = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()[:8]
        safe_outcome = re.sub(r"[^a-z0-9_]", "", outcome.lower())[:20] or "page"
        if any(f"_{host}_" in f.name and f.name.endswith(f"_{digest}.html") for f in folder.glob(f"*_{host}_*.html")):
            return      # the same page of the same store is already kept: no duplicate copy
        name = f"{stamp}_{host}_{safe_outcome}_{digest}.html"
        (folder / name).write_text(f"<!-- source: {url} -->\n{html}", encoding="utf-8", errors="ignore")
        try:      # index.jsonl: one line per saved page (the file name carries only the host), so a page can be found by address, outcome and reason
            import json
            with open(folder / "index.jsonl", "a", encoding="utf-8") as idx:
                idx.write(json.dumps({"file": name, "url": url[:500], "host": host, "outcome": safe_outcome, "reason": reason, "sha256_8": digest, "bytes": len(html), "saved_at": datetime.now(timezone.utc).isoformat()}) + "\n")
        except Exception:
            logger.debug("could not index an archived page", exc_info=True)
        pages = sorted(folder.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
        seen_per_host: dict = {}
        for page in pages:
            h = page.name.split("_")[1] if page.name.count("_") >= 3 else ""
            seen_per_host[h] = seen_per_host.get(h, 0) + 1
            if seen_per_host[h] > PER_HOST:
                page.unlink(missing_ok=True)
        for old in sorted(folder.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)[KEEP_NEWEST:]:
            old.unlink(missing_ok=True)
    except Exception:
        logger.debug("could not archive an ingested page", exc_info=True)
