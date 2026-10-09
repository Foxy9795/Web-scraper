"""
Audit existing listings against the same rules the scraper's trust gate now enforces (app/scraper/trust.py).

    python scripts/audit_listings.py path/to/pricehound.db            # dry run: report only, DB opened read-only
    python scripts/audit_listings.py path/to/pricehound.db --apply    # mark offending rows (backup is written first)

Run it on a COPY of a database first. --apply never deletes anything: it sets `scrape_error` to
"QUARANTINED: <reasons>" and `data_source` to FLAGGED_ANOMALY so the row stops counting towards lows and forecasts;
fabricated rating/review defaults are cleared to NULL (unknown).
"""
import argparse
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scraper.trust import _MAX_PRICE, _DEFAULT_MAX_PRICE, currency_for_domain, is_generic_title  # noqa: E402

FABRICATED_REVIEW_PAIRS = {(4.5, 12), (4.5, 15)}  # written by the removed bulk-ingest scripts


def audit(rows):
    """Returns {listing_id: [(kind, text), ...]} with kind in {"price", "metadata"}."""
    by_price = defaultdict(set)
    for r in rows:
        if r["current_price"] is not None:
            by_price[round(r["current_price"], 2)].add(r["store_id"])
    flagged = {}
    for r in rows:
        reasons = []
        domain = (urlparse(r["url"] or "").netloc or "").lower().removeprefix("www.")
        price, orig, cur = r["current_price"], r["original_price"], (r["currency"] or "USD").upper()
        if is_generic_title(r["title"], domain):
            reasons.append(("price", "page/brand title, not a product"))
        if price is None or price <= 0:
            reasons.append(("price", "no price"))
        else:
            if price <= 2.0:
                reasons.append(("price", f"placeholder-looking price {price}"))
            if price > _MAX_PRICE.get(cur, _DEFAULT_MAX_PRICE):
                reasons.append(("price", f"implausible price {price} {cur}"))
            if price == int(price) and price <= 100 and len(by_price[round(price, 2)]) >= 8:
                reasons.append(("price", f"price {price} shared by {len(by_price[round(price, 2)])} unrelated stores"))
            if orig is not None and orig > price * 10:
                reasons.append(("price", f"list price {orig} is >10x price {price} (scale error)"))
            if orig is not None and orig < price:
                reasons.append(("price", "list price below selling price"))
        expected = currency_for_domain(domain)
        if expected and cur != expected:
            reasons.append(("price", f"currency {cur} on a {expected} storefront ({domain})"))
        if r["scrape_error"] and price:
            reasons.append(("price", "scrape error recorded but a price was kept"))
        if (r["rating"], r["review_count"]) in FABRICATED_REVIEW_PAIRS:
            reasons.append(("metadata", "rating/review count are the bulk-ingest defaults, not scraped"))
        if reasons:
            flagged[r["id"]] = reasons
    return flagged


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    path = Path(args.db).resolve()
    if args.apply:
        backup = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, backup)
        conn = sqlite3.connect(path)
        print(f"backup written: {backup}")
    else:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro&immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT sp.id, sp.store_id, sp.url, sp.current_price, sp.original_price, sp.currency, sp.rating, "
        "sp.review_count, sp.scrape_error, p.title FROM store_products sp JOIN products p ON p.id = sp.product_id"
    ).fetchall()
    flagged = audit(rows)
    price_flagged = {i: [t for k, t in rs if k == "price"] for i, rs in flagged.items() if any(k == "price" for k, _ in rs)}
    meta_flagged = [i for i, rs in flagged.items() if any(k == "metadata" for k, _ in rs)]
    print(f"{len(rows)} listings")
    print(f"  price-integrity problems : {len(price_flagged)} listings")
    print(f"  fabricated rating/reviews: {len(meta_flagged)} listings")
    kinds = Counter(t.split(" ")[0] + " " + t.split(" ")[1] if " " in t else t for ts in price_flagged.values() for t in ts)
    for k, v in kinds.most_common():
        print(f"      {v:4d}  {k}")
    for lid, ts in list(price_flagged.items())[:15]:
        print(f"  #{lid}: " + "; ".join(ts))
    if args.apply:
        for lid, ts in price_flagged.items():
            conn.execute(
                "UPDATE store_products SET scrape_error = ?, data_source = 'FLAGGED_ANOMALY' WHERE id = ?",
                ("QUARANTINED: " + "; ".join(ts)[:470], lid),
            )
        for lid in meta_flagged:
            conn.execute("UPDATE store_products SET rating = NULL, review_count = NULL WHERE id = ?", (lid,))
        conn.commit()
        print(f"{len(price_flagged)} listings quarantined, {len(meta_flagged)} rating/review fields cleared.")
    conn.close()


if __name__ == "__main__":
    main()
