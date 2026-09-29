"""
Cleanse all hardcoded tracked things, groups, items, and listings from database.
Leaves only the 850 canonical stores (reset to UNVERIFIED) and authentic users.
"""
import sqlite3

db = r'c:\Users\siddh\Desktop\Sid Project\Python\Antigravity\pricehound\backend\pricehound.db'
conn = sqlite3.connect(db)
c = conn.cursor()
c.execute("PRAGMA foreign_keys = ON;")

print("=== WIPING ALL HARDCODED TRACKED ITEMS ===")

tables_to_clear = [
    "deal_note_votes",
    "deal_notes",
    "pending_digest_notifications",
    "price_alerts",
    "price_histories",
    "product_group_items",
    "product_groups",
    "products",
    "reviews",
    "scrape_attempts",
    "spec_alerts",
    "store_products",
    "user_purchases",
    "vault_sessions",
    "watchlist_items",
    "wishlists",
]

for table in tables_to_clear:
    c.execute(f"DELETE FROM {table};")
    print(f"[✓] Cleared {table}: {c.rowcount} rows removed")

# Reset all stores to UNVERIFIED and verified_product_count = 0
c.execute("""
    UPDATE stores
    SET status = 'UNVERIFIED',
        verified_product_count = 0;
""")
print(f"[✓] Reset {c.rowcount} stores to UNVERIFIED, count=0")

conn.commit()

# Final audit
print("\n=== POST-WIPE AUDIT ===")
for table in tables_to_clear:
    cnt = c.execute(f"SELECT count(*) FROM {table};").fetchone()[0]
    print(f"  {table}: {cnt}")

stores_cnt = c.execute("SELECT count(*) FROM stores;").fetchone()[0]
print(f"  stores: {stores_cnt}")
supported_cnt = c.execute("SELECT count(*) FROM stores WHERE status = 'SUPPORTED';").fetchone()[0]
print(f"  supported stores: {supported_cnt}")

conn.close()
print("\n[COMPLETE] All hardcoded tracked things and synthetic data wiped.")
