"""
Current per-store coverage state: later measurement files override earlier ones for the same domain.

    python scripts/coverage_state.py                      # summary of the merged state
    python scripts/coverage_state.py --list NO_PRICE      # domains in one class
    python scripts/coverage_state.py --write merged.jsonl # write the merged state

Files are read in the order given in ORDER (oldest first); add a new file to the end after each re-measurement.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COVERAGE = ROOT / "docs" / "coverage"
TARGETS = ROOT / "docs" / "TARGET_STORES.json"
ORDER = ["targets_after.jsonl", "targets_amazon_storefronts.jsonl", "targets_no_price_rerun.jsonl", "targets_round3.jsonl", "targets_round4.jsonl", "targets_round5.jsonl", "targets_round6.jsonl", "targets_round7.jsonl", "targets_round8.jsonl", "targets_round9.jsonl", "targets_round10.jsonl", "targets_round11.jsonl", "targets_round12.jsonl", "targets_round13.jsonl", "targets_round14.jsonl", "targets_round15.jsonl", "targets_round16_gains.jsonl", "targets_round19_verified.jsonl"]
WORKING = {"VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "OUT_OF_STOCK"}


def merged(extra=()):
    current = {}
    for name in list(ORDER) + list(extra):
        path = COVERAGE / name
        if not path.exists():
            continue
        for line in path.open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                # re-score with the current classes: a DOM price that the page's own meta/microdata stated identically is corroborated
                if row.get("outcome") == "DOM_ONLY" and any(p.get("corroboration") == "agree" and p.get("price") for p in row.get("pages", [])):
                    row["outcome"] = "DOM_CORROBORATED"
                current[row["domain"]] = row
    targets = json.loads(TARGETS.read_text(encoding="utf-8"))["stores"]
    return [{**current[t["domain"]], "group": t.get("group")} for t in targets if t["domain"] in current], targets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", default="")
    ap.add_argument("--write", default="")
    ap.add_argument("--extra", default="", help="comma-separated extra files (newest last)")
    args = ap.parse_args()
    rows, targets = merged([e for e in args.extra.split(",") if e])
    if args.list:
        print(" ".join(r["domain"] for r in rows if r["outcome"] == args.list))
        return
    if args.write:
        with open(args.write, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    counts = Counter(r["outcome"] for r in rows)
    working = sum(counts[k] for k in WORKING)
    print(f"measured {len(rows)} of {len(targets)} target stores")
    for k, v in counts.most_common():
        print(f"  {k:17} {v}")
    print(f"working: {working} ({100 * working / max(1, len(targets)):.1f}%)")
    for g in ("IN", "US", "WORLD"):
        grp = [r for r in rows if r.get("group") == g]
        ok = sum(1 for r in grp if r["outcome"] in WORKING)
        print(f"  {g:5} {ok}/{len(grp)}")


if __name__ == "__main__":
    main()
