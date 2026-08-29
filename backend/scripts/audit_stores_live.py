"""
PriceHound Gen 6 — Live Store Diagnostic Auditor.
Probes live registered stores and outputs structured diagnostic telemetry:
- Success vs Failure rates
- FailureReason breakdown (e.g. WAF_CHALLENGE_BLOCKED, JSONLD_ABSENT, JS_RENDER_REQUIRED, MISSING_DOM_SELECTOR)
- Resolution layer distribution (L1_HTTPX, L2_CURL_CFFI, L3_EMBEDDED, L4_CAMOUFOX)
- Response latency percentiles
"""

import sys
import os
import asyncio
import logging
import argparse
from typing import List, Dict, Any

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.scraper.cascade import ScraperCascade
from app.scraper.diagnostic_logger import diagnostic_collector, FailureReason

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pricehound.audit")

SAMPLE_AUDIT_URLS = [
    # Tier 1 Enterprise Retailers
    "https://www.amazon.com/dp/B0CX23V2ZH",
    "https://www.walmart.com/ip/Apple-AirPods-Pro-2nd-Generation/1899187178",
    "https://www.bestbuy.com/site/apple-airpods-pro-2-white/4900942.p",
    "https://www.bhphotovideo.com/c/product/1785390-REG/apple_mtjv3am_a_airpods_pro_2nd_generation.html",
    "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr/CW2288-111",
    
    # Tier 2 D2C / Shopify / WooCommerce / Magento
    "https://allbirds.com/products/mens-tree-runners",
    "https://gymshark.com/products/gymshark-apex-seamless-t-shirt-black",
]


async def run_audit(urls: List[str]):
    print("=" * 80)
    print(" PriceHound Gen 6 — Live Store Diagnostic Audit")
    print(f" Probing {len(urls)} live store endpoints...")
    print("=" * 80)

    cascade = ScraperCascade()

    for idx, url in enumerate(urls, 1):
        print(f"\n[{idx}/{len(urls)}] Probing: {url}")
        try:
            data, layer = await cascade.scrape(url)
            if data and data.price and data.price > 0:
                print(f"  --> [SUCCESS] Layer: {layer} | Title: {data.title[:45]} | Price: {data.currency} {data.price}")
            else:
                print(f"  --> [BLOCKED/FAILED] Layer: {layer} | No clean price extracted.")
        except Exception as e:
            print(f"  --> [EXCEPTION] {e}")

    print("\n" + "=" * 80)
    print(" DIAGNOSTIC TELEMETRY SUMMARY")
    print("=" * 80)
    summary = diagnostic_collector.get_summary()
    print(f"Total Attempts:     {summary['total_attempts']}")
    print(f"Successful Scrapes: {summary['successful_scrapes']}")
    print(f"Failed Scrapes:     {summary['failed_scrapes']}")
    print(f"Success Rate:       {summary['success_rate_percent']}%")
    print(f"Avg Latency:        {summary['avg_duration_ms']} ms")
    
    print("\nLayer Distribution:")
    for l_name, cnt in summary["layer_distribution"].items():
        print(f"  - {l_name}: {cnt}")

    print("\nFailure Reason Breakdown:")
    for r_name, cnt in summary["failure_reason_breakdown"].items():
        print(f"  - {r_name}: {cnt}")
    print("=" * 80)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PriceHound Live Store Diagnostic Auditor")
    parser.add_argument("--url", type=str, help="Specific product URL to audit")
    args = parser.parse_args()

    target_urls = [args.url] if args.url else SAMPLE_AUDIT_URLS
    asyncio.run(run_audit(target_urls))
