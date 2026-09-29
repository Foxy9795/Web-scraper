"""Fix remaining INR prices stored as USD for Indian brand stores."""
import sqlite3

con = sqlite3.connect("pricehound.db")
c = con.cursor()

# Fix Indian brand stores with high "USD" prices that are actually INR
indian_brand_domains = [
    'woodenstreet.com', 'theitdepot.com', 'mi.com', 'urbanladder.com',
    'klipsch.com', 'marshallheadphones.com', 'hifiman.com',
    'girias.in', 'vijaysales.com', 'poorvika.com', 'croma.com',
    'reliancedigital.in', 'oppo.com', 'vivo.com', 'realme.com',
    'oneplus.in', 'samsung.com/in', 'apple.com/in', 'asus.com/in',
    'lenovo.com/in', 'dell.com/en-in', 'hp.com/in-en/shop',
    'acer.com', 'asics.com/in', 'bata.com/in', 'ikea.com/in/en',
    'pepperfry.com', 'lenskart.com', 'pharmeasy.in', 'netmeds.com',
    'beardo.in', 'bewakoof.com', 'snitch.co.in', 'libas.in',
    'crossbeats.com', 'boAt-lifestyle.com', 'noise.com',
    'fire-boltt.com', 'fastrack.in', 'titan.co.in', 'tanishq.co.in',
    'mivi.in', 'zebronics.com',
]

rows = c.execute("""
    SELECT sp.id, s.name, s.domain, sp.current_price, sp.currency
    FROM store_products sp
    JOIN stores s ON s.id = sp.store_id
    WHERE sp.currency = 'USD' AND sp.current_price > 5000
""").fetchall()

for sp_id, name, domain, price, curr in rows:
    d = domain.lower().split("/")[0].replace("www.", "").strip()
    # Check if it's an Indian store
    is_indian = (d.endswith(".in") or d.endswith(".co.in") or 
                 any(d == ibd or d.startswith(ibd.split("/")[0]) for ibd in indian_brand_domains) or
                 "india" in name.lower())
    if is_indian:
        c.execute("UPDATE store_products SET currency = 'INR' WHERE id = ?", (sp_id,))
        c.execute("UPDATE price_histories SET currency = 'INR' WHERE store_product_id = ?", (sp_id,))
        print(f"Fixed to INR: {name:30s} | {price:>10.2f} INR")
    elif price > 50000:
        # Non-Indian store with >$50k USD is likely a parsing error - delete
        c.execute("SELECT product_id FROM store_products WHERE id = ?", (sp_id,))
        pid = c.fetchone()[0]
        c.execute("DELETE FROM price_histories WHERE store_product_id = ?", (sp_id,))
        c.execute("DELETE FROM wishlists WHERE product_id = ?", (pid,))
        c.execute("DELETE FROM store_products WHERE id = ?", (sp_id,))
        c.execute("DELETE FROM products WHERE id = ?", (pid,))
        print(f"Removed: {name:30s} | ${price:>10.2f} | likely parsing error")

con.commit()

# Final check
c.execute("SELECT count(DISTINCT s.id) FROM store_products sp JOIN stores s ON s.id = sp.store_id")
print(f"\nFinal unique stores with products: {c.fetchone()[0]}")
c.execute("SELECT count(*) FROM products")
print(f"Total products: {c.fetchone()[0]}")
c.execute("SELECT count(*) FROM store_products WHERE current_price > 50000 AND currency = 'USD'")
print(f"Remaining >$50k USD: {c.fetchone()[0]}")

con.close()
