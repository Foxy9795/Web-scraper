"""Builds compact text digests of saved pages for an INDEPENDENT reader (a person or a cheap LLM) that has never seen PriceHound's parser.

For each row of the hand-check sheet whose page was saved by the crawl, the digest keeps: the page title, the first lines of visible text, and every visible line that carries a price-looking
number or stock wording (with its neighbours), capped at ~3,500 characters. Nothing is fetched: it is built from the saved HTML only. The reader answers what price the MAIN product
shows and whether it can be bought; `score_labels` compares those answers with PriceHound's saved price and stock.

    python scripts/make_labeler_input.py --sheet ../docs/coverage/handcheck_2026-10-30.csv --jsonl coverage_2000.jsonl --n 60 --parts 2 --out ../docs/coverage/labeler
"""
import argparse
import csv
import gzip
import hashlib
import json
import random
import re
import sys
from pathlib import Path

PRICE_LINE = re.compile(r"(?:[$€£₹¥]|usd|eur|gbp|inr|rs\.?|aed|sar|aud|cad|sgd|chf|sek|nok|dkk|pln|brl|mxn|jpy|krw|zł|kr\b)\s?\d|\d[\d.,\s]*\s?(?:[$€£₹¥]|usd|eur|gbp|inr|aed|sar|zł|kr\b)", re.I)
STOCK_LINE = re.compile(r"in stock|out of stock|sold out|unavailable|add to (?:cart|bag|basket)|buy now|notify me|only \d+ left|backorder|pre-?order|available|nicht verf|auf lager|en stock|disponible|agotado|esaurito|品切れ|在庫|缺货|нет в наличии", re.I)


def digest(html: str, limit: int = 3500) -> dict:
    title = re.search(r"<title[^>]*>(.*?)</title>", html[:200000], re.S | re.I)
    body = re.sub(r"<(script|style|noscript|template|svg)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    body = re.sub(r"<(?:br|/p|/div|/li|/tr|/h\d|/section|/button|/span)[^>]*>", "\n", body, flags=re.I)
    text = re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"<[^>]+>", " ", body))
    lines = [ln.strip() for ln in text.split("\n") if ln.strip() and len(ln.strip()) < 220]
    keep, seen = [], set()
    for i, ln in enumerate(lines):
        if i < 12 or PRICE_LINE.search(ln) or STOCK_LINE.search(ln):
            for j in (i - 1, i, i + 1):
                if 0 <= j < len(lines) and j not in seen:
                    seen.add(j)
                    keep.append(lines[j])
    out, total = [], 0
    for ln in keep:
        if total + len(ln) > limit:
            break
        out.append(ln)
        total += len(ln) + 1
    offers = re.findall(r'"(?:price|lowPrice)"\s*:\s*"?([\d.,]+)"?[^{}]{0,120}?"priceCurrency"\s*:\s*"([A-Z]{3})"', html[:900000])[:4]
    avail = re.findall(r'"availability"\s*:\s*"[^"]*?/?([A-Za-z]+)"', html[:900000])[:4]
    return {"page_title": re.sub(r"\s+", " ", title.group(1)).strip()[:160] if title else "", "structured_offers": offers, "structured_availability": avail, "visible_lines": out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--jsonl", default="coverage_2000.jsonl")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--parts", type=int, default=2)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", required=True, help="path prefix: writes <out>_input_<k>.json")
    a = ap.parse_args()
    jsonl = Path(a.jsonl)
    folder = Path(str(jsonl) + ".html")
    domain_of = {}
    for line in jsonl.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        for pg in row.get("pages") or []:
            if pg.get("url"):
                domain_of[pg["url"]] = row.get("domain") or ""
    rows = list(csv.DictReader(open(a.sheet, newline="", encoding="utf-8-sig")))
    items = []
    for r in rows:
        d = domain_of.get(r["url"])
        if not d:
            continue
        stem = folder / d / hashlib.sha1(r["url"].encode()).hexdigest()[:12]
        gz, plain = Path(str(stem) + ".html.gz"), Path(str(stem) + ".html")
        if gz.exists():
            html = gzip.open(gz, "rt", encoding="utf-8", errors="replace").read()
        elif plain.exists():
            html = plain.read_text(encoding="utf-8", errors="replace")
        else:
            continue
        items.append({"id": int(r["id"]), "url": r["url"], "digest": digest(html)})
    random.Random(a.seed).shuffle(items)
    items = items[: a.n]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for k in range(a.parts):
        part = items[k::a.parts]
        Path(f"{out}_input_{k + 1}.json").write_text(json.dumps(part, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(items)} digests with a saved page (of {len(rows)} sheet rows) -> {a.parts} files; avg chars {sum(len(json.dumps(i)) for i in items) // max(1, len(items))}")


if __name__ == "__main__":
    sys.exit(main())
