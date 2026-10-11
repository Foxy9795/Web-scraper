"""
PriceHound Gen 6 — Live Scraper Execution CLI.
Scrapes one or more URLs live through the 8-layer cascade and displays extraction metrics.
"""

import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Playwright/Camoufox spawn subprocesses, which needs the Proactor loop (the Windows default).
# Forcing the Selector policy here made every browser layer fail with NotImplementedError.

from app.scraper.cascade import ScraperCascade


async def run(urls):
    cascade = ScraperCascade()
    print("=" * 80)
    print("  🐕 PRICEHOUND LIVE SCRAPER ENGINE — REAL-TIME EXTRACTION")
    print("=" * 80)
    
    for url in urls:
        print(f"\n[TARGET] {url}")
        t0 = time.time()
        try:
            data, layer = await cascade.scrape(url)
            elapsed = time.time() - t0
            if data:
                print(f"  Status       : SUCCESS 🟢")
                print(f"  Layer Used   : {layer}")
                print(f"  Product Title: {data.title}")
                print(f"  Live Price   : {data.currency} {data.price}")
                if data.original_price and data.original_price != data.price:
                    print(f"  List Price   : {data.currency} {data.original_price}")
                print(f"  Availability : {'In Stock' if data.in_stock else 'Out of Stock'}")
                if data.image_url:
                    img_preview = data.image_url[:80] + "..." if len(data.image_url) > 80 else data.image_url
                    print(f"  Product Image: {img_preview}")
                print(f"  Duration     : {elapsed:.2f}s")
            else:
                print(f"  Status       : BLOCKED / FAILED ❌")
                print(f"  Result Layer : {layer}")
                print(f"  Duration     : {elapsed:.2f}s")
        except Exception as e:
            print(f"  Execution Error: {e}")
            
    print("\n" + "=" * 80)


if __name__ == "__main__":
    targets = sys.argv[1:] if len(sys.argv) > 1 else [
        "https://www.allbirds.com/products/mens-tree-runner-go",
        "https://www.gymshark.com/products/gymshark-crest-t-shirt-black-ss24",
        "https://kyliecosmetics.com/en-us/products/matte-liquid-lipstick"
    ]
    asyncio.run(run(targets))
