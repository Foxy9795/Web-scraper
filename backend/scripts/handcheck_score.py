"""Scores a filled hand-check sheet (scripts/handcheck_sheet.py): price accuracy and stock accuracy, measured against what a person saw on the live pages.

    python scripts/handcheck_score.py ../docs/coverage/handcheck_2026-10-31.csv --out ../docs/coverage/handcheck_2026-10-31_result.json

A price is RIGHT when it is within 1% of what you typed (same currency assumed: type the page's own figure). Rows you left empty are not counted. `page_gone` rows are reported
separately (a 404 is not a wrong price). Stock is RIGHT when it equals what you typed; 'unknown' from PriceHound counts as not answered, not as right.
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path


def _num(text: str):
    t = (text or "").strip().replace(" ", "")
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".") if len(t.split(",")[-1]) <= 2 else t.replace(",", "")
    try:
        return float("".join(ch for ch in t if ch.isdigit() or ch in ".-"))
    except ValueError:
        return None


def wilson(k: int, n: int, z: float = 1.96):
    """95% confidence interval of a proportion (so '190 of 200' is not mistaken for exactly 95%)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(100 * (centre - half), 1), round(100 * (centre + half), 1))


def score(rows) -> dict:
    price_checked = price_right = gone = stock_checked = stock_right = stock_unknown = 0
    wrong = []
    for r in rows:
        mine, yours = _num(r.get("our_price")), _num(r.get("your_price"))
        ys = (r.get("your_stock") or "").strip().lower()
        if ys == "page_gone":
            gone += 1
            continue
        if yours is not None and mine:
            price_checked += 1
            if abs(mine - yours) <= 0.01 * yours:
                price_right += 1
            else:
                wrong.append({"id": r.get("id"), "store": r.get("store"), "url": r.get("url"), "ours": mine, "yours": yours})
        ours = (r.get("our_stock") or "").strip().lower()
        if ys in ("in_stock", "out_of_stock"):
            if ours in ("in_stock", "out_of_stock"):
                stock_checked += 1
                stock_right += ours == ys
            else:
                stock_unknown += 1
    return {
        "price_checked": price_checked, "price_right": price_right, "price_accuracy_pct": round(100 * price_right / price_checked, 1) if price_checked else None,
        "price_accuracy_95ci_pct": wilson(price_right, price_checked), "wrong_price_examples": wrong[:30], "page_gone": gone,
        "stock_checked": stock_checked, "stock_right": stock_right, "stock_accuracy_pct": round(100 * stock_right / stock_checked, 1) if stock_checked else None,
        "stock_accuracy_95ci_pct": wilson(stock_right, stock_checked), "stock_unknown_by_pricehound": stock_unknown,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    with open(a.csv, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    result = score(rows)
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
