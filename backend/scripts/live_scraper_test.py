import asyncio
import os
import sys
import time
import json
from urllib.parse import urlparse

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Playwright/Camoufox spawn subprocesses, which needs the Proactor loop (the Windows default).
# Forcing the Selector policy here made every browser layer fail with NotImplementedError.

from app.scraper.cascade import ScraperCascade
from app.scraper.search_scrapers import (
    search_amazon_live,
    search_walmart_live,
    search_flipkart_live,
    search_bhphoto_live,
    search_nike_live,
    discover_cross_store_listings
)

TEST_TARGETS = [
    # Tier 1 - Major Enterprise Flagships
    {
        "store": "Amazon US",
        "url": "https://www.amazon.com/dp/B0CX23V25D",  # MacBook Air M3
        "category": "Tier 1",
    },
    {
        "store": "Amazon IN",
        "url": "https://www.amazon.com/dp/B0BTZB7F88",  # Ryzen 7800X3D
        "category": "Tier 1",
    },
    {
        "store": "Walmart US",
        "url": "https://www.walmart.com/ip/Apple-AirPods-2nd-Generation-with-Charging-Case-Lightning/604342441",
        "category": "Tier 1",
    },
    {
        "store": "Best Buy US",
        "url": "https://www.bestbuy.com/site/sony-wh-1000xm5-wireless-noise-canceling-over-ear-headphones-black/6505727.p",
        "category": "Tier 1",
    },
    {
        "store": "Target US",
        "url": "https://www.target.com/p/apple-airpods-pro-2nd-generation-with-magsafe-case-usb-c/-/A-89736859",
        "category": "Tier 1",
    },
    {
        "store": "Newegg US",
        "url": "https://www.newegg.com/amd-ryzen-7-7800x3d-ryzen-7-7000-series-raphael-zen-4-socket-am5/p/N82E16819113793",
        "category": "Tier 1",
    },
    {
        "store": "B&H Photo US",
        "url": "https://www.bhphotovideo.com/c/product/1813470-REG/apple_mrxt3ll_a_13_macbook_air_m3.html",
        "category": "Tier 1",
    },
    {
        "store": "Nike US",
        "url": "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111",
        "category": "Tier 1",
    },
    {
        "store": "Flipkart IN",
        "url": "https://www.flipkart.com/apple-iphone-15-black-128-gb/p/itm6ac6485515ae4",
        "category": "Tier 1",
    },
    {
        "store": "Micro Center US",
        "url": "https://www.microcenter.com/product/674510/amd-ryzen-7-7800x3d-raphael-am5-42ghz-8-core-boxed-processor-heatsink-not-included",
        "category": "Tier 1",
    },
    {
        "store": "eBay US",
        "url": "https://www.ebay.com/itm/305282710328",
        "category": "Tier 1",
    },
    {
        "store": "GameStop US",
        "url": "https://www.gamestop.com/video-games/playstation-5/consoles/products/playstation-5-console-slim/402372.html",
        "category": "Tier 1",
    },
    {
        "store": "Sephora US",
        "url": "https://www.sephora.com/product/sol-de-janeiro-brazilian-bum-bum-cream-P406080",
        "category": "Tier 1",
    },
    # Tier 2 - Universal Platform Engines (Shopify / WooCommerce / Magento)
    {
        "store": "Gymshark (Shopify)",
        "url": "https://www.gymshark.com/products/gymshark-crest-t-shirt-black-ss24",
        "category": "Tier 2 (Shopify)",
    },
    {
        "store": "Allbirds (Shopify)",
        "url": "https://www.allbirds.com/products/mens-tree-runner-go",
        "category": "Tier 2 (Shopify)",
    },
    {
        "store": "ColourPop (Shopify)",
        "url": "https://colourpop.com/products/pretty-fresh-hyaluronic-creamy-concealer",
        "category": "Tier 2 (Shopify)",
    },
    {
        "store": "Kylie Cosmetics (Shopify)",
        "url": "https://kyliecosmetics.com/en-us/products/matte-liquid-lipstick",
        "category": "Tier 2 (Shopify)",
    }
]

async def main():
    cascade = ScraperCascade()
    print("=" * 90)
    print("  🐕 PRICEHOUND LIVE URL FORENSIC TEST SUITE")
    print("  Testing live PDP extractions against real retailer endpoints...")
    print("=" * 90)

    summary = []

    for item in TEST_TARGETS:
        store = item["store"]
        url = item["url"]
        category = item["category"]
        print(f"\n[{category}] Scraping {store}...")
        print(f"  URL: {url}")
        
        t0 = time.time()
        try:
            res, layer = await cascade.scrape(url)
            elapsed = round(time.time() - t0, 2)
            
            if hasattr(res, "to_dict"):
                res_dict = res.to_dict()
            elif isinstance(res, dict):
                res_dict = res
            else:
                res_dict = {}

            if res_dict and res_dict.get("price") is not None:
                title = str(res_dict.get("title", ""))[:50]
                price = res_dict.get("price")
                currency = res_dict.get("currency", "USD")
                in_stock = res_dict.get("in_stock", True)
                image = str(res_dict.get("image_url", ""))[:40]
                status = "SUCCESS"
                print(f"  [✓ SUCCESS] ({elapsed}s via {layer}) Price: {currency} {price} | Title: '{title}...' | Stock: {in_stock}")
                summary.append({
                    "store": store,
                    "category": category,
                    "status": "SUCCESS",
                    "layer": layer,
                    "elapsed": elapsed,
                    "price": price,
                    "currency": currency,
                    "title": title,
                    "image": image,
                    "in_stock": in_stock
                })
            else:
                status = "FAILED_NO_PRICE"
                error = res_dict.get("scrape_error") or res_dict.get("error") if res_dict else "No data extracted"
                print(f"  [✗ FAILED] ({elapsed}s via {layer}) No price extracted: {error}")
                summary.append({
                    "store": store,
                    "category": category,
                    "status": "FAILED_NO_PRICE",
                    "layer": layer,
                    "elapsed": elapsed,
                    "error": str(error)
                })
        except Exception as e:
            elapsed = round(time.time() - t0, 2)
            print(f"  [✗ EXCEPTION] ({elapsed}s) {type(e).__name__}: {e}")
            summary.append({
                "store": store,
                "category": category,
                "status": "EXCEPTION",
                "layer": "None",
                "elapsed": elapsed,
                "error": f"{type(e).__name__}: {e}"
            })

    # Test Search Scrapers for Cross-Store Discovery
    print("\n" + "=" * 90)
    print("  🔍 TESTING SEARCH SCRAPERS (Cross-Store Discovery)")
    print("=" * 90)
    
    print("\n[Search] Testing Amazon Live Search for 'Sony WH-1000XM5'...")
    try:
        amz_results = await search_amazon_live("Sony WH-1000XM5", "amazon.com")
        print(f"  Amazon search results: {len(amz_results)}")
        for r in amz_results[:3]:
            print(f"    - {r.get('title', '')[:50]}... | ${r.get('price')} | {r.get('url', '')[:60]}...")
    except Exception as e:
        print(f"  Amazon search error: {e}")

    print("\n[Search] Testing Walmart Live Search for 'AirPods Pro 2'...")
    try:
        wm_results = await search_walmart_live("AirPods Pro 2")
        print(f"  Walmart search results: {len(wm_results)}")
        for r in wm_results[:3]:
            print(f"    - {r.get('title', '')[:50]}... | ${r.get('price')} | {r.get('url', '')[:60]}...")
    except Exception as e:
        print(f"  Walmart search error: {e}")

    print("\n[Search] Testing Flipkart Live Search for 'iPhone 15'...")
    try:
        fk_results = await search_flipkart_live("iPhone 15")
        print(f"  Flipkart search results: {len(fk_results)}")
        for r in fk_results[:3]:
            print(f"    - {r.get('title', '')[:50]}... | Rs.{r.get('price')} | {r.get('url', '')[:60]}...")
    except Exception as e:
        print(f"  Flipkart search error: {e}")

    print("\n[Search] Testing B&H Photo Live Search for 'Sony Alpha a7 IV'...")
    try:
        bh_results = await search_bhphoto_live("Sony Alpha a7 IV")
        print(f"  B&H search results: {len(bh_results)}")
        for r in bh_results[:3]:
            print(f"    - {r.get('title', '')[:50]}... | ${r.get('price')} | {r.get('url', '')[:60]}...")
    except Exception as e:
        print(f"  B&H search error: {e}")

    # Output Final Summary Table
    print("\n" + "=" * 90)
    print("  📊 LIVE SCRAPER TEST SUMMARY TABLE")
    print("=" * 90)
    print(f"{'Store':<25} | {'Category':<16} | {'Status':<15} | {'Layer':<15} | {'Time (s)':<8} | {'Price':<12}")
    print("-" * 90)
    for s in summary:
        price_str = f"{s.get('currency', '')} {s.get('price', '')}" if s.get('price') is not None else s.get('error', '')[:12]
        print(f"{s['store']:<25} | {s['category']:<16} | {s['status']:<15} | {s['layer']:<15} | {s['elapsed']:<8} | {price_str:<12}")
    print("=" * 90)

    # Save results to json for detailed prompt inclusion
    with open("scripts/live_scraper_test_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

if __name__ == "__main__":
    asyncio.run(main())
