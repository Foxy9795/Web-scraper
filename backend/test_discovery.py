"""
Test autonomous store product discovery on a sample of stores.
Tests:
1. Shopify /products.json discovery
2. Homepage link crawl discovery
3. Scraper cascade extraction
"""
import asyncio
import re
import random
import urllib.parse
from curl_cffi.requests import AsyncSession
from bs4 import BeautifulSoup

from app.services.store_registry import CANONICAL_STORES
from app.scraper.cascade import ScraperCascade

TEST_DOMAINS = [
    "gymshark.com",
    "allbirds.com",
    "colourpop.com",
    "kyliecosmetics.com",
    "decathlon.com",
    "newegg.com",
    "microcenter.com",
    "adorama.com",
]

async def discover_product_url(domain: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    
    # 1. Try Shopify /products.json
    for prefix in [f"https://{domain}", f"https://www.{domain}"]:
        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(f"{prefix}/products.json?limit=3", headers=headers, timeout=6)
                if r.status_code == 200:
                    data = r.json()
                    prods = data.get("products", [])
                    if prods and isinstance(prods, list):
                        handle = prods[0].get("handle")
                        if handle:
                            return f"{prefix}/products/{handle}"
        except Exception:
            pass

    # 2. Try Homepage Crawl for links
    for prefix in [f"https://www.{domain}", f"https://{domain}"]:
        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(prefix, headers=headers, timeout=8, allow_redirects=True)
                if r.status_code == 200 and r.text:
                    soup = BeautifulSoup(r.text, "lxml")
                    for a in soup.select("a[href]"):
                        href = a.get("href", "").strip()
                        full = urllib.parse.urljoin(prefix, href)
                        parsed = urllib.parse.urlparse(full)
                        if domain not in parsed.netloc:
                            continue
                        path = parsed.path.lower()
                        # Match common PDP patterns
                        if any(pat in path for pat in ["/product/", "/products/", "/p/", "/item/", "/ip/", "/dp/"]):
                            if not any(skip in path for skip in ["/search", "/cart", "/login", "/account", "/category", "/collections", "/help"]):
                                if len(path.split("/")) >= 3:
                                    return full
        except Exception:
            pass

    return None

async def main():
    print("Testing autonomous product discovery...")
    cascade = ScraperCascade()
    for d in TEST_DOMAINS:
        url = await discover_product_url(d)
        if url:
            print(f"[FOUND] {d} -> {url}")
            data, layer = await cascade.scrape(url)
            if data and data.price and data.price > 0:
                print(f"  [SCRAPED] '{data.title[:50]}' | {data.currency} {data.price} via {layer}")
            else:
                print(f"  [FAILED] Could not extract price via cascade (layer: {layer})")
        else:
            print(f"[NO URL] Could not discover product URL on {d}")

if __name__ == "__main__":
    asyncio.run(main())
