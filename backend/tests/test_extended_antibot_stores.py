from app.scraper.browser_identity import CHROME_TARGET
import asyncio
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.scraper.cascade import scraper_cascade
from app.scraper.response_classifier import ResponseClassifier
from curl_cffi.requests import AsyncSession
from app.scraper.browser_profiles import get_profile_by_id


EXTENDED_TARGETS = [
    # 1. Akamai Bot Manager
    ("Akamai", "Target (US)", "https://www.target.com/p/apple-airpods-pro-2nd-generation-with-magsafe-case-usb-c/-/A-89531861"),
    ("Akamai", "Costco (US)", "https://www.costco.com/bose-quietcomfort-sc-noise-canceling-headphones.product.4000192534.html"),
    ("Akamai", "Micro Center", "https://www.microcenter.com/product/674503/msi-nvidia-geforce-rtx-4070-super-ventus-2x-white-overclocked-dual-fan-12gb-gddr6x-pcie-40-graphics-card"),
    
    # 2. PerimeterX / HUMAN
    ("PerimeterX", "Walmart (US)", "https://www.walmart.com/ip/Sony-WH-1000XM5-Wireless-Noise-Canceling-Headphones-Black/141014169"),
    ("PerimeterX", "Foot Locker", "https://www.footlocker.com/product/nike-air-force-1-07-low-mens/W2288111.html"),
    
    # 3. Cloudflare Turnstile
    ("Cloudflare", "Allbirds", "https://www.allbirds.com/products/mens-tree-runners-geyser"),
    ("Cloudflare", "ASUS Store", "https://shop.asus.com/us/90nr0i01-m000r0-rog-zephyrus-g16-2024-ga605.html"),

    # 4. Kasada
    ("Kasada", "GameStop", "https://www.gamestop.com/consoles-hardware/playstation-5/consoles/products/sony-playstation-5-digital-edition-slim-console/402247.html"),
    ("Kasada", "Lululemon", "https://shop.lululemon.com/p/women-pants/Align-Pant-2/_/prod2020012"),

    # 5. DataDome
    ("DataDome", "MediaMarkt (DE)", "https://www.mediamarkt.de/de/product/_sony-wh-1000xm5-over-ear-kopfhorer-bluetooth-schwarz-2804564.html"),
    ("DataDome", "Decathlon", "https://www.decathlon.com/products/mens-hiking-shoes-waterproof-nh100-302347"),
]

async def probe_store(sys_name, store_name, url):
    print(f"\n------------------------------------------------------------", flush=True)
    print(f"[{sys_name}] {store_name}", flush=True)
    print(f"URL: {url}", flush=True)
    
    profile = get_profile_by_id("chrome_win11")
    headers = profile.get_headers()
    
    try:
        async with AsyncSession(impersonate=CHROME_TARGET) as session:
            resp = await session.get(url, headers=headers, timeout=8)
            cl = ResponseClassifier.classify(resp.status_code, resp.text, dict(resp.headers), len(resp.text), url)
            sig_name = cl.challenge_type if cl.challenge_type else "None"
            print(f"-> [STAGE 1 CLASSIFIER] Status: {resp.status_code} | Cat: {cl.category} | Sig: {sig_name}", flush=True)
    except Exception as e:
        print(f"-> [STAGE 1 TLS PROBE] {type(e).__name__}: {str(e)[:70]}", flush=True)

    try:
        data, layer = await scraper_cascade.scrape(url)
        if data and data.price and data.price > 0:
            print(f"-> [STAGE 2 SUCCESS] Layer: {layer}", flush=True)
            print(f"   Title: {data.title[:55]}", flush=True)
            print(f"   Price: {data.currency} {data.price}", flush=True)
            if data.original_price:
                print(f"   Original Price: {data.currency} {data.original_price}", flush=True)
            img_disp = data.image_url[:75] if data.image_url else "None"
            print(f"   Image: {img_disp}...", flush=True)
        else:
            print(f"-> [STAGE 2 CASCADE] Returned honest gap via {layer}", flush=True)
    except Exception as e:
        print(f"-> [STAGE 2 ERROR] {e}", flush=True)

async def main():
    print("=== COMPREHENSIVE MULTI-RETAILER ANTI-BOT COVERAGE TEST ===", flush=True)
    for sys_name, store, url in EXTENDED_TARGETS:
        await probe_store(sys_name, store, url)
    print("\n=== COMPLETED COVERAGE TEST ===", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
