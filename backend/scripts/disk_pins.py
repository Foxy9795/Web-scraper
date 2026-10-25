"""
Vet the product addresses already on disk for the stores that still fail, OFFLINE, and write the real product pages to docs/coverage/triage/disk_pins.json.

    python scripts/disk_pins.py [--out ../docs/coverage/triage/disk_pins.json] [--report ../docs/coverage/triage/disk_pins_report.md] [--per-store 3]

Sources (all local files, nothing is fetched): docs/coverage/archive_candidates.json, agent_*_pins.json, triage/walled_pdp_candidates.json,
triage/*pins*.json. For every store whose latest measured outcome is not working, the addresses never tried (not in pinned_pages.json and not a page
any measured run already attempted) go through: tracking-parameter stripping (srsltid, utm_*, gclid ...), the store's own host only, the store's own market
(`locale_reason`), `choose_candidates` (address-shape sampling, listing families and junk dropped), `is_genuine_product_pdp_url` and a few more
non-product shapes (store locators, gift cards, help/blog pages). pinned_pages.json is NOT modified: the queue reads this file at read time
(`owner_browser_queue.py queue --extra-pins`, `GET /extension/coverage-queue`).
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
COV = BACKEND.parent / "docs" / "coverage"

from app.scraper.page_type import url_declares_product  # noqa: E402
from app.services.coverage_queue import failing_stores, latest_outcomes, load_pins  # noqa: E402
from app.services.store_registry import is_genuine_product_pdp_url  # noqa: E402
from measure_store_coverage import _COUNTRY_OF, _NOT_A_GOOD_RE, choose_candidates, locale_reason, non_product_url_reason  # noqa: E402

TRACKING_PARAMS = {"srsltid", "gclid", "gclsrc", "dclid", "fbclid", "msclkid", "yclid", "mc_cid", "mc_eid", "igshid", "_ga", "_gl", "ref", "ref_", "referrer", "cmpid",
                   "cm_mmc", "cm_sp", "affid", "affiliate", "aff", "irclickid", "ranmid", "raneaid", "ransiteid", "cjevent", "cjdata", "awc", "promo_id", "campaign", "emid", "apid", "cmt", "lan", "d_id", "uls_trackid", "tracking_id", "pdp_filters", "search_layout", "storeid", "landing", "forceinapp", "from"}
TRACKING_PREFIXES = ("utm_", "pd_rd_", "pf_rd_", "mkt_", "ga_", "wt.", "adobe_", "matt_", "cq_", "reco_", "polycard", "cm_")
# shapes that are never a product page with a price of its own
_JUNK_PATH_RE = re.compile(
    r"(?:^|/)(?:store-?locator|stores?|find-a-store|locations?|dealers?|gift-?cards?|e-?gift|giftcard|help|support|faq|about|contact|careers|blog|news|stories|"
    r"articles?|guides?|buying-guide|sitemap|returns?|shipping|privacy|terms|login|signin|register|account|cart|checkout|wishlist|compare|affiliate|press|"
    r"assistance|customer-service|how-to|inspiration|lookbook|brands?|designers?|deals|sale|outlet|l|vc|cat|universal-link|cdn-cgi|challenge-platform|marketplace|seller|sellers|emailpopup|onlineinvoices|invoices?)(?:/|\.|$)"
    r"|gutschein|geschenk|cadeaubon|carte-?cadeau|tarjeta-?regalo|regalo|voucher", re.I)
# a subdomain is part of the store's own shop only when it is one of these (or the registry domain itself starts with it): `japan.`, `eg.`, `casa.`, `tiendas.`,
# `keepthebeat.` and brand sub-sites are other markets, classifieds or campaigns
_SHOP_SUBDOMAINS = {"www", "shop", "store", "m", "us", "en", "ca", "uk"}


def clean_url(url: str) -> str:
    """Strip tracking parameters and the fragment. Parameters that select a variant (`variant`, `skuid`, `color`, `size`) stay."""
    p = urlparse(url.strip())
    keep = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
            if k.lower() not in TRACKING_PARAMS and not k.lower().startswith(TRACKING_PREFIXES)]
    return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(keep), ""))


def _base_host(domain: str) -> str:
    return domain.split("/")[0].lower().removeprefix("www.")


def on_store_host(url: str, domain: str) -> bool:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    base = _base_host(domain)
    return host == base or host.endswith("." + base)


def drop_reason(url: str, domain: str):
    """Why the address is not a vetted product page for this store, or None."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.netloc:
        return "not an http(s) address"
    if not on_store_host(url, domain):
        return "another host (not the store's own)"
    path = p.path or "/"
    if path.rstrip("/") == "":
        return "home page"
    host = (p.hostname or "").lower()
    base = _base_host(domain)
    if host != base and host.removesuffix("." + base).split(".")[-1] not in _SHOP_SUBDOMAINS | {base.split(".")[0]} and not base.startswith(host.split(".")[0] + "."):
        return f"sub-site / other market ({host})"
    if "%26" in path or "srcref" in path.lower():
        return "tracking redirect pasted into the address"
    if re.search(r"(?:^|[?&])(?:sort|f%5b%5d|f\[\]|filter|type=list|page)=", "?" + p.query.lower()):
        return "filtered / sorted listing"
    if path.endswith("-") or re.search(r"/[a-z0-9]{1,3}-?$", path.lower()) and path.count("/") > 3 and not re.search(r"\d", path.rsplit("/", 1)[-1]):
        return "truncated address"
    country = _COUNTRY_OF.get(domain, "GLOBAL")
    loc = locale_reason(url, country)
    if loc:
        return f"other market ({loc})"
    if _NOT_A_GOOD_RE.search(path):
        return "gift card / protection plan"
    if _JUNK_PATH_RE.search(path):
        return "locator / help / editorial / listing section"
    reason = non_product_url_reason(url, f"https://{_base_host(domain)}")
    if reason:
        return reason
    if re.fullmatch(r"\d{1,4}", path.rstrip("/").rsplit("/", 1)[-1]):
        return "last segment is a short number, not a product id"
    if "%23" in path or "/akam/" in path:
        return "fragment / Akamai path"
    if not is_genuine_product_pdp_url(url):
        return "not a product-page address (is_genuine_product_pdp_url)"
    return None


def source_files() -> list:
    names = ["archive_candidates.json"] + sorted(p.name for p in COV.glob("agent_*_pins.json"))
    files = [COV / n for n in names]
    triage = COV / "triage"
    files += [triage / "walled_pdp_candidates.json"] + sorted(p for p in triage.glob("*pins*.json") if p.name != "disk_pins.json")
    return [f for f in files if f.exists()]


def attempted_urls() -> set:
    """Every address a measured run already tried (pins included): not 'never tried'."""
    seen = {clean_url(u) for urls in load_pins().values() for u in urls}
    for row in latest_outcomes().values():
        seen.update(clean_url(p["url"]) for p in row.get("pages", []) if p.get("url"))
    return seen


def vet(per_store: int = 3):
    failing = {s["domain"]: s for s in failing_stores()}
    tried = attempted_urls()
    raw = defaultdict(list)
    for f in source_files():
        for domain, urls in json.loads(f.read_text(encoding="utf-8")).items():
            if domain in failing and isinstance(urls, list):
                raw[domain] += [(u, f.name) for u in urls if isinstance(u, str)]
    pins, report = {}, {}
    for domain in sorted(raw):
        dropped, ok, seen = [], [], set()
        for url, src in raw[domain]:
            cleaned = clean_url(url).replace("http://", "https://", 1)   # archive addresses are often http
            if cleaned in seen:
                continue
            seen.add(cleaned)
            if cleaned in tried:
                dropped.append((cleaned, "already tried by a measured run / already pinned"))
                continue
            reason = drop_reason(cleaned, domain)
            (dropped.append((cleaned, reason)) if reason else ok.append(cleaned))
        # strongest evidence first: the URL itself names a product id, then everything choose_candidates keeps
        chosen = choose_candidates(ok, domain, limit=max(per_store * 3, per_store)) if ok else []
        chosen = sorted(chosen, key=lambda u: not url_declares_product(u))[:per_store]
        for u in ok:
            if u not in chosen:
                dropped.append((u, "not selected (address-shape sampling / per-store limit)"))
        if chosen:
            pins[domain] = chosen
        report[domain] = {"chosen": chosen, "dropped": dropped, "candidates": len(seen)}
    return pins, report


def write_report(path: Path, report: dict) -> None:
    lines = ["# Product addresses found on disk for failing stores (vetted offline, never fetched)", "",
             "`disk_pins.json` holds the chosen addresses; nothing was merged into `pinned_pages.json`. Dropped addresses are listed with the reason.", ""]
    with_pins = sum(1 for r in report.values() if r["chosen"])
    lines.append(f"{len(report)} failing stores had candidate addresses on disk; {with_pins} have at least one vetted product page.")
    for domain, r in sorted(report.items()):
        lines += ["", f"## {domain}  ({r['candidates']} distinct candidates, {len(r['chosen'])} chosen)"]
        lines += [f"- chosen: {u}" for u in r["chosen"]] or ["- chosen: none"]
        reasons = defaultdict(list)
        for u, why in r["dropped"]:
            reasons[why].append(u)
        for why, urls in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
            lines.append(f"- dropped {len(urls)}: {why}" + (f" (e.g. {urls[0][:110]})" if urls else ""))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(COV / "triage" / "disk_pins.json"))
    ap.add_argument("--report", default=str(COV / "triage" / "disk_pins_report.md"))
    ap.add_argument("--per-store", type=int, default=3)
    a = ap.parse_args()
    pins, report = vet(a.per_store)
    Path(a.out).write_text(json.dumps(pins, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_report(Path(a.report), report)
    print(f"{len(pins)} stores with vetted product pages ({sum(len(v) for v in pins.values())} addresses) -> {a.out}; report -> {a.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
