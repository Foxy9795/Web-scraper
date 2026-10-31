"""Response times of the dashboard's main API calls against the RUNNING backend (loopback only): p50 / p95 / max over N sequential calls per endpoint.

    python scripts/measure_latency.py --n 40 --out ../docs/coverage/latency_2026-10-30.json

Report the machine state with the numbers (the 2,000-store crawl uses CPU and RAM while it runs, so these are worst-case figures).
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import httpx


def pct(values, p):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(p / 100 * (len(ordered) - 1))))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8010/api/v1")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if not a.base.startswith(("http://127.0.0.1", "http://localhost")):
        print("loopback only")
        return 2
    client = httpx.Client(timeout=60, follow_redirects=True)
    products = client.get(f"{a.base}/products").json()
    items = products if isinstance(products, list) else (products.get("items") or products.get("products") or [])
    first_id = items[0]["id"] if items else None
    paths = ["/changes", "/products", "/discover/new-arrivals?limit=24&interests=electronics,books", "/currency/rates", "/stores"]
    if first_id:
        paths.append(f"/products/{first_id}")
    report = {"base": a.base, "calls_per_endpoint": a.n, "products_in_catalog": len(items), "endpoints": {}}
    for path in paths:
        times, bad = [], 0
        for _ in range(a.n):
            t = time.perf_counter()
            try:
                r = client.get(a.base + path)
                bad += r.status_code >= 400
            except httpx.HTTPError:
                bad += 1
            times.append((time.perf_counter() - t) * 1000)
        report["endpoints"][path.split("?")[0]] = {"p50_ms": round(statistics.median(times)), "p95_ms": round(pct(times, 95)), "max_ms": round(max(times)), "errors": bad}
    report["worst_p95_ms"] = max(v["p95_ms"] for v in report["endpoints"].values())
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
