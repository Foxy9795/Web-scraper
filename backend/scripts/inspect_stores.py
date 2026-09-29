import sqlite3

conn = sqlite3.connect("pricehound.db")
c = conn.cursor()

check_stores = [
    "amazon.com", "bestbuy.com", "walmart.com", "newegg.com",
    "bhphotovideo.com", "microcenter.com", "target.com",
    "nike.com", "apple.com", "currys.co.uk", "adorama.com",
    "gamestop.com", "sephora.com", "footlocker.com"
]

print("Checking store domains in pricehound.db:")
for domain in check_stores:
    row = c.execute("SELECT id, name, domain, tier, country FROM stores WHERE domain LIKE ?", (f"%{domain}%",)).fetchone()
    if row:
        print(f"  FOUND: #{row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]}")
    else:
        print(f"  MISSING: {domain}")

conn.close()
