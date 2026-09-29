import httpx

res = httpx.get("http://127.0.0.1:8000/api/v1/products/")
data = res.json()
print("PRODUCTS COUNT:", data.get("count"))
for p in data.get("products", []):
    print(f"#{p['id']} {p['title']}")
    print(f"   -> Best: ${p['best_price']} at {p.get('store_name')} ({p.get('store_domain')})")
    print(f"   -> MSRP: ${p.get('original_price')} | Discount: {p.get('discount_percent')}% | Stores: {p['store_count']}")
    print(f"   -> Real Price History Points: {len(p.get('price_history_preview', []))}")

print("\n--- DEALS FEED ---")
dres = httpx.get("http://127.0.0.1:8000/api/v1/deals/feed")
ddata = dres.json()
print("TOTAL DEALS FOUND:", ddata.get("total_deals_found"))
for d in ddata.get("deals", []):
    print(f"  DEAL: {d['product_title']} -> ${d['converted_price']} at {d['store_name']} ({d['discount_percent']}% OFF)")
