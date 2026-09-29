import sqlite3
import asyncio
import re
from curl_cffi.requests import AsyncSession

conn = sqlite3.connect('pricehound.db')
stores = conn.execute("SELECT domain, name FROM stores WHERE status = 'UNVERIFIED' LIMIT 15").fetchall()

async def test_store(domain, name):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    async with AsyncSession(impersonate='chrome124') as s:
        # Test 1: robots.txt
        robots_ok = False
        sitemaps = []
        try:
            r = await s.get(f"https://{domain}/robots.txt", headers=headers, timeout=6)
            if r.status_code == 200:
                robots_ok = True
                sitemaps = [l.strip() for l in r.text.splitlines() if 'sitemap:' in l.lower()]
        except Exception as e:
            pass

        # Test 2: sitemap_products_1.xml or sitemap.xml
        sitemap_ok = False
        try:
            r = await s.get(f"https://{domain}/sitemap.xml", headers=headers, timeout=6)
            if r.status_code == 200 and '<url' in r.text or '<sitemap' in r.text:
                sitemap_ok = True
        except Exception:
            pass

        # Test 3: Search /shop or /collections or /all
        cat_links = 0
        try:
            r = await s.get(f"https://{domain}/", headers=headers, timeout=6)
            if r.status_code == 200:
                # Count product-like links
                matches = re.findall(r'href=[\'"]([^\'"]+)[\'"]', r.text)
                prod_matches = [m for m in matches if any(x in m for x in ['/product', '/item', '/p/', '/dp/', '.html'])]
                cat_links = len(prod_matches)
        except Exception:
            pass

        print(f"[{name}] ({domain}): robots={robots_ok} sitemaps={len(sitemaps)} sitemap_xml={sitemap_ok} prod_links_on_home={cat_links}")

async def main():
    await asyncio.gather(*[test_store(d, n) for d, n in stores])

if __name__ == '__main__':
    asyncio.run(main())
