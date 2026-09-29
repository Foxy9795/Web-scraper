import sqlite3
import asyncio
from curl_cffi.requests import AsyncSession

conn = sqlite3.connect('pricehound.db')
listings = conn.execute("SELECT sp.id, s.name, sp.url, p.image_url FROM store_products sp JOIN stores s ON sp.store_id = s.id JOIN products p ON sp.product_id = p.id").fetchall()

print(f"Testing all {len(listings)} store product URLs...")

async def check_url(listing_id, name, url, img, session, sem):
    async with sem:
        res = {"id": listing_id, "name": name, "url": url, "has_img": bool(img), "status": None, "err": None}
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        try:
            r = await session.get(url, headers=headers, timeout=6, allow_redirects=True)
            res["status"] = r.status_code
        except Exception as e:
            res["err"] = str(e)[:40]
        return res

async def main():
    sem = asyncio.Semaphore(15)
    async with AsyncSession(impersonate="chrome124") as s:
        tasks = [check_url(lid, n, u, img, s, sem) for lid, n, u, img in listings]
        results = await asyncio.gather(*tasks)

    status_counts = {}
    dead = []
    missing_imgs = [r for r in results if not r["has_img"]]

    for r in results:
        key = str(r["status"]) if r["status"] else f"ERR: {r['err']}"
        status_counts[key] = status_counts.get(key, 0) + 1
        if r["status"] not in (200, 301, 302, 307, 308) and r["status"] is not None:
            dead.append(r)
        elif r["status"] is None:
            dead.append(r)

    print("\n--- RESULTS ---")
    print(f"Total Listings: {len(results)}")
    print(f"Missing Images: {len(missing_imgs)}")
    print(f"Dead / Blocked URLs: {len(dead)}")
    print("Status Breakdown:")
    for k, v in sorted(status_counts.items(), key=lambda x: x[1], reverse=True):
        print(f"  {k}: {v}")

    if dead:
        print("\nSample Dead / Blocked URLs:")
        for d in dead[:10]:
            print(f"  [{d['name']}] status={d['status']} err={d['err']} -> {d['url']}")

if __name__ == '__main__':
    asyncio.run(main())
