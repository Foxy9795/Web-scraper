import asyncio
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.scraper.cascade import scraper_cascade
from app.scraper.response_classifier import ResponseClassifier
from curl_cffi.requests import AsyncSession
from app.scraper.browser_profiles import get_profile_by_id

ALL_ANTIBOT_TARGETS = [
    # 1. Akamai Bot Manager
    ("Akamai", "Best Buy", "https://www.bestbuy.com/site/sony-wh-1000xm5-wireless-noise-canceling-over-the-ear-headphones-black/6505727.p"),
    ("Akamai", "Target", "https://www.target.com/p/apple-airpods-pro-2/-/A-89531861"),
    ("Akamai", "Costco", "https://www.costco.com/bose-quietcomfort-sc-noise-canceling-headphones.product.4000192534.html"),
    
    # 2. PerimeterX / HUMAN
    ("PerimeterX", "Newegg", "https://www.newegg.com/msi-geforce-rtx-4070-super-12g-gaming-x-slim/p/N82E16814137788"),
    ("PerimeterX", "Walmart", "https://www.walmart.com/ip/Sony-WH-1000XM5-Wireless-Noise-Canceling-Headphones-Black/141014169"),
    ("PerimeterX", "Foot Locker", "https://www.footlocker.com/product/nike-air-force-1-07-low-mens/W2288111.html"),
    
    # 3. Kasada
    ("Kasada", "Nike", "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111"),
    ("Kasada", "GameStop", "https://www.gamestop.com/consoles-hardware/playstation-5/consoles/products/sony-playstation-5-digital-edition-slim-console/402247.html"),
    ("Kasada", "Lululemon", "https://shop.lululemon.com/p/women-pants/Align-Pant-2/_/prod2020012"),

    # 4. Cloudflare Turnstile
    ("Cloudflare", "Gymshark", "https://www.gymshark.com/products/gymshark-everyday-seamless-leggings-black-aw23"),
    ("Cloudflare", "Allbirds", "https://www.allbirds.com/products/mens-tree-runners"),
    ("Cloudflare", "Micro Center", "https://www.microcenter.com/product/674503/msi-nvidia-geforce-rtx-4070-super-ventus-2x-white-overclocked-dual-fan-12gb-gddr6x-pcie-40-graphics-card"),

    # 5. DataDome / EU Geo-Fence
    ("DataDome", "Fnac", "https://www.fnac.com/Casque-arceau-sans-fil-a-reduction-de-bruit-Sony-WH-1000XM5-Noir/a17056637/w-4"),
    ("DataDome", "MediaMarkt", "https://www.mediamarkt.de/de/product/_sony-wh-1000xm5-over-ear-kopfhorer-bluetooth-schwarz-2804564.html"),

    # 6. Top Global / Regional Engines
    ("Amazon Shield", "Amazon US", "https://www.amazon.com/dp/B09XS7JWHH"),
    ("Flipkart Shield", "Flipkart", "https://www.flipkart.com/sony-wh-1000xm5-bluetooth-headset/p/itm5e4905cf71ba8"),
]

sem = asyncio.Semaphore(2)

async def probe_store_live(sys_name, store_name, url):
    async with sem:

        print(f"\n[{sys_name}] {store_name} -> {url}", flush=True)
        try:
            data, layer = await asyncio.wait_for(scraper_cascade.scrape(url), timeout=25.0)
            if data:
                if data.price and data.price > 0:
                    orig_disp = f" (MRP: {data.currency} {data.original_price})" if data.original_price else ""
                    print(f"  -> SUCCESS ({layer}): {data.title[:50]} | {data.currency} {data.price}{orig_disp}", flush=True)
                    if data.image_url:
                        print(f"     Image: {data.image_url[:70]}...", flush=True)
                elif data.is_member_only:
                    print(f"  -> MEMBER GATED ({layer}): {data.title[:50]} | Notice: {data.gated_notice}", flush=True)
                else:
                    print(f"  -> RESOLVED METADATA ({layer}): {data.title[:50]}", flush=True)
            else:
                print(f"  -> HONEST GAP ({layer}): Zero-Fabrication preserved", flush=True)
        except asyncio.TimeoutError:
            print(f"  -> TIMEOUT: Exceeded 25s deadline", flush=True)
        except Exception as e:
            print(f"  -> ERROR: {e}", flush=True)

async def main():
    print("==================================================================", flush=True)
    print("     PRICEHOUND GEN 5: COMPREHENSIVE ANTI-BOT TEST SUITE         ", flush=True)
    print("==================================================================", flush=True)
    tasks = [probe_store_live(sys_name, store, url) for sys_name, store, url in ALL_ANTIBOT_TARGETS]
    await asyncio.gather(*tasks)
    print("\n==================================================================", flush=True)
    print("     TEST SUITE EXECUTION COMPLETED                             ", flush=True)
    print("==================================================================", flush=True)

if __name__ == "__main__":
    asyncio.run(main())

