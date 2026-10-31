"""Makes the hand-check sheet: N random priced pages (one per store, from a random sample of stores) of a coverage run, with the price and stock PriceHound saved.

You open each link, type what the page really shows into `your_price` / `your_stock`, save the CSV, and run scripts/handcheck_score.py: that gives a measured price accuracy and
stock accuracy (the numbers a benchmark needs: >= 95% of 200 prices correct, stock known and right). The saved stock is re-derived OFFLINE from the saved page (the network is
blocked while it runs, no store is contacted).

    python scripts/handcheck_sheet.py --jsonl coverage_2000.jsonl --n 200 --out ../docs/coverage/handcheck_2026-10-31
"""
import argparse
import csv
import gzip
import hashlib
import html
import json
import random
import socket
import sys
from pathlib import Path

_real_connect, _real_gai, _LOOP = socket.socket.connect, socket.getaddrinfo, ("127.0.0.1", "::1", "localhost")


def _block_network() -> None:
    def connect(self, addr, *a, **k):
        if (addr[0] if isinstance(addr, tuple) else str(addr)) not in _LOOP:
            raise OSError("hand-check sheet: network blocked")
        return _real_connect(self, addr, *a, **k)

    def gai(host, *a, **k):
        if host not in _LOOP and host is not None:
            raise OSError("hand-check sheet: dns blocked")
        return _real_gai(host, *a, **k)

    socket.socket.connect, socket.getaddrinfo = connect, gai


COLUMNS = ["id", "store", "country", "url", "title", "our_price", "our_currency", "our_stock", "your_price", "your_stock", "note"]


def pick_pages(jsonl: Path, n: int, seed: int):
    """One random priced page per store, from a random sample of stores (so one big store cannot dominate)."""
    per_store = []
    for line in jsonl.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        priced = [p for p in (row.get("pages") or []) if p.get("price") and p.get("url")]
        if priced:
            per_store.append((row, priced))
    rng = random.Random(seed)
    rng.shuffle(per_store)
    return [(row, rng.choice(priced)) for row, priced in per_store[:n]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default="coverage_2000.jsonl")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", required=True, help="path prefix: writes <out>.csv and <out>.html")
    ap.add_argument("--no-stock", action="store_true", help="skip re-deriving the saved stock offline")
    a = ap.parse_args()
    _block_network()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    extractor = None
    if not a.no_stock:
        from app.scraper.cascade import ScraperCascade
        extractor = ScraperCascade()
    jsonl = Path(a.jsonl)
    folder = Path(str(jsonl) + ".html")
    rows = []
    for i, (store, pg) in enumerate(pick_pages(jsonl, a.n, a.seed), start=1):
        stock = ""
        f = folder / (store.get("domain") or "") / (hashlib.sha1(pg["url"].encode()).hexdigest()[:12] + ".html.gz")
        plain = f.with_suffix("")      # newer runs keep plain .html
        try:
            if extractor is not None and (f.exists() or plain.exists()):
                text = gzip.open(f, "rt", encoding="utf-8", errors="replace").read() if f.exists() else plain.read_text(encoding="utf-8", errors="replace")
                data, _ = extractor.extract_from_rendered_html(text, pg["url"])
                stock = "unknown" if data is None or not getattr(data, "in_stock_known", False) else ("in_stock" if data.in_stock else "out_of_stock")
        except Exception:
            stock = "unknown"
        rows.append({"id": i, "store": store.get("name") or store.get("domain"), "country": store.get("country") or "", "url": pg["url"], "title": (pg.get("title") or "")[:80],
                     "our_price": pg.get("price"), "our_currency": pg.get("currency") or "", "our_stock": stock, "your_price": "", "your_stock": "", "note": ""})
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(str(out) + ".csv", "w", newline="", encoding="utf-8-sig") as fh:      # utf-8-sig so Excel opens it correctly
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    cells = "".join(f"<tr><td>{r['id']}</td><td>{html.escape(str(r['store']))}</td><td><a href='{html.escape(r['url'])}' target='_blank' rel='noopener'>{html.escape(r['title'] or r['url'][:60])}</a></td><td>{r['our_price']} {r['our_currency']}</td><td>{r['our_stock']}</td></tr>" for r in rows)
    Path(str(out) + ".html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Hand-check sheet</title><style>body{font:14px system-ui;margin:24px}td,th{border:1px solid #ccc;padding:4px 8px}table{border-collapse:collapse}</style>"
        "<h2>Hand-check: open each link, type what the page really shows in the CSV (your_price, your_stock = in_stock / out_of_stock / page_gone)</h2>"
        f"<table><tr><th>#</th><th>Store</th><th>Page</th><th>PriceHound price</th><th>PriceHound stock</th></tr>{cells}</table>", encoding="utf-8")
    print(f"{len(rows)} pages -> {out}.csv and {out}.html")


if __name__ == "__main__":
    main()
