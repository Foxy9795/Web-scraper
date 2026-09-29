import asyncio
import re
import urllib.parse
from curl_cffi.requests import AsyncSession
from bs4 import BeautifulSoup
import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.store_registry import CANONICAL_STORES
from scripts.audit_all_850_stores import CURATED_REAL_PDPS

async def discover_product(domain: str, session: AsyncSession):
    clean_d = domain.lower().split('/')[0].replace('www.', '')
    if clean_d in CURATED_REAL_PDPS:
        return {'url': CURATED_REAL_PDPS[clean_d], 'source': 'curated'}
    if domain in CURATED_REAL_PDPS:
        return {'url': CURATED_REAL_PDPS[domain], 'source': 'curated'}

    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'}

    # 1. Shopify
    for prefix in [f'https://{clean_d}', f'https://www.{clean_d}']:
        try:
            r = await session.get(f'{prefix}/products.json?limit=3', headers=headers, timeout=4)
            if r.status_code == 200 and 'products' in r.text:
                data = r.json()
                prods = data.get('products', [])
                if prods:
                    for p in prods:
                        variants = p.get('variants', [])
                        if variants and any(float(v.get('price', 0) or 0) > 0 for v in variants):
                            handle = p.get('handle')
                            return {
                                'url': f'{prefix}/products/{handle}',
                                'title': p.get('title'),
                                'price': float(variants[0].get('price', 0)),
                                'image': p.get('images', [{}])[0].get('src') if p.get('images') else None,
                                'source': 'shopify_api'
                            }
        except Exception:
            pass

    # 2. WooCommerce
    for prefix in [f'https://{clean_d}', f'https://www.{clean_d}']:
        try:
            r = await session.get(f'{prefix}/wp-json/wc/store/v1/products?per_page=2', headers=headers, timeout=4)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 0 and data[0].get('permalink'):
                    p = data[0]
                    pr_raw = p.get('prices', {}).get('price', '0')
                    pr = float(pr_raw) / 100.0 if float(pr_raw) > 1000 else float(pr_raw)
                    img = p.get('images', [{}])[0].get('src') if p.get('images') else None
                    return {
                        'url': p['permalink'],
                        'title': p.get('name'),
                        'price': pr if pr > 0 else None,
                        'image': img,
                        'source': 'woocommerce_api'
                    }
        except Exception:
            pass

    # 3. Product Sitemaps
    for sm_path in ['/sitemap_products_1.xml', '/product-sitemap.xml', '/sitemap.xml']:
        try:
            r = await session.get(f'https://{clean_d}{sm_path}', headers=headers, timeout=4)
            if r.status_code == 200 and '<loc>' in r.text:
                locs = re.findall(r'<loc>(https?://[^<]+)</loc>', r.text)
                for loc in locs[:20]:
                    if any(p in loc.lower() for p in ['/product/', '/products/', '/p/', '/item/']) and not loc.endswith('.xml'):
                        return {'url': loc, 'source': 'sitemap'}
                    if 'product' in loc.lower() and loc.endswith('.xml'):
                        r_sub = await session.get(loc, headers=headers, timeout=4)
                        if r_sub.status_code == 200:
                            sub_locs = re.findall(r'<loc>(https?://[^<]+)</loc>', r_sub.text)
                            if sub_locs:
                                return {'url': sub_locs[0], 'source': 'sitemap_sub'}
        except Exception:
            pass

    # 4. Homepage crawl
    try:
        r = await session.get(f'https://{clean_d}', headers=headers, timeout=5, allow_redirects=True)
        if r.status_code == 200 and r.text:
            soup = BeautifulSoup(r.text, 'lxml')
            for a in soup.select('a[href]'):
                href = a.get('href', '').strip()
                full = urllib.parse.urljoin(f'https://{clean_d}', href)
                parsed = urllib.parse.urlparse(full)
                if clean_d in parsed.netloc:
                    path = parsed.path.lower()
                    if any(pat in path for pat in ['/product/', '/products/', '/item/', '/p/', '/ip/']):
                        if not any(skip in path for skip in ['/search', '/cart', '/login', '/account', '/category', '/collections']):
                            return {'url': full, 'source': 'homepage_link'}
    except Exception:
        pass

    return None

async def main():
    stores = CANONICAL_STORES[:100]
    sem = asyncio.Semaphore(15)
    async def worker(s):
        async with sem:
            async with AsyncSession(impersonate='chrome124') as sess:
                res = await discover_product(s['domain'], sess)
                return (s['domain'], res)

    results = await asyncio.gather(*(worker(s) for s in stores))
    found = [r for r in results if r[1] is not None]
    print(f'Discovered in first 100 stores: {len(found)} / 100 ({len(found)}%)')
    by_source = {}
    for r in found:
        src = r[1].get('source')
        by_source[src] = by_source.get(src, 0) + 1
    print('By source:', by_source)
    missing = [r[0] for r in results if r[1] is None]
    print('First 10 missing:', missing[:10])

if __name__ == '__main__':
    asyncio.run(main())
