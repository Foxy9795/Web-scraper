"""
One command for the whole coverage round: measure every registered store, diagnose the failures, print the summary, and (with --push) send the results to git.

    python scripts/run_full_coverage.py [--concurrency 4] [--limit 0] [--push] [--fresh | --resume] [--dry-run]

Steps (each is its own script and can still be run alone):
  1. scripts/measure_store_coverage.py   -> backend/coverage.jsonl       (all registered stores; read-only GETs of public pages)
     --pins docs/coverage/pinned_pages.json: stores already pinned are measured on the SAME pages every round (before/after stay comparable);
     stores without pins are discovered and their pages are written back to that file
  2. scripts/diagnose_failures.py        -> docs/coverage/diagnosis.json + diagnostics.zip   (why each non-working store failed, with the real HTML)
  3. scripts/measure_store_coverage.py --summarize --diagnosis           (working / walled / unknown split)
  4. --push: git add + commit + push of those three files, so the next round of fixes can start from your real results

Default is --fresh: an existing coverage.jsonl is moved to coverage_old_<timestamp>.jsonl first, so every number comes from the CURRENT code.
--resume keeps it and measures only the stores it does not yet contain (use it to continue an interrupted run).
Do not run the PriceHound app at the same time.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
PY = sys.executable
COVERAGE = BACKEND / "coverage.jsonl"
PINS = ROOT / "docs" / "coverage" / "pinned_pages.json"
DIAGNOSIS = ROOT / "docs" / "coverage" / "diagnosis.json"
BUNDLE = ROOT / "docs" / "coverage" / "diagnostics.zip"


def commands(args) -> list:
    measure = [PY, "scripts/measure_store_coverage.py", "--out", str(COVERAGE), "--concurrency", str(args.concurrency), "--pins", str(PINS)]
    if args.limit:
        measure += ["--limit", str(args.limit)]
    return [
        ("1/3 measure every registered store", measure, BACKEND),
        ("2/3 diagnose the failures", [PY, "scripts/diagnose_failures.py", "--coverage", str(COVERAGE), "--out", str(DIAGNOSIS), "--bundle", str(BUNDLE), "--concurrency", str(min(args.concurrency, 8))], BACKEND),
        ("3/3 summary", [PY, "scripts/measure_store_coverage.py", "--summarize", str(COVERAGE), "--diagnosis", str(DIAGNOSIS)], BACKEND),
    ]


def git_steps(stamp: str) -> list:
    files = [str(COVERAGE), str(DIAGNOSIS), str(BUNDLE), str(PINS)]
    return [
        ["git", "add", "-f", *files],
        ["git", "commit", "-m", f"Coverage run and failure diagnosis ({stamp})"],
        ["git", "push", "origin", "master"],
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--concurrency", type=int, default=4, help="stores measured in parallel (default 4; keep it at 8 or below)")
    ap.add_argument("--limit", type=int, default=0, help="measure only the first N stores (a quick trial)")
    ap.add_argument("--push", action="store_true", help="commit and push the results when done")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--fresh", action="store_true", help="(default) move an existing coverage.jsonl aside and measure everything again")
    mode.add_argument("--resume", action="store_true", help="keep coverage.jsonl and measure only the missing stores")
    ap.add_argument("--dry-run", action="store_true", help="print what would run and change nothing")
    args = ap.parse_args()
    if not 1 <= args.concurrency <= 8:
        ap.error("--concurrency must be between 1 and 8")
    stamp = time.strftime("%Y-%m-%d %H:%M")

    if COVERAGE.exists() and not args.resume:
        backup = COVERAGE.with_name(f"coverage_old_{time.strftime('%Y%m%d_%H%M%S')}.jsonl")
        print(f"moving the old results aside: {COVERAGE.name} -> {backup.name}")
        if not args.dry_run:
            COVERAGE.rename(backup)

    for label, cmd, cwd in commands(args):
        print(f"\n=== {label} ===\n$ {' '.join(cmd)}", flush=True)
        if args.dry_run:
            continue
        if subprocess.run(cmd, cwd=cwd).returncode != 0:
            print(f"\nStep failed: {label}. Fix the error above, then run again with --resume to continue.")
            return 1

    if args.push:
        for cmd in git_steps(stamp):
            print(f"\n$ {' '.join(cmd)}", flush=True)
            if args.dry_run:
                continue
            if subprocess.run(cmd, cwd=ROOT).returncode != 0:
                print("\nThe git step failed. If the push was rejected: git pull origin master --rebase, then git push origin master.")
                return 1
        print("\n" + ("(dry run: nothing was pushed)" if args.dry_run else "Pushed. Tell Claude it is done."))
    elif not args.dry_run:
        print("\nDone. To send the results: python scripts/run_full_coverage.py --resume --push  (it will not re-measure), or run the git add/commit/push by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
