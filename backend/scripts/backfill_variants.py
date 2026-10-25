"""Fill store_products.variants_json for listings whose page the extension has already sent (the saved copies in data_app/extension_pages).

No store is contacted: the HTML comes from disk. A listing is updated only when a saved page's source address is exactly that listing's address and the page
yields a snapshot. Dry run unless --apply.
"""
import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.variants_store import snapshot_from_html  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "pricehound.db"))
    ap.add_argument("--pages", default=str(ROOT / "data_app" / "extension_pages"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    listings = {row[1]: row[0] for row in con.execute("select id, url from store_products where variants_json is null")}
    updates = []
    for page in sorted(Path(args.pages).glob("*.html")):
        text = page.read_text(encoding="utf-8", errors="ignore")
        m = re.match(r"\s*<!--\s*source:\s*(\S+)", text)
        if not m or m.group(1) not in listings:
            continue
        snap = snapshot_from_html(text, m.group(1))
        if snap:
            updates.append((snap, listings.pop(m.group(1)), page.name))
    for _snap, listing_id, name in updates:
        print(f"listing {listing_id}: variants read from {name}")
    print(f"{len(updates)} listing(s) would be updated")
    if args.apply:
        for snap, listing_id, _name in updates:
            con.execute("update store_products set variants_json=? where id=?", (snap, listing_id))
        con.commit()
        print("applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
