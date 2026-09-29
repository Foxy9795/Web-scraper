import sqlite3
import os

db_path = "pricehound.db"
if not os.path.exists(db_path):
    print("Database pricehound.db does not exist!")
    exit(0)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

tables = [row[0] for row in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("Tables in pricehound.db:", tables)

for t in tables:
    if t.startswith("sqlite_"):
        continue
    cnt = cursor.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    print(f"  {t}: {cnt} rows")

try:
    prods = cursor.execute("SELECT id, title, image_url FROM products").fetchall()
    print(f"\nProducts in DB ({len(prods)} total):")
    for p in prods:
        print(f"  #{p[0]}: {p[1]} | Image: {p[2]}")

    listings = cursor.execute("SELECT id, product_id, current_price, data_source, scrape_layer_used, url FROM store_products").fetchall()
    print(f"\nListings in DB ({len(listings)} total):")
    for l in listings[:20]:
        print(f"  #{l[0]} (Prod #{l[1]}): ${l[2]} | DataSource: {l[3]} | Layer: {l[4]} | URL: {l[5]}")

    users = cursor.execute("SELECT id, email, hashed_password, is_admin FROM users").fetchall()
    print(f"\nUsers in DB ({len(users)} total):")
    for u in users:
        print(f"  #{u[0]}: {u[1]} | Hash: {u[2][:20]}... | Admin: {u[3]}")

    history = cursor.execute("SELECT id, store_product_id, price, data_source, recorded_at FROM price_history").fetchall()
    print(f"\nPrice History rows in DB: {len(history)} total")
    for h in history[:10]:
        print(f"  #{h[0]} Listing #{h[1]}: ${h[2]} | DataSource: {h[3]} | Time: {h[4]}")

except Exception as e:
    print("Query error:", e)

conn.close()
