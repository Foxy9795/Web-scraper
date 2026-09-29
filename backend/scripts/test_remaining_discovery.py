import asyncio
import os
import sys
import re
import urllib.parse
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import sqlite3
from app.services.store_registry import CANONICAL_STORES
from scripts.audit_all_850_stores import CURATED_REAL_PDPS, ON_DOMAIN_STORE_PATHS

conn = sqlite3.connect('pricehound.db.bak')
c = conn.cursor()
known_domains = set(r[0].lower() for r in c.execute('SELECT s.domain FROM store_products sp JOIN stores s ON s.id = sp.store_id').fetchall())
conn.close()

remaining = [s for s in CANONICAL_STORES if s['domain'].lower() not in known_domains]

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'referer': 'https://www.google.com/',
}

async def probe_store(store: dict, sem: asyncio.Semaphore):
    domain = store['domain'].split('/')[0].lower()
    async with sem:
        async with AsyncSession(impersonate='chrome124') as sess:
            # 1. Curated
            if domain in CURATED_REAL_PDPS:
                return (domain, 'curated', CURATED_REAL_PDPS[domain])

            # 2. Shopify
            for prefix in [f'https://{domain}', f'https://www.{domain}']:
                try:
                    r = await sess.get(f'{prefix}/products.json?limit=3', headers=headers, timeout=4)
                    if r.status_code == 200 and 'products' in r.text:
                        data = r.json()
                        prods = data.get('products', [])
                        if prods and prods[0].get('handle'):
                            return (domain, 'shopify', f'{prefix}/products/{prods[0]["handle"]}')
                except Exception:
                    pass

            # 3. WooCommerce
            for prefix in [f'https://{domain}', f'https://www.{domain}']:
                try:
                    r = await sess.get(f'{prefix}/wp-json/wc/store/v1/products?per_page=2', headers=headers, timeout=4)
                    if r.status_code == 200:
                        data = r.json()
                        if isinstance(data, list) and len(data) > 0 and data[0].get('permalink'):
                            return (domain, 'woocommerce', data[0]['permalink'])
                except Exception:
                    pass

            # 4. Sitemaps
            for sm in ['/sitemap_products_1.xml', '/product-sitemap.xml', '/sitemap.xml']:
                try:
                    r = await sess.get(f'https://{domain}{sm}', headers=headers, timeout=4)
                    if r.status_code == 200 and '<loc>' in r.text:
                        locs = re.findall(r'<loc>(https?://[^<]+)</loc>', r.text)
                        for l in locs[:20]:
                            if any(k in l.lower() for k in ['/product/', '/products/', '/p/', '/item/', '/ip/']) and not l.endswith('.xml'):
                                return (domain, 'sitemap', l)
                except Exception:
                    pass

            # 5. Homepage crawl
            for prefix in [f'https://{domain}', f'https://www.{domain}']:
                try:
                    r = await sess.get(prefix, headers=headers, timeout=5, allow_redirects=True)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, 'lxml')
                        for a in soup.select('a[href]'):
                            href = a.get('href', '').strip()
                            full = urllib.parse.urljoin(prefix, href)
                            p = urllib.parse.urlparse(full)
                            if domain in p.netloc:
                                path = p.path.lower()
                                if any(k in path for k in ['/product/', '/products/', '/p/', '/item/', '/ip/']):
                                    if not any(skip in path for skip in ['/search', '/cart', '/login', '/account']):
                                        return (domain, 'homepage', full)
                except Exception:
                    pass

            return (domain, 'none', None)

async def main():
    test_set = remaining[:100]
    sem = asyncio.Semaphore(15)
    tasks = [probe_store(s, sem) for s in test_set]
    results = await asyncio.gather(*tasks)
    found = [r for r in results if r[1] != 'none']
    print(f'Discovered in remaining sample of 100: {len(found)} / 100')
    sources = {}
    for r in found:
        sources[r[1]] = sources.get(r[1], 0) + 1
    print('Sources:', sources)

if __name__ == '__main__':
    asyncio.run(main())
