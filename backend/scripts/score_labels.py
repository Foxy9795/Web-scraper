"""Scores PriceHound's saved price and stock against an independent reader's labels (labeler_output_*.json from make_labeler_input.py), using the same rules as handcheck_score.

The reader here is an automated one (a cheap LLM reading a text digest of the saved page), NOT a person looking at the live page: it is a second reader, not ground truth. Report it as such.

    python scripts/score_labels.py --sheet ../docs/coverage/handcheck_2026-10-30.csv --labels ../docs/coverage/labeler_output_1.json ../docs/coverage/labeler_output_2.json --out ../docs/coverage/labeler_result_2026-10-30.json
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from handcheck_score import score  # noqa: E402


def build_rows(sheet_rows, labels, only_confident=False):
    by_id = {int(r["id"]): r for r in sheet_rows}
    rows, skipped = [], 0
    for lab in labels:
        base = by_id.get(int(lab["id"]))
        if base is None:
            continue
        if only_confident and lab.get("confidence") not in ("high", "medium"):
            skipped += 1
            continue
        price = lab.get("price")
        stock = lab.get("stock") if lab.get("stock") in ("in_stock", "out_of_stock") else ""
        rows.append({**base, "your_price": "" if price in (None, "") else str(price), "your_stock": stock})
    return rows, skipped


NOT_PRODUCT = ("not a product", "category", "list page", "listing", "promo", "calculator", "booking", "store locator", "branch", "trade-in", "landing", "collection", "search results", "block", "captcha")


def strict_price(sheet_rows, labels) -> dict:
    """A stricter price figure. The plain score drops every row where either side has no price, so a page PriceHound priced but the reader says is not a product page (a category, a booking
    form, a trade-in promo) is silently left out of the denominator. Here such a row counts as WRONG when the reader's note says so with medium or high confidence."""
    by_id = {int(r["id"]): r for r in sheet_rows}
    both = right = bad_page = 0
    for lab in labels:
        base = by_id.get(int(lab["id"]))
        if base is None:
            continue
        try:
            ours = float(base.get("our_price") or 0)
        except ValueError:
            ours = 0.0
        theirs = lab.get("price")
        if ours and theirs not in (None, ""):
            both += 1
            right += abs(ours - float(theirs)) <= 0.01 * float(theirs)
        elif ours and theirs in (None, "") and lab.get("confidence") in ("high", "medium") and any(k in (lab.get("note") or "").lower() for k in NOT_PRODUCT):
            bad_page += 1
    n = both + bad_page
    from handcheck_score import wilson
    return {"rows_with_both_prices": both, "right": right, "priced_but_reader_says_not_a_product_page": bad_page,
            "strict_accuracy_pct": round(100 * right / n, 1) if n else None, "strict_accuracy_95ci_pct": wilson(right, n),
            "note": "strict = right / (rows with both prices + rows PriceHound priced that the reader calls a non-product page)"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--labels", nargs="+", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    sheet = list(csv.DictReader(open(a.sheet, newline="", encoding="utf-8-sig")))
    labels = []
    for f in a.labels:
        labels += json.loads(Path(f).read_text(encoding="utf-8"))
    result = {"reader": "automated second reader (LLM on a text digest of the saved page), not a human on the live page", "labelled": len(labels)}
    for name, conf in (("all_labels", False), ("confident_labels_only", True)):
        rows, skipped = build_rows(sheet, labels, conf)
        result[name] = {"rows": len(rows), "skipped_low_confidence": skipped, **score(rows)}
    result["strict_price"] = strict_price(sheet, labels)
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
