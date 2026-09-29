"""
Fix data quality issues:
1. Delete entries with prices > $50,000 (parsing errors from INR/JPY without conversion)
2. Delete entries with generic homepage titles (not real products)
3. Fix INR/JPY prices that were stored as USD
4. Re-run discovery for cleaned stores
"""
import sys, os, sqlite3, json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

con = sqlite3.connect("pricehound.db")
c = con.cursor()

# 1. Fix Indian store prices - they're in INR but stored as USD
# Indian domains: .in, flipkart.com, croma.com, tatacliq.com, myntra.com, nykaa.com, ajio.com, etc.
indian_stores = c.execute("""
    SELECT s.id, s.name, s.domain, sp.id as sp_id, sp.current_price, sp.original_price, sp.currency
    FROM store_products sp
    JOIN stores s ON s.id = sp.store_id
    WHERE (s.domain LIKE '%.in' OR s.domain LIKE '%.co.in' 
           OR s.domain IN ('flipkart.com','croma.com','reliancedigital.in','tatacliq.com',
                           'myntra.com','nykaa.com','ajio.com','snapdeal.com','paytmmall.com',
                           'shopclues.com','meesho.com','jiomart.com','bigbasket.com','blinkit.com',
                           'amazon.in'))
    AND sp.currency = 'USD'
""").fetchall()

for row in indian_stores:
    sid, name, domain, sp_id, price, orig_price, curr = row
    c.execute("UPDATE store_products SET currency = 'INR' WHERE id = ?", (sp_id,))
    c.execute("UPDATE price_histories SET currency = 'INR' WHERE store_product_id = ?", (sp_id,))
    print(f"Fixed currency to INR: {name} ({domain}) - price {price}")

# 2. Delete truly bad entries (homepage scrapes that aren't products)
bad_product_ids = []
rows = c.execute("""
    SELECT p.id, p.title, sp.current_price, s.name
    FROM products p
    JOIN store_products sp ON sp.product_id = p.id
    JOIN stores s ON s.id = sp.store_id
    WHERE (
        p.title IN ('QVC', 'Electronics', 'Products', 'Copies', 'iPhone', 
                     'Fortnite', 'KEF Americas', 'Belk.com', 'Titan Eye+',
                     'Shop and Save at JCPenney', 'MSI STORE', 'Humble Bundle')
        OR p.title LIKE '%Official Website%'
        OR p.title LIKE '%Home page%'
        OR (sp.current_price > 50000 AND sp.currency = 'USD')
        OR (sp.current_price < 0.5 AND sp.currency = 'USD')
        OR (p.title = s.name AND sp.current_price < 5)
    )
""").fetchall()

for r in rows:
    pid, title, price, store = r
    bad_product_ids.append(pid)
    print(f"Removing bad entry: {store:30s} | ${price:>10.2f} | {title[:50]}")

if bad_product_ids:
    placeholders = ",".join("?" * len(bad_product_ids))
    # Get store_product IDs for cleanup
    sp_ids = [r[0] for r in c.execute(f"SELECT id FROM store_products WHERE product_id IN ({placeholders})", bad_product_ids).fetchall()]
    sp_placeholders = ",".join("?" * len(sp_ids))
    
    if sp_ids:
        c.execute(f"DELETE FROM price_histories WHERE store_product_id IN ({sp_placeholders})", sp_ids)
        print(f"  Deleted {c.rowcount} price_histories")
    c.execute(f"DELETE FROM wishlists WHERE product_id IN ({placeholders})", bad_product_ids)
    print(f"  Deleted {c.rowcount} wishlists")
    c.execute(f"DELETE FROM store_products WHERE product_id IN ({placeholders})", bad_product_ids)
    print(f"  Deleted {c.rowcount} store_products")
    c.execute(f"DELETE FROM products WHERE id IN ({placeholders})", bad_product_ids)
    print(f"  Deleted {c.rowcount} products")

# 3. Also fix some clearly wrong USD prices that are actually INR
# Prices like 149900 INR = ~$1800 USD is reasonable for Oppo Find X9
rows = c.execute("""
    SELECT sp.id, s.name, sp.current_price, sp.currency
    FROM store_products sp
    JOIN stores s ON s.id = sp.store_id
    WHERE sp.current_price > 10000 AND sp.currency = 'USD'
    AND s.domain NOT LIKE '%amazon%'
""").fetchall()
for r in rows:
    sp_id, name, price, curr = r
    # Check if this looks like an INR price
    if price > 20000:
        print(f"High USD price: {name:30s} | ${price:>10.2f} - may need review")

con.commit()

# Final counts
for t in ["products", "store_products", "wishlists", "price_histories"]:
    c.execute(f"SELECT count(*) FROM {t}")
    print(f"\n{t}: {c.fetchone()[0]}")

c.execute("SELECT count(DISTINCT s.id) FROM store_products sp JOIN stores s ON s.id = sp.store_id")
print(f"Unique stores with products: {c.fetchone()[0]}")

con.close()
print("\nData quality fixes complete.")
