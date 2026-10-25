"""
What is left after a run, grouped by cause, so the next step is chosen from data.

    python scripts/analyze_overnight.py [--files overnight_phase1.jsonl overnight_phase2.jsonl overnight_phase3.jsonl]

Reads the run's rows, the offline audit (false positives), the validator's wall list and the advisors' per-store evidence, and prints for every store that is not
clean: why (wall vendor / dead store / no shop / region redirect / wrong pin / page read but no price / unreachable) and how many such stores there are.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

WORKING = {"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "OUT_OF_STOCK"}


def load(files):
    rows = {}
    for f in files:
        path = BACKEND / f
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    rec["_file"] = f
                    rows[rec["domain"]] = rec
    return rows


def walled_by_saved_page(file: str, record: dict) -> bool:
    """True when a NO_PRICE store's saved pages (rows from before the harness labelled walls itself) were challenge / block / maintenance pages, not real pages."""
    from diagnose_failures import saved_html
    from app.scraper.wall_pages import wall_page_reason
    html_dir = BACKEND / (file + ".html")
    pages = [p for p in record.get("pages", []) if not p.get("price") and p.get("class") != "NOT_A_PRODUCT"]
    return bool(pages) and all(wall_page_reason(saved_html(html_dir, record["domain"], p["url"]) or "") for p in pages)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", default=["overnight_phase1.jsonl", "overnight_phase2.jsonl", "overnight_phase3.jsonl", "overnight_redo.jsonl"])
    args = ap.parse_args()
    from app.services.store_registry import CANONICAL_STORES
    rows = load(args.files)
    audit_file = BACKEND / "audit_overnight.json"
    audit = json.loads(audit_file.read_text(encoding="utf-8")) if audit_file.exists() else {}
    suspect = {d for d, r in audit.items() if set(r["flags"]) & {"LISTING_URL", "CURRENCY", "UNSTABLE"}}
    validated = json.loads((BACKEND / "validated_urls.json").read_text(encoding="utf-8")) if (BACKEND / "validated_urls.json").exists() else {}
    advisor = json.loads((ROOT / "docs" / "coverage" / "store_status_from_advisors.json").read_text(encoding="utf-8"))
    total = len(CANONICAL_STORES)
    groups = defaultdict(list)
    for s in CANONICAL_STORES:
        d = s["domain"]
        r = rows.get(d)
        if r is None:
            groups["not measured yet"].append(d)
            continue
        if r["outcome"] in WORKING and d not in suspect:
            groups["clean"].append(d)
            continue
        if d in suspect and r["outcome"] in WORKING:
            groups["price rejected by the audit (listing / currency / unstable)"].append(d)
            continue
        status = advisor.get(d, {}).get("class")
        failures = Counter(p.get("failure") for p in r.get("pages", []) if not p.get("price"))
        if status in ("DEAD", "NO_SHOP", "REGION_REDIRECT"):
            groups[f"not applicable: {status.lower()}"].append(d)
        elif r["outcome"] == "BLOCKED" or any(k in failures for k in ("CAPTCHA_TRIGGERED", "WAF_CHALLENGE_BLOCKED")):
            groups["walled"].append(d)
        elif r["outcome"] == "NO_PRICE" and walled_by_saved_page(r["_file"], r):
            groups["walled"].append(d)   # filed NO_PRICE by an older harness, but every page it read was a challenge / block / maintenance page
        elif r["outcome"] == "UNREACHABLE":
            groups["unreachable"].append(d)
        elif r["outcome"] == "NO_PRODUCT_FOUND":
            groups["no product page found"].append(d)
        elif r["outcome"] == "NO_PRICE":
            groups["real page read, no price" if failures.get("MISSING_DOM_SELECTOR") else "no price (timeouts / other)"].append(d)
        else:
            groups[f"other: {r['outcome']}"].append(d)
    print(f"{total} stores in the registry")
    for name, lst in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(lst):4d}  {name}")
    clean = len(groups["clean"])
    na = sum(len(v) for k, v in groups.items() if k.startswith("not applicable"))
    print(f"clean: {clean} = {100 * clean / total:.1f}% of {total}; {100 * clean / max(1, total - na):.1f}% of the {total - na} stores that sell online")
    for name in ("walled", "real page read, no price", "no product page found", "unreachable"):
        print(f"\n{name}: " + ", ".join(sorted(groups.get(name, []))[:60]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
