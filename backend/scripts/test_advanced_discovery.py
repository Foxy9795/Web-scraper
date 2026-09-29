import asyncio
import re
import urllib.parse
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession
import sqlite3

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

async def test_advanced_discovery(domain: str, name: str) -> dict:
    headers = {
        "User-Agent": USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    clean_d = domain.lower().split("/")[0].replace("www.", "")
    prefix = f"https://www.{clean_d}"
    
    res = {"domain": clean_d, "name": name, "pdp": None, "method": None}

    async with AsyncSession(impersonate="chrome124") as s:
        # Method 1: WooCommerce Store API
        try:
            r = await s.get(f"https://{clean_d}/wp-json/wc/store/v1/products?per_page=3", headers=headers, timeout=5)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 0 and data[0].get("permalink"):
                    res["pdp"] = data[0]["permalink"]
                    res["method"] = "woocommerce_api"
                    return res
        except Exception:
            pass

        # Method 2: Common Product Sitemaps
        sitemap_candidates = [
            f"https://{clean_d}/sitemap_products_1.xml",
            f"https://{clean_d}/product-sitemap.xml",
            f"https://{clean_d}/sitemap-products.xml",
            f"https://www.{clean_d}/sitemap_products_1.xml",
            f"https://www.{clean_d}/product-sitemap.xml",
        ]
        for sm_url in sitemap_candidates:
            try:
                r = await s.get(sm_url, headers=headers, timeout=5)
                if r.status_code == 200 and "<loc>" in r.text:
                    locs = re.findall(r'<loc>(https?://[^<]+)</loc>', r.text)
                    prod_locs = [u for u in locs if not u.endswith('.xml') and not any(skip in u.lower() for skip in ['/category', '/tag', '/page'])]
                    if prod_locs:
                        res["pdp"] = prod_locs[0]
                        res["method"] = "product_sitemap"
                        return res
            except Exception:
                pass

        # Method 3: 1-Hop Category Crawl
        try:
            r = await s.get(prefix, headers=headers, timeout=6, allow_redirects=True)
            if r.status_code == 200 and r.text:
                soup = BeautifulSoup(r.text, "lxml")
                # Look for direct product links
                for a in soup.select("a[href]"):
                    href = a.get("href", "").strip()
                    full = urllib.parse.urljoin(prefix, href)
                    p = urllib.parse.urlparse(full)
                    if clean_d in p.netloc and any(pat in p.path.lower() for pat in ["/product/", "/products/", "/item/", "/p/", "/ip/", "/dp/"]):
                        if not any(skip in p.path.lower() for skip in ["/search", "/cart", "/login", "/account", "/category", "/collections", "/help"]):
                            res["pdp"] = full
                            res["method"] = "homepage_link"
                            return res

                # If no direct product link, find a category/shop link and follow it
                cat_candidates = []
                for a in soup.select("a[href]"):
                    href = a.get("href", "").strip()
                    full = urllib.parse.urljoin(prefix, href)
                    p = urllib.parse.urlparse(full)
                    if clean_d in p.netloc and any(cat in p.path.lower() for cat in ["/collections/", "/category/", "/shop", "/catalog", "/all"]):
                        cat_candidates.append(full)
                
                if cat_candidates:
                    # Fetch first category page
                    cat_url = cat_candidates[0]
                    r_cat = await s.get(cat_url, headers=headers, timeout=6)
                    if r_cat.status_code == 200:
                        soup_cat = BeautifulSoup(r_cat.text, "lxml")
                        for a in soup_cat.select("a[href]"):
                            href = a.get("href", "").strip()
                            full = urllib.parse.urljoin(cat_url, href)
                            p = urllib.parse.urlparse(full)
                            if clean_d in p.netloc and len([x for x in p.path.split('/') if x]) >= 2:
                                if not any(skip in p.path.lower() for skip in ["/search", "/cart", "/login", "/account", "/help", "/privacy"]):
                                    res["pdp"] = full
                                    res["method"] = "category_1hop"
                                    return res
        except Exception:
            pass

    return res

async def main():
    conn = sqlite3.connect('pricehound.db')
    stores = conn.execute("SELECT domain, name FROM stores WHERE status = 'UNVERIFIED' LIMIT 30").fetchall()
    tasks = [test_advanced_discovery(d, n) for d, n in stores]
    results = await asyncio.gather(*tasks)
    found = [r for r in results if r["pdp"]]
    print(f"\nDiscovered PDPs for {len(found)} / {len(results)} stores tested:")
    for f in found:
        print(f"  {f['name']} ({f['domain']}) -> {f['method']}: {f['pdp']}")

if __name__ == '__main__':
    asyncio.run(main())
