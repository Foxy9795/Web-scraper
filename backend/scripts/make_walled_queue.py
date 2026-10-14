"""
A page of links for the stores that refuse every server-side tool: open it in your normal Chrome (with the PriceHound extension installed and signed in) and click through.

    python scripts/make_walled_queue.py [--out ../docs/coverage/walled_store_queue.html]

Your own browser, your own session and address are what these stores accept, and the extension reads each product page there (POST /extension/ingest -> the same
extraction pipeline and trust gate as a server scrape). Nothing is automated against the store here: the page only lists addresses; you open them at your own pace
and, if a store shows a check, you solve it yourself. One verified product page per store (from the measured pins, falling back to the store's home page).
"""
import argparse
import html
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
ROOT = BACKEND.parent


def walled_stores() -> list:
    from app.services.store_registry import CANONICAL_STORES
    best = {}
    for name in ("coverage.jsonl", "coverage_rerun1.jsonl", "coverage_blocked_tools.jsonl", "coverage_blocked_v2.jsonl", "coverage_wall_ip2.jsonl", "overnight_phase3.jsonl"):
        path = BACKEND / name
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    best[rec["domain"]] = rec
    wall = set()
    walls_file = BACKEND / "validated_urls.json"
    if walls_file.exists():
        wall = {d for d, r in json.loads(walls_file.read_text(encoding="utf-8")).items() if r.get("home_verdict") == "WALL" or r.get("verdict") == "WALL"}
    working = {"STRUCTURED_OK", "VERIFIED_FEED", "DOM_CORROBORATED", "ID_VERIFIED", "OUT_OF_STOCK", "DOM_ONLY"}
    return [s for s in CANONICAL_STORES if s["domain"] in wall and best.get(s["domain"], {}).get("outcome") not in working]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "coverage" / "walled_store_queue.html"))
    args = ap.parse_args()
    pins = json.loads((ROOT / "docs" / "coverage" / "pinned_pages.json").read_text(encoding="utf-8"))
    rows = []
    for s in sorted(walled_stores(), key=lambda x: x["domain"]):
        d = s["domain"]
        url = (pins.get(d) or ["https://" + d.split("/")[0] + ("/" + d.split("/", 1)[1] if "/" in d else "/")])[0]
        rows.append((s["name"], d, url, bool(pins.get(d))))
    items = "\n".join(
        f'<li><a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(n)}</a> <small>{html.escape(d)}{"" if has else " (home page: no product page known)"}</small></li>'
        for n, d, u, has in rows)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Walled stores: open in your own Chrome</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{{font:16px/1.5 system-ui;max-width:46rem;margin:2rem auto;padding:0 1rem}}li{{margin:.25rem 0}}small{{color:#666}}</style></head>
<body><h1>{len(rows)} stores that refuse server-side scraping</h1>
<p>Open each link in your normal Chrome with the PriceHound extension on. The extension reads the product page you are looking at and sends it to your PriceHound backend.
If a store shows a check, solve it yourself, then go on. Take it at a human pace (a few stores at a time is plenty).</p>
<ol>
{items}
</ol></body></html>"""
    Path(args.out).write_text(page, encoding="utf-8")
    print(f"{len(rows)} walled stores written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
