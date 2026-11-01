"""How fast is the API with 100,000 price readings? Runs against a TEMPORARY COPY of the real database (the original is only read), in-process, so no scheduler starts and no store
is contacted.

    python scripts/measure_scale.py [--rows 100000] [--db pricehound.db] [--out ../docs/coverage/scale_<date>.json]

It copies the database, adds synthetic readings to the existing listings (cloned from real rows, prices jittered, dates spread over 400 days), asserts that the app really points at the
copy, then times the dashboard's calls (p50 / p95 over --n requests each). Exit code 0 when every p95 is within the bars (list <= 300 ms, product page <= 1 s).
"""
import argparse
import asyncio
import json
import os
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))


def seed(db: Path, rows: int) -> int:
    con = sqlite3.connect(db)
    try:
        con.execute("pragma journal_mode=OFF")
        con.execute("pragma synchronous=OFF")
        base = con.execute("select count(*) from price_histories").fetchone()[0]
        top = con.execute("select max(id) from price_histories").fetchone()[0]      # ids are not contiguous: clone by the highest id, not by the row count
        if base == 0:
            raise SystemExit("the database has no price readings to clone")
        per = max(1, rows // base)
        for i in range(per + 3):
            if i > 0 and con.execute("select count(*) from price_histories").fetchone()[0] >= rows:
                break
            con.execute(
                "insert into price_histories (store_product_id, price, currency, data_source, scrape_layer, sale_event, recorded_at, confirmed_until, confirm_count) "
                "select store_product_id, price * (1.0 + ((id * 7 + ?) % 21 - 10) / 200.0), currency, data_source, scrape_layer, sale_event, datetime(recorded_at, ?), confirmed_until, confirm_count "
                "from price_histories where id <= ?",
                (i, f"-{(i * 400) // (per + 1) + 1} days", top),
            )
        con.commit()
        return con.execute("select count(*) from price_histories").fetchone()[0]
    finally:
        con.close()


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


async def run(n: int):
    import httpx

    from app.main import app

    transport = httpx.ASGITransport(app=app)
    out = {}
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8010", timeout=120) as client:
        first = (await client.get("/api/v1/products/?currency=USD&limit=1000")).json()
        items = first.get("products") if isinstance(first, dict) else first
        pid = items[0]["id"]
        paths = {"product list": "/api/v1/products/?currency=USD&limit=1000", "product page (with history)": f"/api/v1/products/{pid}", "change counter": "/api/v1/changes"}
        for label, path in paths.items():
            times = []
            for _ in range(n):
                t = time.perf_counter()
                r = await client.get(path)
                times.append((time.perf_counter() - t) * 1000)
                assert r.status_code == 200, (path, r.status_code)
            out[label] = {"p50_ms": round(statistics.median(times)), "p95_ms": round(pct(times, 95)), "max_ms": round(max(times))}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=100_000)
    ap.add_argument("--db", default="pricehound.db")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:      # Windows keeps the app's log file open until the process ends
        copy = Path(tmp) / "scale.db"
        src = sqlite3.connect(f"file:{Path(a.db).as_posix()}?mode=ro", uri=True)
        dst = sqlite3.connect(copy)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        total = seed(copy, a.rows)
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{copy.as_posix()}"
        os.environ["PRICEHOUND_DATA_DIR"] = str(Path(tmp) / "data")
        os.environ["ENVIRONMENT"] = "development"
        from app.core.config import settings

        # the guard the first critic probe lacked: refuse to run unless the app really points at the temporary copy
        assert copy.as_posix() in settings.DATABASE_URL, f"the app points at {settings.DATABASE_URL}, not at the copy"
        assert str(Path(tmp)) in str(settings.DATA_DIR), f"the data directory is {settings.DATA_DIR}, not the temporary one"
        endpoints = asyncio.run(run(a.n))
        size_mb = round(copy.stat().st_size / 1e6, 1)
    bars = {"product list": 300, "product page (with history)": 1000}
    report = {"price_readings_in_the_copy": total, "database_mb": size_mb, "requests_per_endpoint": a.n, "endpoints": endpoints, "bars_p95_ms": bars,
              "ok": all(endpoints[k]["p95_ms"] <= v for k, v in bars.items())}
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
