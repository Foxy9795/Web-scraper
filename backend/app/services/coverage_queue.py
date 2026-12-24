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


_GENERIC_TITLE_RE = re.compile(r"sorry|unavailable|access denied|not found|page not available|buy online|buy groceries|free shipping|% off|up to \d+%|advent calendar|new arrivals|gift guide", re.I)
_OOS_PROMO_SLUG_RE = re.compile(r"(?:^|[-_/])(?:discount|discounts|offers?|sale|deals?|promo|promotions?|advent|calendars?|collections?|new-arrivals|brands?|designers?)(?:[-_.]|$)", re.I)


def _words(text: str) -> set:
    return {w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(w) >= 3 or any(c.isdigit() for c in w)}


def oos_page_is_a_product(url: str, title: str) -> bool:
    """
    An out-of-stock reading proves the scraper works only when the page is a product page: its title shares a word with the product named in the address, and it is not a
    promo / category / error page ("We're sorry! The site is currently unavailable", "UP TO 40% OFF FOR MILITARY MEMBERS", "Buy Online"). Amazon product addresses carry
    no product name (an ASIN), so only the title tests apply to them.
    """
    from urllib.parse import urlsplit
    title = (title or "").strip()
    if len(title) < 3 or _GENERIC_TITLE_RE.search(title):
        return False
    if "!" in title or len(title.split()) > 30:
        return False      # a marketing sentence ("Shop and save on everything you need ... !"), not a product name
    parts = urlsplit(url or "")
    segments = [s for s in parts.path.split("/") if s]
    if not segments:
        return False
    if "amazon." in parts.netloc.lower():
        return True
    if _OOS_PROMO_SLUG_RE.search("/".join(segments[-2:])):
        return False
    url_words = _words(" ".join(re.sub(r"\.(?:html?|php|aspx?)$", "", s, flags=re.I).replace("_", "-") for s in segments[-3:]))
    if url_words & _words(title):
        return True
    # an address that is only an id or a part code ("/p/000000000000661013", "957-15431P-101"): the title itself must read like a product name
    named = [s for s in segments[-2:] if len(re.findall(r"[A-Za-z]{4,}", s)) >= 2]
    return not named and len(title) >= 12 and len(title.split()) >= 3


def oos_is_listed(row: dict) -> bool:
    """True when an OUT_OF_STOCK row rests on a page that is a real, named product listing."""
    from app.services.store_registry import is_genuine_product_pdp_url
    for p in row.get("pages", []):
        if p.get("class") == OOS and p.get("out_of_stock") and is_genuine_product_pdp_url(p.get("url") or "") and oos_page_is_a_product(p.get("url") or "", p.get("title") or ""):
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
    from app.services.store_registry import ikea_reshop_offer_fragment
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(keep), ikea_reshop_offer_fragment(parts)))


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
