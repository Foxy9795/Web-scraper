"""
Stores the server still fails on, and the product pages the owner's own browser should open for them.

Shared by `scripts/owner_browser_queue.py` (the printable queue and the score export) and `GET /extension/coverage-queue` (what the extension's
"open the stores that still fail" button reads). Pure file reading: the measured rows live in `backend/overnight_phase*.jsonl` and
`docs/coverage/triage/*.jsonl`, the pinned product pages in `docs/coverage/pinned_pages.json`. Nothing here touches the network.
"""
import json
import re
from pathlib import Path
from typing import Iterable, Optional

BACKEND = Path(__file__).resolve().parents[2]
ROOT = BACKEND.parent
COV = ROOT / "docs" / "coverage"

WORKING = frozenset({"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "OUT_OF_STOCK", "DOM_ONLY"})
# An out-of-stock reading proves nothing about the price extractor unless the page is known to be a listed product: it must be a genuine
# product-page URL and the page must have named the product. Anything else (a gift-card reload page, a bare "unavailable" shell) is not counted.
OOS = "OUT_OF_STOCK"
# registry key that differs from the host the store really serves from
ALIASES = {"shop.mango.com": "mango.com", "asics.co.in": "asics.com/in", "shop.panasonic.com": "panasonic.com", "marshall.com": "marshallheadphones.com"}
DISK_PINS = COV / "triage" / "disk_pins.json"
_ASSET_RE = re.compile(r"\.(?:jpe?g|png|webp|gif|svg|pdf|css|js|ico|xml)(?:$|[?#])", re.I)
_CDN_IMAGE_RE = re.compile(r"(?:^|[/,_])(?:f_auto|q_auto)(?:[,/_]|$)", re.I)
_NOT_A_PRODUCT_RE = re.compile(r"/(?:todays-deals|why-choose[^/]*|customer-service|contact-?us|kontakt[^/]*|s,kontakt[^/]*|dianpu)(?:/|$)|[/?&]promo_id=", re.I)
_TRACKING_KEYS = frozenset({"srsltid", "gclid", "fbclid", "wgexpiry", "wgu", "wgcampaign", "wgmid", "awc", "promo_id", "promo_name", "ranmid", "raneaid", "ransiteid", "cmpid", "icid"})


def latest_outcomes(backend: Path = BACKEND, cov: Path = COV) -> dict:
    """Latest measured outcome per registry domain: the three overnight phases, then triage re-measures in time order."""
    files = [backend / f"overnight_phase{i}.jsonl" for i in (1, 2, 3)]
    triage = cov / "triage"
    if triage.is_dir():
        files += sorted(triage.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    best: dict = {}
    for f in files:
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    if r.get("domain"):
                        best[r["domain"]] = r
    return best


def registry_domains() -> dict:
    from app.services.store_registry import CANONICAL_STORES
    return {s["domain"]: s for s in CANONICAL_STORES}


def oos_is_listed(row: dict) -> bool:
    """True when an OUT_OF_STOCK row rests on a page that is a real, named product listing."""
    from app.services.store_registry import is_genuine_product_pdp_url
    for p in row.get("pages", []):
        if p.get("class") == OOS and p.get("out_of_stock") and len((p.get("title") or "").strip()) >= 3 and is_genuine_product_pdp_url(p.get("url") or ""):
            return True
    return False


def is_working(row: Optional[dict]) -> bool:
    """A measured row counts as working. OUT_OF_STOCK counts only when the item is known to be listed (see oos_is_listed)."""
    if not row:
        return False
    outcome = row.get("outcome")
    if outcome == OOS:
        return oos_is_listed(row)
    return outcome in WORKING


def failing_stores(reg: Optional[dict] = None, best: Optional[dict] = None) -> list:
    reg = registry_domains() if reg is None else reg
    best = latest_outcomes() if best is None else best
    return [reg[d] for d in reg if d in best and not is_working(best[d])]


def clean_queue_url(url: str) -> Optional[str]:
    """A product address worth a person's time, or None. Strips affiliate/tracking parameters; refuses images, files, image-CDN hosts, other-purpose subdomains
    (pdf.), customer-service/promo pages. It only reads the address: nothing is fetched."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    host = parts.netloc.lower()
    if host.startswith(("pdf.", "media.", "images.", "img.", "static.", "cdn.")):
        return None
    if _ASSET_RE.search(parts.path) or _CDN_IMAGE_RE.search(url) or _NOT_A_PRODUCT_RE.search(parts.path + ("?" + parts.query if parts.query else "")):
        return None
    keep = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() not in _TRACKING_KEYS and not k.lower().startswith("utm_") and not (k.lower() == "p" and v.lower().startswith("webgains"))]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(keep), ""))


def load_pins(extra: Optional[Iterable[Path]] = None, cov: Path = COV) -> dict:
    """pinned_pages.json merged (at read time, nothing is written) with any extra {domain: [urls]} files; the main pins keep their order first."""
    pins: dict = {}
    sources = [cov / "pinned_pages.json"] + [Path(p) for p in (extra or [])]
    for src in sources:
        if not src.exists():
            continue
        data = json.loads(src.read_text(encoding="utf-8"))
        for domain, urls in data.items():
            merged = pins.setdefault(domain, [])
            for u in urls if isinstance(urls, list) else [urls]:
                u = clean_queue_url(u) if isinstance(u, str) else None
                if u and u not in merged:
                    merged.append(u)
    exclude_file = cov / "triage" / "queue_exclude.json"
    excluded = json.loads(exclude_file.read_text(encoding="utf-8")) if exclude_file.exists() else {}
    return {d: u for d, u in pins.items() if u and d not in excluded}


def queue_rows(extra_pins: Optional[Iterable[Path]] = None) -> list:
    """[(sort_key, domain, name, url, has_pin)] for every failing store, stores with a known product page first."""
    pins = load_pins(extra_pins)
    rows = []
    for s in failing_stores():
        d = s["domain"]
        has = bool(pins.get(d))
        url = pins[d][0] if has else "https://" + d.split("/")[0] + ("/" + d.split("/", 1)[1] if "/" in d else "/")
        rows.append((0 if has else 1, d, s["name"], url, has))
    rows.sort()
    return rows


def coverage_queue_items(limit: int = 50, per_store: int = 1) -> list:
    """Product pages (pinned only: a store's home page proves nothing) for the extension, one page per store first."""
    extra = [DISK_PINS] if DISK_PINS.exists() else []
    pins = load_pins(extra)
    items = []
    for s in failing_stores():
        for url in pins.get(s["domain"], [])[:per_store]:
            items.append({"domain": s["domain"], "name": s["name"], "url": url})
    return items[:limit]
