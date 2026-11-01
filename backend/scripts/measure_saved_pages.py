"""Offline accuracy measurement on pages a coverage run already saved: NO network (every outbound connection and DNS lookup is blocked), no store is contacted.

For a random sample of the priced pages in <jsonl> + '.html' (named sha1(url)[:12].html.gz) it re-runs the extractor and reports:
  * stock: known / unknown, and how many 'in stock' answers were INFERRED from a clean page price (services/stock_inference.py)
  * price witness: how often the extracted price is spelled out verbatim in the page's own text (a cheap independent check that the number is on the page)
  * suspect in-stock: in-stock answers whose raw page text also contains out-of-stock wording (an upper bound: hidden templates also carry such words) - listed so a
    person can look at the real pages

    python scripts/measure_saved_pages.py --jsonl coverage_2000.jsonl --sample 400 --out ../docs/coverage/saved_page_measure_2026-10-30.json
"""
import argparse
import gzip
import hashlib
import json
import os
import random
import re
import socket
import sys
import time
from collections import Counter
from pathlib import Path

_real_connect = socket.socket.connect
_real_gai = socket.getaddrinfo
_LOOP = ("127.0.0.1", "::1", "localhost")


def _block_network() -> None:
    def connect(self, addr, *a, **k):
        host = addr[0] if isinstance(addr, tuple) else str(addr)
        if host not in _LOOP:
            raise OSError("offline measurement: network blocked (" + str(host) + ")")
        return _real_connect(self, addr, *a, **k)

    def gai(host, *a, **k):
        if host not in _LOOP and host is not None:
            raise OSError("offline measurement: dns blocked")
        return _real_gai(host, *a, **k)

    socket.socket.connect = connect
    socket.getaddrinfo = gai


OOS_WORDS = re.compile(r"out of stock|sold out|currently unavailable|nicht verfügbar|ausverkauft|épuisé|agotado|esaurito|uitverkocht|não disponível|esgotado|品切れ|在庫なし|缺货|품절|niedostępny|tükendi", re.I)


def price_forms(p: float):
    two = f"{p:.2f}"
    whole, dec = two.split(".")
    forms = {two, two.replace(".", ","), f"{int(whole):,}.{dec}", f"{int(whole):,}".replace(",", ".") + "," + dec, f"{int(whole):,}"}
    if dec == "00":
        forms |= {whole, f"{int(whole):,}", f"{int(whole):,}".replace(",", ".")}
    return forms


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default="coverage_2000.jsonl")
    ap.add_argument("--sample", type=int, default=400)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    _block_network()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.services import stock_inference
    inferred_log = []
    real_assume = stock_inference.assume_in_stock

    def spy(data, *args, **kwargs):      # the real function also takes the store's domain (and may take more later)
        changed = real_assume(data, *args, **kwargs)
        if changed:
            inferred_log.append(id(data))
        return changed

    stock_inference.assume_in_stock = spy
    from app.scraper.cascade import ScraperCascade

    jsonl = Path(args.jsonl)
    folder = Path(str(jsonl) + ".html")
    pages = []
    for line in jsonl.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        for pg in row.get("pages") or []:
            if pg.get("price") and pg.get("url"):
                f = folder / (row.get("domain") or "") / (hashlib.sha1(pg["url"].encode()).hexdigest()[:12] + ".html.gz")
                if f.exists():
                    pages.append((row.get("domain"), pg["url"], pg["price"], f))
    random.Random(args.seed).shuffle(pages)
    sample = pages[: args.sample]
    stats, suspects, misses, started = Counter(), [], [], time.time()
    stock_rows = []
    for domain, url, crawl_price, f in sample:
        try:
            html = gzip.open(f, "rt", encoding="utf-8", errors="replace").read()
            before = len(inferred_log)
            data, _tag = ScraperCascade().extract_from_rendered_html(html, url)
        except Exception as exc:      # one broken page never stops the measurement
            stats["error"] += 1
            if os.environ.get("PH_TRACE"):
                import traceback
                traceback.print_exc()      # PH_TRACE=1 shows why a page failed
            misses.append({"domain": domain, "url": url, "why": f"error {type(exc).__name__}"})
            continue
        stats["pages"] += 1
        if data is None or not data.price:
            stats["no_price_now"] += 1
            continue
        stats["priced"] += 1
        known = bool(getattr(data, "in_stock_known", False))
        inferred = len(inferred_log) > before
        stats["stock_known"] += known
        stock_rows.append({"domain": domain, "url": url, "price": data.price, "known": known, "in_stock": data.in_stock if known else None, "inferred": inferred})
        stats["stock_unknown"] += (not known)
        stats["stock_inferred"] += inferred
        stats["in_stock"] += (known and data.in_stock is True)
        stats["out_of_stock"] += (known and data.in_stock is False)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)))
        near = any(form in text or form in html for form in price_forms(float(data.price)))
        stats["price_on_page"] += near
        if not near:
            misses.append({"domain": domain, "url": url, "price": data.price, "why": "price not spelled out in the page"})
        if known and data.in_stock is True and OOS_WORDS.search(text):
            suspects.append({"domain": domain, "url": url, "inferred": inferred})
    n = max(1, stats["priced"])
    report = {
        "sampled": len(sample), "seconds": round(time.time() - started), **{k: v for k, v in stats.items()},
        "stock_known_pct": round(100 * stats["stock_known"] / n, 1), "stock_unknown_pct": round(100 * stats["stock_unknown"] / n, 1),
        "stock_inferred_pct": round(100 * stats["stock_inferred"] / n, 1), "price_on_page_pct": round(100 * stats["price_on_page"] / n, 1),
        "suspect_in_stock": len(suspects), "suspect_in_stock_pct_of_in_stock": round(100 * len(suspects) / max(1, stats["in_stock"]), 1),
        "stock_rows": stock_rows, "suspect_examples": suspects[:25], "price_not_on_page_examples": [m for m in misses][:25],
    }
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
