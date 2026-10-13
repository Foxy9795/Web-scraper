"""
Candidate product pages for stores that have no usable pinned page, taken from the public web archives (Waymore: Wayback Machine, Common Crawl, OTX, URLScan).

    python scripts/archive_pins.py [--out ../docs/coverage/archive_candidates.json] [--concurrency 2] [--domains a.com,b.com] [--only-missing]

Talks to the archives only, never to the store, so it adds no request to a store that may already be rate-limiting this machine. Each domain keeps up to
CANDIDATES addresses that pass the harness's own URL rules (not a category/company/support page) and look like a product page. The output is merged into the
measurement with ``measure_store_coverage.py --pins`` (``{domain: [urls]}``), so the next run reads exactly these pages. Resumable: domains already in the
output file are skipped.
"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="archive_pins_"))

from app.scraper import archive_discovery  # noqa: E402
from app.services.store_registry import CANONICAL_STORES, is_genuine_product_pdp_url  # noqa: E402
from measure_store_coverage import CANDIDATES, non_product_url_reason  # noqa: E402
from urllib.parse import urlparse  # noqa: E402

PINS = BACKEND.parent / "docs" / "coverage" / "pinned_pages.json"


async def candidates_for(domain: str) -> list:
    host = "https://" + domain.split("/")[0]
    prefix = ("/" + domain.split("/", 1)[1].strip("/")) if "/" in domain else ""
    urls = await archive_discovery.archive_urls(domain)
    keep = [u for u in urls if not non_product_url_reason(u, host) and urlparse(u).path.startswith(prefix or "/") and is_genuine_product_pdp_url(u)]
    step = max(1, len(keep) // CANDIDATES)
    return keep[::step][:CANDIDATES]


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BACKEND.parent / "docs" / "coverage" / "archive_candidates.json"))
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--domains", default="")
    ap.add_argument("--only-missing", action="store_true", help="only stores without a pinned page")
    args = ap.parse_args()
    if not archive_discovery.available():
        print("Waymore is not installed in the tools environment: nothing to do")
        return 1
    out_path = Path(args.out)
    done = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    pinned = json.loads(PINS.read_text(encoding="utf-8")) if PINS.exists() else {}
    wanted = {d.strip() for d in args.domains.split(",") if d.strip()}
    todo = [s["domain"] for s in CANONICAL_STORES
            if (not wanted or s["domain"] in wanted) and s["domain"] not in done and not (args.only_missing and pinned.get(s["domain"]))]
    print(f"{len(todo)} stores to look up ({len(done)} already in {out_path.name})", flush=True)
    sem = asyncio.Semaphore(args.concurrency)

    async def one(domain: str) -> None:
        async with sem:
            found = await candidates_for(domain)
            done[domain] = found
            out_path.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"{domain}: {len(found)} candidates", flush=True)

    await asyncio.gather(*[one(d) for d in todo])
    print("stores with at least one candidate:", sum(bool(v) for v in done.values()), "of", len(done))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
