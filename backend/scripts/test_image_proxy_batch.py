import sqlite3
import httpx
import urllib.parse

conn = sqlite3.connect('pricehound.db')
rows = conn.execute("SELECT id, title, image_url FROM products WHERE image_url IS NOT NULL AND length(image_url) > 0").fetchall()

print(f"Testing image proxy on all {len(rows)} products with images...")

failed = []
ok = 0

for pid, title, img_url in rows[:60]:
    proxy_url = f"http://127.0.0.1:8010/api/v1/images/proxy?transparent=true&v=gen6_v6&url={urllib.parse.quote(img_url)}"
    try:
        r = httpx.get(proxy_url, timeout=5.0)
        if r.status_code == 200:
            ok += 1
        else:
            failed.append((pid, title[:25], r.status_code, img_url[:50]))
    except Exception as e:
        failed.append((pid, title[:25], str(e)[:30], img_url[:50]))

print(f"First 60 tested: OK={ok}, Failed={len(failed)}")
if failed:
    print("Sample failures:")
    for f in failed[:10]:
        print(f"  [{f[0]}] {f[1]} -> status={f[2]} url={f[3]}")
