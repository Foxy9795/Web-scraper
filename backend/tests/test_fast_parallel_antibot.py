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
    ("Akamai", "Costco", "https://www.costco.com/bose-quietcomfort-sc-noise-canceling-headphones.product.4000192534.html"),
    ("Akamai", "Micro Center", "https://www.microcenter.com/product/674503/msi-nvidia-geforce-rtx-4070-super-ventus-2x-white-overclocked-dual-fan-12gb-gddr6x-pcie-40-graphics-card"),
    ("Akamai", "Target", "https://www.target.com/p/apple-airpods-pro-2nd-generation-with-magsafe-case-usb-c/-/A-89531861"),

    # 2. PerimeterX / HUMAN
    ("PerimeterX", "Walmart", "https://www.walmart.com/ip/Sony-WH-1000XM5-Wireless-Noise-Canceling-Headphones-Black/141014169"),
    ("PerimeterX", "Foot Locker", "https://www.footlocker.com/product/nike-air-force-1-07-low-mens/W2288111.html"),
    
    # 3. Cloudflare Turnstile
    ("Cloudflare", "Allbirds", "https://www.allbirds.com/products/mens-tree-runners-geyser"),
    ("Cloudflare", "ASUS Store", "https://shop.asus.com/us/90nr0i01-m000r0-rog-zephyrus-g16-2024-ga605.html"),

    # 4. Kasada
    ("Kasada", "GameStop", "https://www.gamestop.com/consoles-hardware/playstation-5/consoles/products/sony-playstation-5-digital-edition-slim-console/402247.html"),
    ("Kasada", "Lululemon", "https://shop.lululemon.com/p/women-pants/Align-Pant-2/_/prod2020012"),

    # 5. DataDome
    ("DataDome", "MediaMarkt", "https://www.mediamarkt.de/de/product/_sony-wh-1000xm5-over-ear-kopfhorer-bluetooth-schwarz-2804564.html"),
    ("DataDome", "Decathlon", "https://www.decathlon.com/products/mens-hiking-shoes-waterproof-nh100-302347"),
]

sem = asyncio.Semaphore(3)

async def probe_single(sys_name, store_name, url):
    async with sem:
        profile = get_profile_by_id("chrome_win11")
        stage1_info = "Unknown"
        
        try:
            async with AsyncSession(impersonate=CHROME_TARGET) as session:
                resp = await session.get(url, headers=profile.get_headers(), timeout=5)
                cl = ResponseClassifier.classify(resp.status_code, resp.text, dict(resp.headers), len(resp.text), url)
                sig_name = f" [{cl.challenge_type}]" if cl.challenge_type else ""
                stage1_info = f"HTTP {resp.status_code} -> {cl.category}{sig_name}"
        except Exception as e:
            stage1_info = f"TLS Block ({type(e).__name__})"

        stage2_info = "Incomplete"
        try:
            data, layer = await asyncio.wait_for(scraper_cascade.scrape(url), timeout=10.0)
            if data and data.price and data.price > 0:
                stage2_info = f"SUCCESS ({layer}) - {data.title[:35]} | {data.currency} {data.price}"
            else:
                stage2_info = f"Honest Gap ({layer})"
        except asyncio.TimeoutError:
            stage2_info = "Timeout / Honest Gap"
        except Exception as e:
            stage2_info = f"Error: {e}"

        res_line = f"[{sys_name:<12}] {store_name:<14} | Stage 1: {stage1_info:<40} | Stage 2: {stage2_info}"
        print(res_line, flush=True)
        return res_line

async def main():
    print("=== EXECUTING PARALLEL MULTI-RETAILER ANTI-BOT PROBE ===", flush=True)
    tasks = [probe_single(sys_name, store, url) for sys_name, store, url in EXTENDED_TARGETS]
    await asyncio.gather(*tasks)
    print("========================================================================================", flush=True)

if __name__ == "__main__":
    asyncio.run(main())

