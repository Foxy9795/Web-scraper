"""
Offline audit of the pages a coverage run counted as "working": no request is sent anywhere, it only re-reads the measurement files.

    python scripts/audit_measured_pages.py [--files a.jsonl b.jsonl ...] [--out audit.json]

A store that returned a price can still be wrong for reasons the run itself cannot see. This flags, per store:
  LISTING_URL    the priced page's address looks like a category / collection / brand / search page (a price from a tile of a listing is not the product's)
  CURRENCY       the price's currency is not the store's expected currency for its country domain (a USD label on a .de shop, INR on a US shop seen from India)
  UNSTABLE       the same address was priced twice with different values (more than 5% apart): one of the readings is not the product's price
  SINGLE_SOURCE  the only evidence is a price read from visible markup, no structured data and no agreeing signal (DOM_ONLY)
The later files win when a store appears in several. The verdicts feed the "honest working count": SUSPECT stores are reported separately from clean ones.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.services.currency import infer_currency_from_domain_or_text  # noqa: E402
from app.scraper.trust import is_listing_url  # noqa: E402

WORKING = {"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY"}
DEFAULT_FILES = ["coverage.jsonl", "coverage_rerun1.jsonl", "coverage_blocked_tools.jsonl", "coverage_blocked_v2.jsonl"]
def looks_like_listing(url: str) -> bool:
    """The trust gate's own rule (`trust.is_listing_url`): the audit and the scraper must agree on what a listing page is."""
    return is_listing_url(url)


EXPECTED = {"co.uk": "GBP", "de": "EUR", "fr": "EUR", "es": "EUR", "it": "EUR", "nl": "EUR", "be": "EUR", "com.au": "AUD", "co.jp": "JPY", "jp": "JPY", "in": "INR",
            "ca": "CAD", "co.kr": "KRW", "com.br": "BRL", "pl": "PLN", "se": "SEK", "no": "NOK", "dk": "DKK", "ch": "CHF", "cz": "CZK"}


def load(paths):
    rows = {}
    for p in paths:
        path = BACKEND / p
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    rows.setdefault(rec["domain"], []).append((p, rec))
    return rows


def expected_currency(domain: str):
    host = domain.split("/")[0].lower().removeprefix("www.")
    for suffix, cur in sorted(EXPECTED.items(), key=lambda kv: -len(kv[0])):
        if host.endswith("." + suffix):
            return cur
    return None


def audit(rows):
    out = {}
    for domain, runs in rows.items():
        latest_file, latest = runs[-1]
        # the best record across runs (a later run can be worse): any run that priced it
        priced_runs = [(f, r) for f, r in runs if r.get("outcome") in WORKING]
        if not priced_runs:
            continue
        flags, details = [], []
        seen = defaultdict(list)
        for f, r in runs:
            for p in r.get("pages", []):
                if p.get("price"):
                    seen[p["url"]].append(p["price"])
        for f, r in priced_runs[-1:]:
            for p in r.get("pages", []):
                if not p.get("price"):
                    continue
                if looks_like_listing(p["url"]):
                    flags.append("LISTING_URL"); details.append(p["url"][:110])
                want = expected_currency(domain)
                cur = (p.get("currency") or "").upper()
                if want and cur and cur != want and want != "EUR" or (want == "EUR" and cur and cur not in ("EUR", "CHF")):
                    flags.append("CURRENCY"); details.append(f"{cur} on a {want} store")
            best_rec = priced_runs[-1][1]
            if best_rec["outcome"] == "DOM_ONLY":
                flags.append("SINGLE_SOURCE")
        for url, prices in seen.items():
            if len(prices) > 1 and (max(prices) - min(prices)) / max(prices) > 0.05:
                flags.append("UNSTABLE"); details.append(f"{url[:80]} {prices}")
        out[domain] = {"outcome": priced_runs[-1][1]["outcome"], "flags": sorted(set(flags)), "details": details[:3]}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", default=DEFAULT_FILES)
    ap.add_argument("--out", default="audit_measured_pages.json")
    args = ap.parse_args()
    result = audit(load(args.files))
    (BACKEND / args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    strong = {d: r for d, r in result.items() if set(r["flags"]) & {"LISTING_URL", "CURRENCY", "UNSTABLE"}}
    print(f"{len(result)} stores with a price in at least one run")
    print("flag counts:", dict(Counter(f for r in result.values() for f in r["flags"])))
    print(f"suspect (listing page / wrong currency / unstable): {len(strong)}; clean: {len(result) - len(strong)}")
    for d, r in sorted(strong.items()):
        print(f"  {d:<28} {r['outcome']:<16} {','.join(r['flags']):<28} {r['details'][:1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
