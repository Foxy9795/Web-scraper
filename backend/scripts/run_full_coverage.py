"""
One command for the whole coverage round, built to run unattended for hours: measure every registered store, diagnose the failures, print the summary
and (with --push) send the results to git.

    python scripts/run_full_coverage.py [--push] [--concurrency 4] [--chunk 50] [--limit 0] [--fresh | --resume] [--dry-run]

The first line it prints says whether it is starting FRESH or RESUMING, and at which commit. Run the SAME command again after any interruption
(reboot, closed window, network loss): when the code is still the same commit it resumes by itself and never starts over.

How it stays robust
  * runs in chunks (default 50 stores), each chunk a fresh process: leaked memory and process-wide scraper state are reset; a failed chunk is retried once
  * waits while the internet is down instead of recording every store as unreachable
  * re-measures stores recorded UNREACHABLE once at the end (their rows are replaced, never duplicated)
  * keeps Windows awake while it runs (keep the laptop plugged in, set "lid close" to do nothing, pause Windows Update for the day)
  * writes everything to coverage_run.log as well as the screen (UTF-8, so prices like Rs. or CJK titles cannot crash a log line)
  * measures the same pinned pages as the previous round (docs/coverage/pinned_pages.json), falling back to fresh discovery for a store whose pinned pages are all dead
  * --push commits the results plus the tail of the log, rebases on origin/master and pushes

Steps it runs (each is its own script and can still be run alone):
  1. scripts/measure_store_coverage.py   -> backend/coverage.jsonl  (+ coverage.jsonl.html/: the page the scraper saw for each failure)
  2. scripts/diagnose_failures.py        -> docs/coverage/diagnosis.json + diagnostics.zip
  3. scripts/measure_store_coverage.py --summarize --diagnosis
Do not run the PriceHound app at the same time.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
PY = sys.executable
COVERAGE = BACKEND / "coverage.jsonl"
HTML_DIR = BACKEND / "coverage.jsonl.html"
STATE = BACKEND / "coverage_run_state.json"
LOG = BACKEND / "coverage_run.log"
DIAGNOSIS = ROOT / "docs" / "coverage" / "diagnosis.json"
BUNDLE = ROOT / "docs" / "coverage" / "diagnostics.zip"
PINS = ROOT / "docs" / "coverage" / "pinned_pages.json"
LOG_TAIL = ROOT / "docs" / "coverage" / "run_log_tail.txt"
LOG_TAIL_BYTES = 200_000


# ── pure decisions (unit-tested in tests/test_coverage_run_logic.py) ─────────────────────────────────────────

def decide_mode(forced: Optional[str], state: Optional[dict], head: str, coverage_exists: bool) -> Tuple[str, str]:
    """('fresh' | 'resume', reason). Resume only when the saved run was made by the SAME commit: results from different code must not be mixed."""
    if forced == "fresh":
        return "fresh", "--fresh was given"
    if forced == "resume":
        return "resume", "--resume was given"
    if not coverage_exists:
        return "fresh", "no earlier results"
    if not state or not state.get("head"):
        return "fresh", "earlier results have no run record (made by an older script)"
    if state.get("finished"):
        return "fresh", "the last round finished"
    if state["head"] != head:
        return "fresh", f"the code changed since the interrupted round ({state['head'][:7]} -> {head[:7]})"
    return "resume", f"continuing the interrupted round started {state.get('started', '?')}"


def chunk_ranges(total: int, size: int) -> List[Tuple[int, int]]:
    """(offset, limit) pairs covering 0..total-1 in order."""
    if total <= 0 or size <= 0:
        return []
    return [(start, min(size, total - start)) for start in range(0, total, size)]


def unreachable_domains(rows: List[dict]) -> List[str]:
    return [r["domain"] for r in rows if r.get("outcome") == "UNREACHABLE"]


def rows_without(rows: List[dict], domains) -> List[dict]:
    drop = set(domains)
    return [r for r in rows if r.get("domain") not in drop]


def batches(items: List[str], size: int) -> List[List[str]]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def eta_text(done: int, total: int, elapsed_seconds: float) -> str:
    if done <= 0 or total <= 0:
        return "ETA unknown"
    remaining = elapsed_seconds / done * (total - done)
    hours, rest = divmod(int(remaining), 3600)
    return f"about {hours} h {rest // 60:02d} min left" if total > done else "finishing"


def tail_bytes(text: str, limit: int) -> str:
    data = text.encode("utf-8", errors="replace")
    return data[-limit:].decode("utf-8", errors="ignore")   # a cut-in-half character is dropped, so the tail never exceeds the limit


# ── side effects ─────────────────────────────────────────────────────────────────────────────────────────────

def load_rows() -> List[dict]:
    if not COVERAGE.exists():
        return []
    return [json.loads(line) for line in COVERAGE.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_rows_atomic(rows: List[dict]) -> None:
    tmp = COVERAGE.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    os.replace(tmp, COVERAGE)


def git_head() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def save_state(**fields) -> None:
    current = {}
    if STATE.exists():
        try:
            current = json.loads(STATE.read_text(encoding="utf-8"))
        except ValueError:
            current = {}
    current.update(fields)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(current, indent=1), encoding="utf-8")
    os.replace(tmp, STATE)


def load_state() -> Optional[dict]:
    try:
        return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else None
    except ValueError:
        return None


def keep_awake(on: bool) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED if on else ES_CONTINUOUS)
    except Exception as exc:
        print(f"(could not change the sleep setting: {exc})")


def online() -> bool:
    for host in (("1.1.1.1", 443), ("8.8.8.8", 443)):
        try:
            socket.create_connection(host, timeout=5).close()
            return True
        except OSError:
            continue
    return False


def wait_for_network(log: Callable[[str], None]) -> None:
    waited = 0
    while not online():
        if waited % 300 == 0:
            log(f"[run] no internet connection: waiting (you do not need to do anything; {waited // 60} min so far)")
        time.sleep(30)
        waited += 30


class Tee:
    """Console + coverage_run.log, both UTF-8."""

    def __init__(self, path: Path):
        self.fh = open(path, "a", encoding="utf-8", errors="replace")

    def __call__(self, line: str) -> None:
        text = line.rstrip("\n")
        try:
            print(text, flush=True)
        except UnicodeEncodeError:
            print(text.encode("ascii", "replace").decode("ascii"), flush=True)
        self.fh.write(text + "\n")
        self.fh.flush()


IDLE_LIMIT_SECONDS = 3600


def run_child(cmd: List[str], cwd: Path, log: Callable[[str], None], idle_limit: int = IDLE_LIMIT_SECONDS) -> int:
    """Runs a child, streaming its output to `log`. A child that prints nothing for `idle_limit` seconds is killed (a hung browser must not stall an unattended run)."""
    import queue
    import threading
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert proc.stdout is not None
    lines: "queue.Queue" = queue.Queue()

    def pump() -> None:
        for raw in proc.stdout:   # type: ignore[union-attr]
            lines.put(raw)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    last = time.time()
    while True:
        try:
            raw = lines.get(timeout=30)
        except queue.Empty:
            if time.time() - last > idle_limit:
                log(f"[run] no output for {idle_limit // 60} min: stopping the stuck process")
                proc.kill()
                proc.wait()
                return 124
            continue
        if raw is None:
            break
        last = time.time()
        log(raw.decode("utf-8", errors="replace"))
    return proc.wait()


def archive_old(log: Callable[[str], None], dry: bool) -> None:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for path in (COVERAGE, STATE, LOG):
        if path.exists():
            target = path.with_name(f"{path.stem}_old_{stamp}{path.suffix}")
            log(f"moving the old file aside: {path.name} -> {target.name}")
            if not dry:
                path.rename(target)
    if HTML_DIR.exists():
        target = HTML_DIR.with_name(f"coverage_old_{stamp}.jsonl.html")
        log(f"moving the old saved pages aside: {HTML_DIR.name} -> {target.name}")
        if not dry:
            HTML_DIR.rename(target)


def measure_cmd(concurrency: int, *extra: str) -> List[str]:
    return [PY, "scripts/measure_store_coverage.py", "--out", str(COVERAGE), "--concurrency", str(concurrency), "--pins", str(PINS), *extra]


def push_results(stamp: str, log: Callable[[str], None]) -> int:
    if LOG.exists():
        LOG_TAIL.write_text(tail_bytes(LOG.read_text(encoding="utf-8", errors="replace"), LOG_TAIL_BYTES), encoding="utf-8")
    steps = [
        ["git", "add", "-f", str(COVERAGE), str(DIAGNOSIS), str(BUNDLE), str(PINS), str(LOG_TAIL)],
        ["git", "commit", "-m", f"Coverage run and failure diagnosis ({stamp})"],
        ["git", "pull", "--rebase", "origin", "master"],
        ["git", "push", "origin", "master"],
    ]
    for cmd in steps:
        log("$ " + " ".join(cmd))
        if subprocess.run(cmd, cwd=ROOT).returncode != 0:
            log("The git step failed. Your results are safe on disk. Send them later with: python scripts/run_full_coverage.py --push-only")
            return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--concurrency", type=int, default=4, help="stores measured in parallel (default 4; at most 8)")
    ap.add_argument("--chunk", type=int, default=50, help="stores per child process (default 50)")
    ap.add_argument("--limit", type=int, default=0, help="measure only the first N stores (a quick trial)")
    ap.add_argument("--push", action="store_true", help="commit and push the results when done")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--fresh", action="store_true", help="always start over (the old files are moved aside)")
    mode.add_argument("--resume", action="store_true", help="always continue from the existing coverage.jsonl")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and change nothing")
    ap.add_argument("--push-only", action="store_true", help="skip measuring: just commit and push the existing results")
    args = ap.parse_args()
    if not 1 <= args.concurrency <= 8:
        ap.error("--concurrency must be between 1 and 8")
    if args.chunk < 1:
        ap.error("--chunk must be at least 1")

    head = git_head()
    forced = "fresh" if args.fresh else "resume" if args.resume else None
    mode_name, reason = decide_mode(forced, load_state(), head, COVERAGE.exists())
    header = f"=== {mode_name.upper()} start at commit {head[:7]}: {reason} ==="
    print(header, flush=True)
    if mode_name == "fresh" and not args.push_only:
        archive_old(lambda line: print(line, flush=True), args.dry_run)   # before the log file is opened: an open file cannot be renamed on Windows
    log = (lambda line: print(line, flush=True)) if args.dry_run else Tee(LOG)
    if not args.dry_run:
        log(header)
    started = time.time()
    stamp = time.strftime("%Y-%m-%d %H:%M")

    if args.dry_run:
        log("(dry run) would: wait for internet before each chunk, measure in chunks of "
            f"{args.chunk}, re-measure UNREACHABLE stores once, diagnose, summarise" + (", push" if args.push else ""))
        log("$ " + " ".join(measure_cmd(args.concurrency, "--offset", "0", "--limit", str(args.chunk))))
        return 0

    if args.push_only:
        return push_results(stamp, log)
    if mode_name == "fresh" or not load_state():
        save_state(head=head, started=stamp, finished=False, flags={"concurrency": args.concurrency, "chunk": args.chunk, "limit": args.limit})
    keep_awake(True)
    try:
        counted = subprocess.run([PY, "scripts/measure_store_coverage.py", "--count"], cwd=BACKEND, capture_output=True, text=True)
        total = int(counted.stdout.strip().splitlines()[-1]) if counted.returncode == 0 and counted.stdout.strip() else 0
        if args.limit:
            total = min(total, args.limit)
        if total <= 0:
            log("Could not count the stores. Is the backend environment installed? " + (counted.stderr or "")[-300:])
            return 1
        ranges = chunk_ranges(total, args.chunk)
        log(f"[run] {total} stores in {len(ranges)} chunks of up to {args.chunk}")
        for index, (offset, limit) in enumerate(ranges, 1):
            wait_for_network(log)
            log(f"\n=== chunk {index}/{len(ranges)}: stores {offset + 1}-{offset + limit} ===")
            code = run_child(measure_cmd(args.concurrency, "--offset", str(offset), "--limit", str(limit)), BACKEND, log)
            if code != 0:
                log(f"[run] chunk {index} exited with code {code}: retrying once in 60 s")
                time.sleep(60)
                wait_for_network(log)
                code = run_child(measure_cmd(args.concurrency, "--offset", str(offset), "--limit", str(limit)), BACKEND, log)
                if code != 0:
                    log(f"[run] chunk {index} failed twice: continuing with the next one (run again later to fill the gap)")
            log(f"[run] {len(load_rows())} stores measured so far, {eta_text(index, len(ranges), time.time() - started)}")
            save_state(chunks_done=index)

        retry = unreachable_domains(load_rows())
        if retry:
            log(f"\n=== second look at {len(retry)} stores recorded as unreachable ===")
            wait_for_network(log)
            write_rows_atomic(rows_without(load_rows(), retry))   # replaced, not duplicated: the summary counts every row
            for group in batches(retry, 40):
                run_child(measure_cmd(args.concurrency, "--domains", ",".join(group)), BACKEND, log)

        log("\n=== diagnosing the failures ===")
        run_child([PY, "scripts/diagnose_failures.py", "--coverage", str(COVERAGE), "--out", str(DIAGNOSIS), "--bundle", str(BUNDLE), "--concurrency", str(min(args.concurrency, 8))], BACKEND, log)
        log("\n=== summary ===")
        run_child([PY, "scripts/measure_store_coverage.py", "--summarize", str(COVERAGE), "--diagnosis", str(DIAGNOSIS)], BACKEND, log)
        save_state(finished=True, finished_at=time.strftime("%Y-%m-%d %H:%M"))
        log(f"\n[run] finished in {(time.time() - started) / 3600:.1f} h")
    finally:
        keep_awake(False)

    if args.push:
        code = push_results(stamp, log)
        log("Pushed. Tell Claude it is done." if code == 0 else "Not pushed (see above).")
        return code
    log("Done. To send the results: python scripts/run_full_coverage.py --resume --push (or --push-only).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
