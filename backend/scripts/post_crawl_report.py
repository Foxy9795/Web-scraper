"""Everything that should happen when the 2,000-store crawl has finished, in one command (it starts no browser unless --retry is given):

  1. coverage tally of coverage_2000.jsonl in BOTH ways: clean ("working" as measure_store_coverage counts it: VERIFIED_FEED + STRUCTURED_OK + DOM_CORROBORATED + ID_VERIFIED +
     OUT_OF_STOCK) and priced (also DOM_ONLY, single-source prices);
  2. the stores that failed only because the crawl's own browser hit a network error (Chrome error pages: "took too long", "No internet"): written to
     docs/coverage/retry_network_errors.txt (no store is contacted for this step);
  3. optionally (--retry) ONE careful, headless, concurrency-1 re-measurement of exactly those stores with scripts/measure_store_coverage.py, and the combined coverage after it;
  4. the offline accuracy measurement on 400 saved pages (scripts/measure_saved_pages.py, network blocked);
  5. docs/coverage/POST_CRAWL_REPORT_<date>.md with all of it, ready to hand to a reviewer.

    python scripts/post_crawl_report.py [--retry]
"""
import argparse
import gzip
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DOCS = BACKEND.parent / "docs" / "coverage"
CLEAN = ("VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "OUT_OF_STOCK")
PRICED = CLEAN + ("DOM_ONLY",)


def load(path: Path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def tally(rows) -> dict:
    counts = Counter(r.get("outcome") or "UNKNOWN" for r in rows)
    n = max(1, len(rows))
    clean, priced = sum(counts[k] for k in CLEAN), sum(counts[k] for k in PRICED)
    def _reader_only(r) -> bool:
        """Priced ONLY through a third-party reader (r.jina.ai, layer L5_EDGE_READER): the shipped default (ALLOW_THIRD_PARTY_READERS=false) would not have produced that price."""
        priced_pages = [p for p in (r.get("pages") or []) if p.get("price")]
        return bool(priced_pages) and all("READER" in str(p.get("layer") or "").upper() for p in priced_pages)
    reader_only = sum(1 for r in rows if (r.get("outcome") in PRICED) and r.get("outcome") not in ("OUT_OF_STOCK",) and _reader_only(r))
    out_of_stock = counts["OUT_OF_STOCK"]      # a page that was read properly and says "unavailable": it counts as "working" but has NO price
    return {"stores": len(rows), "counts": dict(counts.most_common()), "clean": clean, "clean_pct": round(100 * clean / n, 1), "priced": priced, "priced_pct": round(100 * priced / n, 1),
            "priced_clean": clean - out_of_stock, "priced_clean_pct": round(100 * (clean - out_of_stock) / n, 1), "priced_all": priced - out_of_stock, "priced_all_pct": round(100 * (priced - out_of_stock) / n, 1),
            "reader_only": reader_only, "priced_all_no_reader": priced - out_of_stock - reader_only, "priced_all_no_reader_pct": round(100 * (priced - out_of_stock - reader_only) / n, 1)}


def read_saved(folder: Path, domain: str, url: str):
    import hashlib
    stem = folder / domain / hashlib.sha1(url.encode()).hexdigest()[:12]
    gz, plain = Path(str(stem) + ".html.gz"), Path(str(stem) + ".html")
    if gz.exists():
        return gzip.open(gz, "rt", encoding="utf-8", errors="replace").read()
    if plain.exists():
        return plain.read_text(encoding="utf-8", errors="replace")
    return None


def network_error_stores(rows, folder: Path):
    sys.path.insert(0, str(BACKEND))
    from app.scraper.cascade_helpers import is_browser_error_page
    out = []
    for r in rows:
        if r.get("outcome") not in ("NO_PRICE", "UNREACHABLE", "NO_PRODUCT_FOUND"):
            continue
        seen = bad = 0
        for pg in r.get("pages") or []:
            html = read_saved(folder, r.get("domain") or "", pg.get("url") or "")
            if html is None:
                continue
            seen += 1
            bad += bool(is_browser_error_page(html))
        if seen and bad == seen:
            out.append(r["domain"])
    return sorted(set(out))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", default=str(BACKEND / "coverage_2000.jsonl"))
    ap.add_argument("--retry", action="store_true", help="run ONE careful headless concurrency-1 re-measurement of the network-error stores")
    ap.add_argument("--sample", type=int, default=400)
    a = ap.parse_args()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    jsonl = Path(a.jsonl)
    rows = load(jsonl)
    base = tally(rows)
    stores = network_error_stores(rows, Path(str(jsonl) + ".html"))
    retry_file = DOCS / "retry_network_errors.txt"
    retry_file.write_text("\n".join(stores) + "\n", encoding="utf-8")
    retry = None
    if a.retry and stores:
        out = BACKEND / f"coverage_retry_{today}.jsonl"
        subprocess.run([sys.executable, str(BACKEND / "scripts" / "measure_store_coverage.py"), "--domains", ",".join(stores), "--concurrency", "1", "--max-products", "1", "--out", str(out)], cwd=str(BACKEND), check=False)
        if out.exists():
            retry_rows = load(out)
            better = {r["domain"]: r for r in retry_rows if r.get("outcome") in PRICED}
            merged = [better.get(r.get("domain"), r) for r in rows]
            retry = {"retried": len(stores), "now_priced": len(better), "combined": tally(merged)}
    measure_out = DOCS / f"saved_page_measure_{today}_post_crawl.json"
    subprocess.run([sys.executable, str(BACKEND / "scripts" / "measure_saved_pages.py"), "--jsonl", str(jsonl), "--sample", str(a.sample), "--out", str(measure_out)], cwd=str(BACKEND), check=False, stdout=subprocess.DEVNULL)
    measure = json.loads(measure_out.read_text(encoding="utf-8")) if measure_out.exists() else {}
    lines = [f"# Post-crawl report {today}", "", f"Source: `{jsonl.name}` ({base['stores']} stores).", "", "## Coverage", "",
             f"- WORKING (the owner's definition: the store's page was read properly; includes {base['counts'].get('OUT_OF_STOCK', 0)} pages that say unavailable and carry NO price): **{base['clean']} / {base['stores']} = {base['clean_pct']}%**",
             f"- priced and clean (verified, corroborated or from the store's own feed; a real price, no out-of-stock pages): **{base['priced_clean']} / {base['stores']} = {base['priced_clean_pct']}%**",
             f"- priced incl. single-source DOM_ONLY (a real price, no out-of-stock pages): **{base['priced_all']} / {base['stores']} = {base['priced_all_pct']}%**",
             f"- priced incl. single-source, WITHOUT the {base['reader_only']} stores priced only through a third-party reader (the shipped default has it off): **{base['priced_all_no_reader']} / {base['stores']} = {base['priced_all_no_reader_pct']}%**",
             f"- (working + single-source, the older headline: {base['priced']} / {base['stores']} = {base['priced_pct']}%)", "- outcomes: " + ", ".join(f"{k} {v}" for k, v in base["counts"].items()), "",
             f"## Stores that failed only on network errors: {len(stores)}", "", "(`docs/coverage/retry_network_errors.txt`; no store was contacted to find them)", ""]
    if retry:
        c = retry["combined"]
        lines += [f"Retried {retry['retried']} of them (headless, one at a time): {retry['now_priced']} now priced. **Combined: clean {c['clean']} / {c['stores']} = {c['clean_pct']}%, priced {c['priced']} = {c['priced_pct']}%**", ""]
    else:
        lines += ["Not retried yet. Run: `python scripts/post_crawl_report.py --retry` (one careful, headless, concurrency-1 pass over exactly these stores).", ""]
    if measure:
        lines += ["## Offline accuracy on a random sample of saved pages (network blocked)", "", f"- pages sampled {measure.get('sampled')}, read without error {measure.get('pages')}, errors {measure.get('error') or 0}, priced {measure.get('priced', (measure.get('pages') or 0) - (measure.get('no_price_now') or 0))}",
                  f"- stock known {measure.get('stock_known_pct')}% (inferred from a clean price: {measure.get('stock_inferred_pct')}%)",
                  f"- price spelled out in the page's own text: {measure.get('price_on_page_pct')}% (weak check)", f"- in-stock answers whose raw page text also has out-of-stock words (upper bound): {measure.get('suspect_in_stock_pct_of_in_stock')}%", ""]
    (DOCS / f"POST_CRAWL_REPORT_{today}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
