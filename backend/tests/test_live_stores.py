import asyncio
import sys
import logging
from app.scraper.cascade import scraper_cascade

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

TEST_TARGETS = [
    ("Newegg", "https://www.newegg.com/msi-geforce-rtx-4070-super-12g-gaming-x-slim/p/N82E16814137788"),
    ("Best Buy", "https://www.bestbuy.com/site/sony-wh-1000xm5-wireless-noise-canceling-over-the-ear-headphones-black/6505727.p"),
    ("Nike", "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111"),
    ("Amazon US", "https://www.amazon.com/dp/B09XS7JWHH"),
    ("Gymshark", "https://www.gymshark.com/products/gymshark-everyday-seamless-leggings-black-aw23"),
]

async def main():
    print("=== STARTING LIVE STORE TEST SUITE ===", flush=True)
    for name, url in TEST_TARGETS:
        print(f"\n--------------------------------------------------", flush=True)
        print(f"Testing live retailer: {name}", flush=True)
        print(f"URL: {url}", flush=True)
        try:
            data, layer = await scraper_cascade.scrape(url)
            if data:
                print(f"[RESULT: SUCCESS] Extracted via {layer}", flush=True)
                print(f"  -> Title: {data.title}", flush=True)
                print(f"  -> Price: {data.currency} {data.price}", flush=True)
                print(f"  -> Original Price: {data.original_price}", flush=True)
                print(f"  -> Stock: {data.in_stock}", flush=True)
                print(f"  -> Image: {data.image_url}", flush=True)
            else:
                print(f"[RESULT: FAILED] Returned honest gap via {layer}", flush=True)
        except Exception as e:
            print(f"[RESULT: ERROR] {e}", flush=True)
    print("\n=== COMPLETED LIVE STORE TEST SUITE ===", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
