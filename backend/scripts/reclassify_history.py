"""Re-judge each listing's price history against the median of its own readings (price_sanity.reference_price).

A reading below half or above 2.5x the listing's median is marked FLAGGED_ANOMALY; a flagged reading inside that band goes back to SCRAPED_LIVE.
Dry run by default (read-only, prints every change). `--apply` writes the changes and a JSON undo file next to the database.
Needs 5+ readings per listing (12+ to un-flag one), in the listing's own currency, so a short or mixed history is never touched.
"""
import argparse
import json
import sqlite3
import statistics
import sys
from collections import defaultdict
from pathlib import Path

LOW, HIGH, MIN_ROWS, MIN_ROWS_TO_UNFLAG = 0.5, 2.5, 5, 12   # a short, polluted history (Newegg: a sponsored price flagged twice) must not be un-flagged


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(Path(__file__).resolve().parents[1] / "pricehound.db"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    con = sqlite3.connect(f"file:{args.db}?mode={'rw' if args.apply else 'ro'}", uri=True)
    rows = con.execute("select id, store_product_id, price, currency, data_source from price_histories order by store_product_id, recorded_at").fetchall()
    by_listing = defaultdict(list)
    for r in rows:
        by_listing[r[1]].append(r)
    changes = []
    for listing_id, items in by_listing.items():
        if len(items) < MIN_ROWS or len({i[3] for i in items}) > 1:
            continue
        median = statistics.median(i[2] for i in items)
        for rid, _, price, _cur, source in items:
            bad = price < LOW * median or price > HIGH * median
            if bad and source != "FLAGGED_ANOMALY":
                changes.append({"id": rid, "listing": listing_id, "price": price, "median": median, "from": source, "to": "FLAGGED_ANOMALY"})
            elif not bad and source == "FLAGGED_ANOMALY" and len(items) >= MIN_ROWS_TO_UNFLAG:
                changes.append({"id": rid, "listing": listing_id, "price": price, "median": median, "from": source, "to": "SCRAPED_LIVE"})
    for c in changes:
        print(f"listing {c['listing']:>4} row {c['id']:>5} price {c['price']:>10} (median {c['median']}) {c['from']} -> {c['to']}")
    print(f"{len(changes)} change(s)")
    if args.apply and changes:
        undo = Path(args.db).with_name("reclassify_history_undo.json")
        undo.write_text(json.dumps(changes, indent=1))
        for c in changes:
            con.execute("update price_histories set data_source=? where id=?", (c["to"], c["id"]))
        con.commit()
        print(f"applied; undo file {undo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
