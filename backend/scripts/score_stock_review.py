"""Compares PriceHound's stock answers (in_stock / in_stock_inferred / out_of_stock) with an independent reader's labels (stockreview_output_*.json) as a confusion table, and lists
every disagreement with the reader's evidence phrase, so each can be judged and the rule behind it fixed.

    python scripts/score_stock_review.py --sheet ../docs/coverage/stock_review_sheet.csv --labels ../docs/coverage/stockreview_output_1.json ../docs/coverage/stockreview_output_2.json
"""
import argparse
import collections
import csv
import json
import sys
from pathlib import Path


def confusion(sheet_rows, labels):
    by_id = {int(r["id"]): r for r in sheet_rows}
    table = collections.defaultdict(collections.Counter)
    disagreements = []
    for lab in labels:
        base = by_id.get(int(lab["id"]))
        if base is None:
            continue
        ours, theirs = base["our_stock"], lab.get("stock") or "unknown"
        table[ours][theirs] += 1
        agree = (ours.startswith("in_stock") and theirs == "in_stock") or (ours == "out_of_stock" and theirs == "out_of_stock")
        if theirs in ("in_stock", "out_of_stock") and not agree:
            disagreements.append({"id": base["id"], "store": base["store"], "url": base["url"], "ours": ours, "reader": theirs, "confidence": lab.get("confidence"), "evidence": lab.get("evidence")})
    return {k: dict(v) for k, v in table.items()}, disagreements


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
    table, dis = confusion(sheet, labels)
    result = {"reader": "automated second reader on text digests of saved pages (not a human, not live)", "labelled": len(labels), "confusion_ours_vs_reader": table, "disagreements": dis}
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
