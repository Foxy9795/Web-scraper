"""
Product-page addresses for a store from public web archives (Wayback Machine, Common Crawl, OTX, URLScan) through Waymore.

A store that walls its sitemap, home page and search answers an archive lookup anyway, because the archives are other websites: this never contacts the
store. The addresses are only candidates: they still go through the URL rules, the page-type gate and the trust gate when they are scraped, and an archived
address that is gone today just fails there.

Waymore (github.com/xnl-h4ck3r/waymore, MIT) lives in the isolated tools environment, next to ``waymore.exe``; without it ``available()`` is False and the
caller skips this source. The domain is validated before it reaches the argument list (no shell is involved).
"""
import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import List, Optional

from app.scraper import binary_tools, sidecar

logger = logging.getLogger("pricehound.archive_discovery")
_DOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")
_EXE = "waymore.exe" if os.name == "nt" else "waymore"
_NOISE = re.compile(r"/akam/|/cdn-cgi/|/_next/|/wp-json/|\.(?:jpe?g|png|gif|svg|webp|css|js|json|xml|ico|woff2?|ttf|map|pdf|mp4)(?:\?|$)", re.I)


def waymore_path() -> Optional[str]:
    py = sidecar.tools_python()
    if not py:
        return None
    candidate = Path(py).parent / _EXE
    return str(candidate) if candidate.exists() else None


def available() -> bool:
    return waymore_path() is not None


def _clean(urls: List[str], host: str) -> List[str]:
    """Same-site, deduplicated, cleaned addresses (courlan drops tracking parameters, fragments and non-pages) with static assets removed."""
    try:
        from courlan import check_url
    except ImportError:   # courlan is declared in requirements.txt; a bare environment still gets the plain filter
        check_url = None
    seen, out = set(), []
    for raw in urls:
        url = raw.strip()
        if not url.startswith("http") or _NOISE.search(url):
            continue
        if check_url is not None:
            checked = check_url(url)
            if not checked:
                continue
            url = checked[0]
        netloc = re.sub(r"^https?://(www\.)?", "", url).split("/", 1)[0].lower()
        if not (netloc == host or netloc.endswith("." + host)):
            continue
        key = re.sub(r"^https?://(www\.)?", "", url.split("#", 1)[0]).rstrip("/").lower()   # www/non-www, http/https and #fragment are one address
        if key not in seen:
            seen.add(key)
            out.append(url)
    return out


def run_waymore(domain: str, limit: int, timeout: float) -> List[str]:
    exe = waymore_path()
    host = domain.split("/")[0].lower()
    if not exe or not _DOMAIN_RE.match(host):
        return []
    with tempfile.TemporaryDirectory(prefix="waymore_") as work:
        out_file = os.path.join(work, "urls.txt")
        # -mode U: URLs only (no archived page bodies). -l caps how many Wayback captures it asks for. The config file is written to the working directory.
        raw = binary_tools.run_blocking([exe, "-i", host, "-mode", "U", "-oU", out_file, "-l", str(limit)], timeout, cwd=work)
        del raw
        try:
            text = Path(out_file).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
    return _clean(text.splitlines(), host.removeprefix("www."))


async def archive_urls(domain: str, limit: int = 4000, timeout: float = 150) -> List[str]:
    """Candidate addresses from the archives (empty when Waymore is not installed, the lookup times out, or nothing was archived)."""
    if not available():
        return []
    try:
        return await asyncio.to_thread(run_waymore, domain, limit, timeout)
    except Exception as exc:   # an archive being down must never fail a measurement
        logger.info("archive lookup for %s failed: %s", domain, exc)
        return []
