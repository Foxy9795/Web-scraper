"""Replay the human-checked values in a live-store-recheck report against its saved browser HTML.

Run from backend: python scripts/replay_store_check.py ../docs/coverage/live-store-recheck-20261126-124434.json
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

from measure_saved_pages import _block_network


def full_observation(expected):
    """A current price needs both its currency and a known stock state."""
    availability = expected.get("stock")
    if availability not in ("in_stock", "out_of_stock") or "price" not in expected:
        return False
    if expected["price"] is None:
        return availability == "out_of_stock"
    price = expected["price"]
    currency = expected.get("currency")
    return (type(price) in (int, float) and math.isfinite(price) and price > 0
            and isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency) is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--archive", type=Path, help="Override the local capture directory")
    parser.add_argument("--require-all-stores", action="store_true",
                        help="Fail unless every store has a matching, human-checked price and stock or an explicit unavailable result")
    args = parser.parse_args()
    backend = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(backend))
    os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="store-check-replay-"))
    _block_network()
    from app.scraper.cascade import ScraperCascade

    report = json.loads(args.report.read_text(encoding="utf-8"))
    directory = args.archive or backend.parent / report["archive"]
    passed = failed = 0
    checked_stores = set()
    cohort = {store["store"] for store in report["stores"]}
    if len(cohort) != len(report["stores"]) or len(cohort) != report["cohort_size"]:
        parser.error("Store names must be unique and match the reported cohort size")
    for store in report["stores"]:
        for attempt in [store["original"], *store["additional"]]:
            expected = attempt.get("expectation")
            if not expected:
                continue
            try:
                capture = attempt["channels"][attempt.get("verified_channel", "browser")]
                raw = gzip.decompress((directory / capture["capture"]).read_bytes())
                if hashlib.sha256(raw).hexdigest() != capture["sha256"]:
                    raise ValueError("capture checksum mismatch")
                data, _ = ScraperCascade().extract_from_rendered_html(raw.decode("utf-8"), attempt["url"])
                actual = {
                    "title": data.title, "price": data.price, "currency": data.currency,
                    "stock": data.stock_status, "detail": data.availability_detail,
                    "market": data.location_used, "condition_grade": data.condition_grade,
                    "original_price": data.original_price,
                } if data else {}
                ok = all(k in actual and actual[k] == v for k, v in expected.items())
                if not ok:
                    print(f"{store['store']}: expected {expected}, got {actual}")
                elif full_observation(expected):
                    checked_stores.add(store["store"])
            except (KeyError, OSError, ValueError) as exc:
                ok = False
                print(f"{store['store']}: {exc}")
            passed += int(ok)
            failed += int(not ok)
    print(f"{passed} checked captures matched, {failed} failed. Cohort: {report['cohort_size']} stores.")
    if args.require_all_stores:
        missing = sorted(cohort - checked_stores)
        print(f"Complete verified stores: {len(checked_stores)}/{len(cohort)}.")
        if missing:
            print("No complete verified reading: " + ", ".join(missing))
            return 1
    return int(bool(failed) or not passed)


if __name__ == "__main__":
    raise SystemExit(main())
