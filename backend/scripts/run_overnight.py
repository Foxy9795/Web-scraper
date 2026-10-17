"""
The careful full run: all 850 stores in three phases, each at the pace its stores can take, with ban detection and an honest final tally.

    python scripts/run_overnight.py [--phase 1,2,3] [--chunk 40] [--dry-run] [--no-merge-pins]

Phases (the order exists to touch walled stores least, and last):
  1  stores that returned a clean price in an earlier run          concurrency 5   (mostly plain HTTP)
  2  other stores that are not on the validated WALL list          concurrency 3   (re-discovery with cleaned / agent-verified pins)
  3  stores on the WALL list                                       concurrency 2   (headless browsers only, long timeouts)
Each phase runs scripts/measure_store_coverage.py in chunks (a fresh process per chunk, resumable: re-running the same command continues).
Ban detection: after each chunk of phase 1 the share of stores that were priced before and are BLOCKED now is checked. Above 40% the run pauses 30 minutes
and retries the chunk once; if it happens again the phase stops and says so (the network, not the scraper, is the likely cause).
At the end: the audit (scripts/audit_measured_pages.py) removes false positives, and docs/coverage/overnight_summary.md states the honest count.
Nothing is pushed anywhere.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
PY = sys.executable
PINS = ROOT / "docs" / "coverage" / "pinned_pages.json"
AGENT_PIN_FILES = ["agent_haiku_pins.json", "agent_sonnet_pins.json", "agent_opus_pins.json"]
WORKING = {"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "OUT_OF_STOCK"}
EARLIER = ["coverage.jsonl", "coverage_rerun1.jsonl", "coverage_blocked_tools.jsonl", "coverage_blocked_v2.jsonl", "coverage_wall_ip2.jsonl"]
LOG = BACKEND / "overnight_run.log"
OUT = {1: BACKEND / "overnight_phase1.jsonl", 2: BACKEND / "overnight_phase2.jsonl", 3: BACKEND / "overnight_phase3.jsonl"}
CONCURRENCY = {1: 5, 2: 3, 3: 2}
ATTEMPTS = {1: 4, 2: 3, 3: 2}   # pages tried per store: a failing store otherwise costs half an hour, and the walled ones are decided after two walled pages anyway
# Headless only (the owner's rule: windowed browsers cost too much compute). Nothing here switches BROWSER_HEADED on.
PHASE_ENV: dict = {}


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_jsonl(path: Path) -> dict:
    rows = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue   # a line another process is still writing
                rows[rec["domain"]] = rec
    return rows


def best_earlier() -> dict:
    best = {}
    for name in EARLIER:
        for domain, rec in load_jsonl(BACKEND / name).items():
            if domain not in best or rec["outcome"] in WORKING:
                best[domain] = rec
    return best


def merge_agent_pins() -> int:
    """Pages the advisors verified live replace the pin of any store that did not work before (a working store keeps the page that priced)."""
    pins = json.loads(PINS.read_text(encoding="utf-8")) if PINS.exists() else {}
    best = best_earlier()
    changed = 0
    audit_path = BACKEND / "audit_measured_pages.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}
    suspect = {d for d, r in audit.items() if set(r["flags"]) & {"LISTING_URL", "CURRENCY", "UNSTABLE"}}   # priced on a listing page: not really working
    for name in AGENT_PIN_FILES:
        path = ROOT / "docs" / "coverage" / name
        if not path.exists():
            continue
        for domain, urls in json.loads(path.read_text(encoding="utf-8")).items():
            if urls and (best.get(domain, {}).get("outcome") not in WORKING or domain in suspect):
                pins[domain] = list(dict.fromkeys(urls))[:4]
                changed += 1
    PINS.write_text(json.dumps(pins, indent=1, ensure_ascii=False), encoding="utf-8")
    return changed


def plan() -> dict:
    from app.services.store_registry import CANONICAL_STORES
    best = best_earlier()
    audit_path = BACKEND / "audit_measured_pages.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}
    suspect = {d for d, r in audit.items() if set(r["flags"]) & {"LISTING_URL", "CURRENCY", "UNSTABLE"}}
    walls_path = BACKEND / "validated_urls.json"
    wall = set()
    if walls_path.exists():
        wall = {d for d, r in json.loads(walls_path.read_text(encoding="utf-8")).items() if r.get("home_verdict") == "WALL" or r.get("verdict") == "WALL"}
    p1, p2, p3 = [], [], []
    for s in CANONICAL_STORES:
        d = s["domain"]
        if best.get(d, {}).get("outcome") in WORKING and d not in suspect:
            p1.append(d)
        elif d in wall:
            p3.append(d)
        else:
            p2.append(d)
    return {1: p1, 2: p2, 3: p3}


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        else:
            proc.kill()
    except Exception:
        pass


def run_chunk(domains: list, out: Path, concurrency: int, env_extra: dict = None, max_products: int = 2, attempts: int = 4) -> None:
    cmd = [PY, "-X", "utf8", str(BACKEND / "scripts" / "measure_store_coverage.py"), "--out", str(out), "--concurrency", str(concurrency),
           "--pins", str(PINS), "--domains", ",".join(domains)] + (["--max-products", "1"] if max_products == 1 else []) + ["--max-attempts", str(attempts)]
    env = {**os.environ, **(env_extra or {})}
    log_file = open(BACKEND / "overnight_chunk.log", "a", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=str(BACKEND), env=env, stdout=log_file, stderr=subprocess.STDOUT)
    complete_since = None
    last_progress = time.time()
    seen = 0
    while proc.poll() is None:
        time.sleep(15)
        rows = load_jsonl(out)
        done = sum(1 for d in domains if d in rows)
        if done != seen:
            seen, last_progress = done, time.time()
        if done >= len(domains):
            # every store of the chunk has its row, yet the process lingers (a browser or thread that never closes): give it two minutes, then stop it
            complete_since = complete_since or time.time()
            if time.time() - complete_since > 120:
                log(f"chunk finished but its process did not exit: stopping it ({done} stores recorded)")
                _kill_tree(proc)
                break
        else:
            complete_since = None
            if time.time() - last_progress > 3 * 3600:
                log("no store finished for 3 hours: stopping the chunk")
                _kill_tree(proc)
                break
    log_file.close()


def run_phase(n: int, domains: list, chunk: int, earlier: dict) -> bool:
    out = OUT[n]
    done = set(load_jsonl(out))
    todo = [d for d in domains if d not in done]
    log(f"phase {n}: {len(domains)} stores, {len(todo)} to do, concurrency {CONCURRENCY[n]}")
    for i in range(0, len(todo), chunk):
        part = todo[i:i + chunk]
        for attempt in (1, 2):
            run_chunk(part, out, CONCURRENCY[n], PHASE_ENV.get(n), 1 if n == 1 else 2, ATTEMPTS[n])   # phase 1 stores were verified on two pages in earlier runs: one is enough here
            rows = load_jsonl(out)
            got = [rows[d] for d in part if d in rows]
            blocked_now = [r for r in got if r["outcome"] in ("BLOCKED", "UNREACHABLE") and earlier.get(r["domain"], {}).get("outcome") in WORKING]
            share = len(blocked_now) / max(1, len(got))
            log(f"phase {n} chunk {i // chunk + 1}: {len(got)} measured, {len(blocked_now)} previously-working stores blocked now ({share:.0%})")
            if n != 1 or share <= 0.4:
                break
            if attempt == 1:
                log("ban suspected: pausing 30 minutes, then this chunk is measured once more")
                time.sleep(1800)
                for r in blocked_now:   # forget those rows so the retry measures them again
                    rows.pop(r["domain"], None)
                out.write_text("".join(json.dumps(r) + "\n" for r in rows.values()), encoding="utf-8")
            else:
                log("phase 1 stopped: the network is refusing stores that worked before. Not continuing.")
                return False
    return True


def clean_domains(merged: dict, suspect: set) -> list:
    return [d for d, r in merged.items() if r["outcome"] in WORKING and d not in suspect]


def summarize() -> None:
    from app.services.store_registry import CANONICAL_STORES
    merged = {}
    for n in (1, 2, 3):
        merged.update(load_jsonl(OUT[n]))
    for domain, rec in load_jsonl(BACKEND / "overnight_redo.jsonl").items():   # the second try of failed stores with the improved page picking
        if rec["outcome"] in WORKING or domain not in merged:
            merged[domain] = rec
    target = ROOT / "docs" / "coverage" / "targets_overnight.jsonl"
    target.write_text("".join(json.dumps(r) + "\n" for r in merged.values()), encoding="utf-8")
    subprocess.run([PY, "-X", "utf8", str(BACKEND / "scripts" / "audit_measured_pages.py"), "--files", str(target), "--out", "audit_overnight.json"], cwd=str(BACKEND), check=False)
    audit = json.loads((BACKEND / "audit_overnight.json").read_text(encoding="utf-8")) if (BACKEND / "audit_overnight.json").exists() else {}
    suspect = {d for d, r in audit.items() if set(r["flags"]) & {"LISTING_URL", "CURRENCY", "UNSTABLE"}}
    total = len(CANONICAL_STORES)
    other_market = [d for d in clean_domains(merged, suspect) if merged[d].get("discovery") == "other_market_pin"]
    status_path = ROOT / "docs" / "coverage" / "store_status_from_advisors.json"
    advisor_status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    not_applicable = [d for d, v in advisor_status.items() if v.get("class") in ("DEAD", "NO_SHOP", "REGION_REDIRECT") and d not in clean_domains(merged, suspect)]
    counts = Counter(r["outcome"] for r in merged.values())
    clean = clean_domains(merged, suspect)
    lines = [f"# Overnight run summary ({time.strftime('%Y-%m-%d %H:%M')})", "",
             f"* stores measured: {len(merged)} of {total}",
             f"* outcome counts: {dict(counts)}",
             f"* priced, before the audit: {sum(counts[c] for c in WORKING)}",
             f"* removed by the offline audit (listing page / wrong currency / unstable): {len(suspect & set(merged))}",
             f"* **clean working stores: {len(clean)} of {total} = {100 * len(clean) / total:.1f}%**",
             f"  * of which read only on ANOTHER market of the same store (a US store's UAE page; the extractor works, the registry market was not shown): {len(other_market)}",
             f"  * strict, own-market only: {len(clean) - len(other_market)} = {100 * (len(clean) - len(other_market)) / total:.1f}%",
             f"* stores the advisors found closed, merged into another site, redirected to another country's shop, or with no online shop (evidence: docs/coverage/store_status_from_advisors.json): {len(not_applicable)}",
             f"* **over the {total - len(not_applicable)} stores that actually sell online: {len(clean)} = {100 * len(clean) / (total - len(not_applicable)):.1f}%**",
             "", "Not counted as working: DOM_ONLY prices are included above but are single-source (a price read from visible markup only).",
             f"DOM_ONLY stores: {counts['DOM_ONLY']}; verified or corroborated: {len(clean) - counts['DOM_ONLY']}.", ""]
    (ROOT / "docs" / "coverage" / "overnight_summary.md").write_text("\n".join(lines), encoding="utf-8")
    log("summary written: " + lines[5])


def keep_awake() -> None:
    """Windows: ask not to sleep while this process lives (the previous overnight run sat idle for hours)."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        except Exception:
            pass


def main() -> int:
    keep_awake()
    sys.path.insert(0, str(BACKEND))
    os.environ.setdefault("PRICEHOUND_DATA_DIR", str(BACKEND / "data"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="1,2,3")
    ap.add_argument("--chunk", type=int, default=40)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-merge-pins", action="store_true")
    ap.add_argument("--sequential", action="store_true", help="one store at a time in every phase (concurrency 1): the gentlest on the owner's address")
    args = ap.parse_args()
    if args.sequential:
        CONCURRENCY.update({1: 1, 2: 1, 3: 1})
    phases = [int(x) for x in args.phase.split(",") if x.strip()]
    if not args.no_merge_pins and not args.dry_run:
        log(f"agent-verified pins merged for {merge_agent_pins()} stores")
    groups = plan()
    log("plan: " + ", ".join(f"phase {n}: {len(groups[n])}" for n in (1, 2, 3)))
    if args.dry_run:
        return 0
    earlier = best_earlier()
    for n in phases:
        if not run_phase(n, groups[n], args.chunk, earlier):
            break
    summarize()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
