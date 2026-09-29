import sqlite3
import os

db_path = "pricehound.db"
if not os.path.exists(db_path):
    print("Database does not exist.")
    exit(0)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Enable foreign keys
cursor.execute("PRAGMA foreign_keys = ON;")

print("=== REMOVING CURRENT TRACKED PRODUCTS & LISTINGS ===")

# Delete child tables first
cursor.execute("DELETE FROM wishlists;")
print(f"Purged wishlists: {cursor.rowcount} rows")

cursor.execute("DELETE FROM price_alerts;")
print(f"Purged price_alerts: {cursor.rowcount} rows")

cursor.execute("DELETE FROM product_group_items;")
print(f"Purged product_group_items: {cursor.rowcount} rows")

cursor.execute("DELETE FROM price_histories;")
print(f"Purged price_histories: {cursor.rowcount} rows")

cursor.execute("DELETE FROM store_products;")
print(f"Purged store_products: {cursor.rowcount} rows")

cursor.execute("DELETE FROM products;")
print(f"Purged products: {cursor.rowcount} rows")

# Reset store verified product counts
cursor.execute("UPDATE stores SET verified_product_count = 0;")
print(f"Reset stores verified_product_count to 0 for {cursor.rowcount} stores.")

conn.commit()

# Verify counts
print("\n--- DATABASE VERIFICATION AFTER PURGE ---")
for t in ["products", "store_products", "price_histories", "wishlists", "price_alerts", "stores"]:
    cnt = cursor.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    print(f"  {t}: {cnt} rows")

conn.close()
print("=== PURGE COMPLETE ===")
