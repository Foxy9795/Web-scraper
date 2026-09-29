import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import asyncio
from app.services.store_registry import CANONICAL_STORES
from scripts.master_ingest_all_850_stores import autonomous_store_discovery
from curl_cffi.requests import AsyncSession
import sqlite3

con = sqlite3.connect('pricehound.db')
c = con.cursor()
existing_domains = {r[0].lower().split('/')[0].replace('www.', '').strip() for r in c.execute('SELECT s.domain FROM store_products sp JOIN stores s ON s.id = sp.store_id').fetchall()}
con.close()

rem = [s for s in CANONICAL_STORES if s['domain'].lower().split('/')[0].replace('www.', '').strip() not in existing_domains]
print(f'Remaining stores to scrape: {len(rem)}')

async def test_sample():
    async with AsyncSession(impersonate='edge101', verify=False) as session:
        for s in rem[:15]:
            d = s['domain']
            name = s['name']
            try:
                res = await autonomous_store_discovery(s, session)
                if res:
                    title = res.get('title', '')[:30]
                    price = res.get('price')
                    layer = res.get('layer')
                    print(f"[OK] {name} ({d}) -> {title} | {price} | {layer}")
                else:
                    print(f"[FAIL] {name} ({d}) -> None")
            except Exception as e:
                print(f"[ERR] {name} ({d}) -> {e}")

if __name__ == '__main__':
    asyncio.run(test_sample())
