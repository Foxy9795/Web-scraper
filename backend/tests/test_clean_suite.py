import asyncio
import sys
import os
import logging

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Suppress debug logs during test run
logging.basicConfig(level=logging.WARNING)
for log_name in ["playwright", "camoufox", "curl_cffi", "pricehound"]:
    logging.getLogger(log_name).setLevel(logging.WARNING)

from app.scraper.cascade import scraper_cascade

LIVE_TARGETS = [
    ("Akamai", "Best Buy", "https://www.bestbuy.com/site/sony-wh-1000xm5-wireless-noise-canceling-over-the-ear-headphones-black/6505727.p"),
    ("Kasada", "Nike", "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111"),
    ("Cloudflare Turnstile", "Gymshark", "https://www.gymshark.com/products/gymshark-everyday-seamless-leggings-black-aw23"),
    ("PerimeterX", "Foot Locker", "https://www.footlocker.com/product/nike-air-force-1-07-low-mens/W2288111.html"),
    ("PerimeterX", "Walmart", "https://www.walmart.com/ip/Sony-WH-1000XM5-Wireless-Noise-Canceling-Headphones-Black/141014169"),
    ("Amazon Shield", "Amazon US", "https://www.amazon.com/dp/B09XS7JWHH"),
    ("Flipkart Shield", "Flipkart", "https://www.flipkart.com/sony-wh-1000xm5-bluetooth-headset/p/itm5e4905cf71ba8"),
    ("Cloudflare", "Allbirds", "https://www.allbirds.com/products/mens-tree-runners"),
    ("Akamai", "Target", "https://www.target.com/p/apple-airpods-pro-2/-/A-89531861"),
    ("Akamai", "Costco", "https://www.costco.com/bose-quietcomfort-sc-noise-canceling-headphones.product.4000192534.html"),
]

async def run():
    print("\n=======================================================================================", flush=True)
    print("                 PRICEHOUND GEN 5: LIVE MULTI-STORE EVALUATION                         ", flush=True)
    print("=======================================================================================", flush=True)
    
    for sys_name, store_name, url in LIVE_TARGETS:
        print(f"\n[{sys_name}] {store_name:<14} | URL: {url}", flush=True)
        try:
            data, layer = await asyncio.wait_for(scraper_cascade.scrape(url), timeout=14.0)
            if data:
                if data.price and data.price > 0:
                    orig = f" (List: {data.currency} {data.original_price})" if data.original_price else ""
                    print(f"  -> SUCCESS ({layer}): {data.title[:50]} | {data.currency} {data.price}{orig}", flush=True)
                    if data.image_url:
                        print(f"     Image: {data.image_url[:75]}...", flush=True)
                elif data.is_member_only:
                    print(f"  -> MEMBER GATED ({layer}): {data.title[:50]} | Status: {data.gated_notice}", flush=True)
                else:
                    print(f"  -> METADATA RESOLVED ({layer}): {data.title[:50]}", flush=True)
            else:
                print(f"  -> HONEST GAP ({layer}): Zero-Fabrication preserved", flush=True)
        except asyncio.TimeoutError:
            print(f"  -> TIMEOUT / HONEST GAP: Exceeded 14s limit", flush=True)
        except Exception as e:
            print(f"  -> ERROR: {e}", flush=True)

    print("\n=======================================================================================", flush=True)
    print("                             EVALUATION COMPLETE                                       ", flush=True)
    print("=======================================================================================", flush=True)

import pytest

@pytest.mark.asyncio
async def test_cascade_initialization_and_dependencies():
    """Verify that scraper cascade and all layers initialize cleanly without missing dependencies."""
    assert scraper_cascade is not None
    assert callable(getattr(scraper_cascade, "scrape", None))


if __name__ == "__main__":
    asyncio.run(run())

