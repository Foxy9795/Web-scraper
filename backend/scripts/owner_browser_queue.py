"""
Owner-browser queue and score export (honest, separately labelled).

    python scripts/owner_browser_queue.py queue   [--out ../docs/coverage/owner_browser_queue.html] [--extra-pins ../docs/coverage/triage/disk_pins.json]
    python scripts/owner_browser_queue.py export  [--days 7] [--db <app pricehound.db; default from settings>]

queue : lists the stores that still fail server-side, ordered by likely success for a human in their own Chrome (real product page pinned first,
        home-page-only stores last, marked "find a product"). Open each link with the PriceHound extension on; solve any check yourself.
export: reads prices that came in through the extension (scrape_layer_used == BROWSER_EXTENSION) within --days, maps the host to its registry domain and
        writes docs/coverage/owner_browser_<date>.jsonl with class OWNER_BROWSER, then prints server-side / owner-browser / combined counts.
        The server-side figure stays the headline; owner-browser numbers are a separate labelled line and expire after --days.
"""
import argparse
import datetime as dt
import html
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
ROOT = BACKEND.parent
COV = ROOT / "docs" / "coverage"

from app.services.coverage_queue import (  # noqa: E402  (shared with GET /extension/coverage-queue)
    ALIASES, WORKING, failing_stores, is_working, latest_outcomes, load_pins, oos_is_listed, queue_rows, registry_domains,
)


def default_db_path() -> Path | None:
    """The database the running app really uses: settings.DATABASE_URL (sqlite), else <DATA_DIR>/pricehound.db. None when neither exists."""
    from app.core.config import settings
    candidates = []
    url = settings.DATABASE_URL or ""
    if url.startswith("sqlite"):
        raw = url.split("///", 1)[-1].split("?", 1)[0]
        if raw and raw != ":memory:":
            p = Path(raw)
            candidates.append(p if p.is_absolute() else BACKEND / p)
    candidates.append(Path(settings.DATA_DIR) / "pricehound.db")
    for c in candidates:
        if c.exists():
            return c
    return None


def queue(out: str, extra_pins=None) -> None:
    rows = queue_rows(extra_pins)
    items = "\n".join(
        f'<li><a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(n)}</a> <small>{html.escape(d)}'
        f'{"" if has else " - home page only: search the store and open an in-stock product page"}</small></li>'
        for _, d, n, u, has in rows)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Owner browser queue</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{{font:16px/1.5 system-ui;max-width:46rem;margin:2rem auto;padding:0 1rem}}li{{margin:.25rem 0}}small{{color:#666}}</style></head>
<body><h1>{len(rows)} stores still failing server-side</h1>
<p>Open each in your normal Chrome with the PriceHound extension on, at a human pace. Stores with a known product page come first. If a store shows a check, solve it yourself.
Prices count for 7 days and are reported as owner-browser, separately from the server-side score.</p><ol>
{items}
</ol></body></html>"""
    Path(out).write_text(page, encoding="utf-8")
    print(f"{len(rows)} stores written to {out} ({sum(1 for r in rows if r[4])} with a known product page)")


def host_to_domain(host: str, reg: dict):
    host = host.lower().removeprefix("www.")
    if host in ALIASES:
        return ALIASES[host]
    for d in sorted(reg, key=len, reverse=True):
        base = d.split("/")[0]
        if host == base or host.endswith("." + base):
            return d
    return None


def export(days: int, db: str) -> None:
    reg, best = registry_domains(), latest_outcomes()
    if not db:
        found = default_db_path()
        if found is None:
            from app.core.config import settings
            sys.exit(f"No app database found (looked at DATABASE_URL={settings.DATABASE_URL!r} and {Path(settings.DATA_DIR) / 'pricehound.db'}). Pass --db <path to the app's pricehound.db>.")
        db = str(found)
    since = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(days=days)).isoformat(sep=" ")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("select url,current_price,currency,last_scraped_at from store_products where scrape_layer_used='BROWSER_EXTENSION' and current_price>0 and last_scraped_at>=?", (since,)).fetchall()
    got = {}
    for url, price, cur, ts in rows:
        d = host_to_domain(urlparse(url).netloc, reg)
        if d and not is_working(best.get(d)):
            got[d] = {"domain": d, "name": reg[d]["name"], "outcome": "OWNER_BROWSER", "url": url, "price": price, "currency": cur, "ingested_at": ts}
    out = COV / f"owner_browser_{dt.date.today().isoformat()}.jsonl"
    out.write_text("\n".join(json.dumps(v) for v in got.values()), encoding="utf-8")
    server = sum(1 for d in reg if is_working(best.get(d)))
    oos_listed = sum(1 for d in reg if best.get(d, {}).get("outcome") == "OUT_OF_STOCK" and oos_is_listed(best[d]))
    oos_other = sum(1 for d in reg if best.get(d, {}).get("outcome") == "OUT_OF_STOCK") - oos_listed
    print(f"database: {db}")
    print(f"server-side clean: {server}/{len(reg)} ({server / len(reg):.1%})  [includes {oos_listed} out-of-stock items known to be listed; {oos_other} out-of-stock readings on pages not known to be listed are NOT counted]")
    print(f"owner-browser (last {days} days): +{len(got)} -> {out.name}")
    print(f"combined: {server + len(got)}/{len(reg)} ({(server + len(got)) / len(reg):.1%})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["queue", "export"])
    ap.add_argument("--out", default=str(COV / "owner_browser_queue.html"))
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--db", default="", help="default: the app database from settings.DATABASE_URL / the data dir")
    ap.add_argument("--extra-pins", nargs="*", default=[], help="extra {domain: [urls]} files merged with pinned_pages.json at read time (nothing is written to it)")
    a = ap.parse_args()
    queue(a.out, a.extra_pins) if a.cmd == "queue" else export(a.days, a.db)
