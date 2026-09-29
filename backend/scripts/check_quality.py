"""Check DB quality after batch ingestion."""
import sqlite3

con = sqlite3.connect("pricehound.db")
c = con.cursor()

# Table counts
for t in ["products", "store_products", "stores", "wishlists", "price_histories"]:
    c.execute(f"SELECT count(*) FROM {t}")
    print(f"{t}: {c.fetchone()[0]}")

# Quality checks
c.execute("SELECT count(*) FROM products WHERE image_url IS NULL OR image_url = ''")
print(f"\nProducts with no image: {c.fetchone()[0]}")

c.execute("SELECT count(*) FROM store_products WHERE current_price > 50000")
print(f"Unreasonable prices (>50k): {c.fetchone()[0]}")

c.execute("SELECT count(*) FROM store_products WHERE current_price < 1")
print(f"Too-low prices (<1): {c.fetchone()[0]}")

# Show bad price entries
print("\n--- Prices > $50,000 (likely parsing errors) ---")
rows = c.execute("""
    SELECT s.name, p.title, sp.current_price, sp.url 
    FROM store_products sp 
    JOIN stores s ON s.id = sp.store_id 
    JOIN products p ON p.id = sp.product_id 
    WHERE sp.current_price > 50000
    ORDER BY sp.current_price DESC
""").fetchall()
for r in rows:
    print(f"  {r[0]:30s} | ${r[2]:>12.2f} | {r[1][:40]}")

# Show entries with generic/bad titles
print("\n--- Generic titles (likely homepage scrapes, not products) ---")
rows = c.execute("""
    SELECT s.name, p.title, sp.current_price
    FROM store_products sp
    JOIN stores s ON s.id = sp.store_id
    JOIN products p ON p.id = sp.product_id
    WHERE length(p.title) < 15
    OR p.title LIKE '%Official Website%'
    OR p.title LIKE '%Home page%'
    OR p.title LIKE '%Shop %' AND length(p.title) < 30
    LIMIT 30
""").fetchall()
for r in rows:
    print(f"  {r[0]:30s} | ${r[2]:>10.2f} | {r[1][:50]}")

# Count unique store coverage
c.execute("""
    SELECT count(DISTINCT s.id) FROM store_products sp
    JOIN stores s ON s.id = sp.store_id
""")
print(f"\nUnique stores with products: {c.fetchone()[0]}")

# Layer breakdown
print("\n--- Discovery layer breakdown ---")
rows = c.execute("""
    SELECT sp.scrape_layer_used, count(*) as cnt
    FROM store_products sp
    GROUP BY sp.scrape_layer_used
    ORDER BY cnt DESC
""").fetchall()
for r in rows:
    print(f"  {r[0]:30s} | {r[1]}")

con.close()
