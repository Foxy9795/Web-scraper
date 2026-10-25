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
KEEP_NEWEST = 60


def archive_rendered_page(url: str, html: str, outcome: str, root: Path = None) -> None:
    try:
        folder = Path(root) if root else Path(settings.data_path("extension_pages", ".keep")).parent
        folder.mkdir(parents=True, exist_ok=True)
        host = re.sub(r"[^a-z0-9.-]", "", (urlparse(url).hostname or "page").lower())[:60] or "page"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        digest = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()[:8]
        safe_outcome = re.sub(r"[^a-z0-9_]", "", outcome.lower())[:20] or "page"
        (folder / f"{stamp}_{host}_{safe_outcome}_{digest}.html").write_text(f"<!-- source: {url} -->\n{html}", encoding="utf-8", errors="ignore")
        for old in sorted(folder.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)[KEEP_NEWEST:]:
            old.unlink(missing_ok=True)
    except Exception:
        logger.debug("could not archive an ingested page", exc_info=True)
