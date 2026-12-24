"""Stock regression check: re-extracts the 93 saved pages of the stock review with TODAY's code (network blocked) and compares each stock answer with the independent reader's labels
that were frozen when the review was made (docs/coverage/stockreview_output_*.json). Run it after ANY change to the parser, the stock rules or the visibility check:

    python scripts/stock_regression.py --out ../docs/coverage/stock_regression_<date>.json

It reports: wrong-in-stock rate (we say in stock, the reader says out), wrong-out-of-stock rate (we say out, the reader says in), how many answers are unknown, and the pages that changed
since the last baseline (docs/coverage/stock_regression_baseline.json, written on the first run) so a silent regression is visible.
"""
import argparse
import csv
import gzip
import hashlib
import json
import socket
import sys
from collections import Counter
from pathlib import Path

_rc, _gai, _LOOP = socket.socket.connect, socket.getaddrinfo, ("127.0.0.1", "::1", "localhost")


def _block() -> None:
    def connect(self, addr, *a, **k):
        if (addr[0] if isinstance(addr, tuple) else str(addr)) not in _LOOP:
            raise OSError("stock regression: network blocked")
        return _rc(self, addr, *a, **k)

    def gai(host, *a, **k):
        if host not in _LOOP and host is not None:
            raise OSError("stock regression: dns blocked")
        return _gai(host, *a, **k)

    socket.socket.connect, socket.getaddrinfo = connect, gai


def store_stated_availability(html: str) -> str:
    """"out_of_stock" / "in_stock" / "mixed" / "none": what the page's own schema.org `availability` values say (all offers, escaped slashes included)."""
    import re
    vals = [re.sub(r"\\u002F|\\/", "/", v).rsplit("/", 1)[-1].lower() for v in re.findall(r'"availability"\s*:\s*"([^"]+)"', html)]
    if not vals:
        return "none"
    bad = [v for v in vals if "outofstock" in v or "soldout" in v or "discontinued" in v]
    good = [v for v in vals if "instock" in v or "limitedavailability" in v or "onlineonly" in v]
    if bad and not good:
        return "out_of_stock"
    if good and not bad:
        return "in_stock"
    return "mixed" if (bad and good) else "none"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default="../docs/coverage/stock_review_sheet.csv")
    ap.add_argument("--labels", nargs="*", default=["../docs/coverage/stockreview_output_1.json", "../docs/coverage/stockreview_output_2.json"])
    ap.add_argument("--jsonl", default="coverage_2000.jsonl")
    ap.add_argument("--html-dir", help="directory containing saved pages grouped by retailer")
    ap.add_argument("--baseline", default="../docs/coverage/stock_regression_baseline.json")
    ap.add_argument("--domains", default="../docs/coverage/stock_regression_domains.json")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    _block()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.scraper.cascade import ScraperCascade
    sheet = list(csv.DictReader(open(a.sheet, newline="", encoding="utf-8-sig")))
    labels = {}
    for f in a.labels:
        for lab in json.loads(Path(f).read_text(encoding="utf-8")):
            labels[int(lab["id"])] = lab
    # The page -> store mapping is frozen on the first run (`--domains`): the crawl file it came from keeps growing while a crawl runs, and a moving input made two runs differ.
    domains_path = Path(a.domains)
    if domains_path.exists():
        domain_of = json.loads(domains_path.read_text(encoding="utf-8"))
    else:
        domain_of = {}
        for line in open(a.jsonl, encoding="utf-8"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            for pg in row.get("pages") or []:
                if pg.get("url"):
                    domain_of[pg["url"]] = row.get("domain") or ""
        sheet_urls = {r["url"] for r in sheet}
        domain_of = {u: d for u, d in domain_of.items() if u in sheet_urls}      # only the pages of the frozen review sheet
        domains_path.write_text(json.dumps(domain_of, indent=0), encoding="utf-8")
    folder = Path(a.html_dir or a.jsonl + ".html")
    if not folder.is_dir():
        ap.error(f"saved HTML directory does not exist: {folder}; supply --html-dir")
    now, table = {}, Counter()
    disagreements = []
    for r in sheet:
        url = r["url"]
        stem = folder / domain_of.get(url, "") / hashlib.sha1(url.encode()).hexdigest()[:12]
        gz, pl = Path(str(stem) + ".html.gz"), Path(str(stem) + ".html")
        if not gz.exists() and not pl.exists():
            continue
        html = gzip.open(gz, "rt", encoding="utf-8", errors="replace").read() if gz.exists() else pl.read_text(encoding="utf-8", errors="replace")
        data, _ = ScraperCascade().extract_from_rendered_html(html, url)
        state = "no_price" if data is None or not data.price else ("unknown" if not data.in_stock_known else ("in_stock" if data.in_stock else "out_of_stock"))
        now[int(r["id"])] = state
        reader = labels.get(int(r["id"]), {}).get("stock", "unknown")
        if (state, reader) in (("out_of_stock", "in_stock"), ("in_stock", "out_of_stock")):
            disagreements.append({"id": int(r["id"]), "url": url, "ours": state, "reader": reader, "store_structured_data_says": store_stated_availability(html), "reader_evidence": (labels.get(int(r["id"]), {}).get("evidence") or labels.get(int(r["id"]), {}).get("reason") or "")[:200]})
        table[(state, reader)] += 1
    ours_in = sum(v for (s, _), v in table.items() if s == "in_stock")
    ours_out = sum(v for (s, _), v in table.items() if s == "out_of_stock")
    wrong_in = table[("in_stock", "out_of_stock")]
    wrong_out = table[("out_of_stock", "in_stock")]
    labeled = ("in_stock", "out_of_stock")
    labeled_captures = sum(count for (_, reader), count in table.items() if reader in labeled)
    answered_labeled = sum(count for (state, reader), count in table.items() if state in labeled and reader in labeled)
    correct = sum(table[(state, state)] for state in labeled)
    report = {
        "labeled_captures": labeled_captures,
        "stock_answer_coverage_pct": round(100 * answered_labeled / labeled_captures, 1) if labeled_captures else None,
        "stock_agreement_pct": round(100 * correct / answered_labeled, 1) if answered_labeled else None,
        "pages": len(now), "review_pages": len(sheet), "missing_captures": len(sheet) - len(now),
        "pages_without_price": sum(v for (s, _), v in table.items() if s == "no_price"), "ours_in_stock": ours_in, "ours_out_of_stock": ours_out, "ours_unknown": sum(v for (s, _), v in table.items() if s in ("unknown", "no_price")),
        "wrong_in_stock": wrong_in, "wrong_in_stock_pct": round(100 * wrong_in / max(1, ours_in), 1), "wrong_out_of_stock": wrong_out, "wrong_out_of_stock_pct": round(100 * wrong_out / max(1, ours_out), 1),
        "wrong_out_of_stock_where_the_store_states_in_stock_or_nothing": sum(1 for d in disagreements if d["ours"] == "out_of_stock" and d["store_structured_data_says"] != "out_of_stock"),
        "wrong_out_of_stock_disputed_by_the_stores_own_structured_data": sum(1 for d in disagreements if d["ours"] == "out_of_stock" and d["store_structured_data_says"] == "out_of_stock"),
        "note": "the reader is an LLM on a text digest: where the store's own schema.org data says OutOfStock for every offer and the reader saw an Add-to-cart label, the label is DISPUTED, not proven wrong; a human has to look",
        "disagreements": disagreements, "confusion_ours_vs_reader": {f"{s} | reader {r}": v for (s, r), v in sorted(table.items())}, "reader": "LLM on text digests of saved pages (frozen labels), not a human",
    }
    if not now:
        ap.error(f"none of the {len(sheet)} review pages matched a saved capture in {folder}")
    base_path = Path(a.baseline)
    if base_path.exists():
        base = json.loads(base_path.read_text(encoding="utf-8")).get("answers", {})
        report["changed_since_baseline"] = {k: [base[k], v] for k, v in ((str(i), s) for i, s in now.items()) if k in base and base[k] != v}
    else:
        base_path.write_text(json.dumps({"answers": {str(i): s for i, s in now.items()}}, indent=0), encoding="utf-8")
        report["baseline_written"] = str(base_path)
    text = json.dumps(report, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
