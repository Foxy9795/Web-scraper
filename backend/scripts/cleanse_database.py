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

print("--- PURGING SYNTHETIC / MOCK SEED DATA FROM PRICEHOUND.DB ---")

# 1. Identify fake products (products with unsplash image URLs or from seed_samples)
fake_prods = cursor.execute(
    "SELECT id, title, image_url FROM products WHERE image_url LIKE '%unsplash%' OR title IN ("
    "'AMD Ryzen 7 7800X3D - 8-Core 16-Thread Desktop Processor',"
    "'NVIDIA GeForce RTX 4080 Super 16GB GDDR6X Graphics Card',"
    "'CORSAIR Vengeance DDR5 RAM 32GB (2x16GB) 6000MHz CL30',"
    "'Samsung 990 PRO 2TB PCIe 4.0 NVMe Gen4 Internal SSD',"
    "'Sony WH-1000XM5 Wireless Noise-Canceling Over-Ear Headphones',"
    "'Apple MacBook Air 13.6-inch Laptop - M3 Chip, 16GB RAM, 512GB SSD',"
    "'Shure SM7B Cardioid Dynamic Vocal Broadcast Microphone'"
    ");"
).fetchall()

fake_prod_ids = [p[0] for p in fake_prods]
print(f"Found {len(fake_prods)} synthetic products to purge: {fake_prod_ids}")
for p in fake_prods:
    print(f"  - Deleting Product #{p[0]}: {p[1]}")

if fake_prod_ids:
    id_list = ",".join(str(i) for i in fake_prod_ids)
    
    # 2. Get store_products associated with these fake products
    sp_ids = [row[0] for row in cursor.execute(f"SELECT id FROM store_products WHERE product_id IN ({id_list})").fetchall()]
    print(f"Found {len(sp_ids)} synthetic listings to purge.")
    
    if sp_ids:
        sp_id_list = ",".join(str(i) for i in sp_ids)
        # Delete price_histories
        del_hist = cursor.execute(f"DELETE FROM price_histories WHERE store_product_id IN ({sp_id_list})").rowcount
        print(f"  - Purged {del_hist} synthetic price_history records.")
        
        # Delete store_products
        del_sp = cursor.execute(f"DELETE FROM store_products WHERE id IN ({sp_id_list})").rowcount
        print(f"  - Purged {del_sp} synthetic store_product records.")

    # Delete price_alerts
    del_alerts = cursor.execute(f"DELETE FROM price_alerts WHERE product_id IN ({id_list})").rowcount
    print(f"  - Purged {del_alerts} synthetic price_alerts records.")

    # Delete product_group_items
    del_pgi = cursor.execute(f"DELETE FROM product_group_items WHERE product_id IN ({id_list})").rowcount
    print(f"  - Purged {del_pgi} synthetic product_group_items records.")

    # Delete products
    del_p = cursor.execute(f"DELETE FROM products WHERE id IN ({id_list})").rowcount
    print(f"  - Purged {del_p} synthetic products.")

# 3. Purge insecure mock user
del_users = cursor.execute("DELETE FROM users WHERE hashed_password = 'insecure_local_dev_hash' OR email = 'admin@pricehound.local'").rowcount
print(f"Purged {del_users} mock user records with insecure hash.")

conn.commit()

# 4. Final DB Health Verification
print("\n--- FINAL CLEAN DATABASE AUDIT ---")
tables = [row[0] for row in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
for t in tables:
    if t.startswith("sqlite_"):
        continue
    cnt = cursor.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    print(f"  {t}: {cnt} rows")

prods_remaining = cursor.execute("SELECT id, title, image_url FROM products").fetchall()
print(f"\nRemaining authentic products ({len(prods_remaining)} total):")
for p in prods_remaining:
    print(f"  #{p[0]}: {p[1]} | Image: {p[2]}")

conn.close()
print("\n[✓] Database successfully cleansed of all synthetic/mock data!")
