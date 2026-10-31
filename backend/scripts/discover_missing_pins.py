"""
Multi-tier product page discovery for 2000-store list.
Finds real, verified PDP URLs using local verified caches, public platform feeds, sitemaps, and public archives (Waymore).
Every URL is strictly vetted with is_genuine_product_pdp_url and non_product_url_reason.
"""
import asyncio
import json
import logging
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from curl_cffi.requests import AsyncSession
from app.scraper.browser_identity import CHROME_TARGET
from app.scraper import archive_discovery
from app.services.store_registry import is_genuine_product_pdp_url
from measure_store_coverage import non_product_url_reason

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("discover_pins")

TRACKING_PARAMS = {
    "srsltid", "gclid", "gclsrc", "dclid", "fbclid", "msclkid", "yclid", "mc_cid", "mc_eid",
    "igshid", "_ga", "_gl", "ref", "ref_", "referrer", "cmpid", "cm_mmc", "cm_sp", "affid",
    "affiliate", "aff", "irclickid", "ranmid", "raneaid", "ransiteid", "cjevent", "cjdata",
    "awc", "promo_id", "campaign", "emid", "apid", "cmt", "lan", "d_id", "uls_trackid",
    "tracking_id", "pdp_filters", "search_layout", "storeid", "landing", "forceinapp", "from",
}
TRACKING_PREFIXES = ("utm_", "pd_rd_", "pf_rd_", "mkt_", "ga_", "wt.", "adobe_", "matt_", "cq_", "reco_", "polycard", "cm_")

_LOC_RE = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)\s*(?:\]\]>)?\s*</loc>", re.I)
_HREF_RE = re.compile(r'href=["\']([^"\'#]+)["\']', re.I)

def clean_url(url: str) -> str:
    p = urlparse(url.strip())
    keep = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
            if k.lower() not in TRACKING_PARAMS and not k.lower().startswith(TRACKING_PREFIXES)]
    return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(keep), ""))

def is_valid_pdp(url: str, host: str, domain: str) -> bool:
    if not url.startswith("http"):
        return False
    u_host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    base = domain.split("/")[0].lower().removeprefix("www.")
    if not (u_host == base or u_host.endswith("." + base)):
        return False
    if non_product_url_reason(url, host):
        return False
    if not is_genuine_product_pdp_url(url):
        return False
    return True

async def fetch_platform_api(session: AsyncSession, host: str, domain: str) -> List[str]:
    # 1. Shopify /products.json
    try:
        r = await session.get(f"{host}/products.json?limit=5", timeout=8)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict) and "products" in data:
                urls = []
                for p in data["products"]:
                    handle = p.get("handle")
                    if handle:
                        u = f"{host}/products/{handle}"
                        if is_valid_pdp(u, host, domain):
                            urls.append(u)
                if urls:
                    return urls
    except Exception:
        pass

    # 2. WooCommerce /wp-json/wc/store/v1/products
    try:
        r = await session.get(f"{host}/wp-json/wc/store/v1/products?per_page=5", timeout=8)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                urls = []
                for p in data:
                    permalink = p.get("permalink")
                    if permalink and is_valid_pdp(permalink, host, domain):
                        urls.append(clean_url(permalink))
                if urls:
                    return urls
    except Exception:
        pass

    return []

async def fetch_sitemap_pdps(session: AsyncSession, host: str, domain: str) -> List[str]:
    sitemap_paths = [
        "/sitemap_products_1.xml",
        "/product-sitemap.xml",
        "/sitemap-products.xml",
        "/sitemap/products.xml",
        "/sitemap.xml",
        "/sitemaps.xml",
    ]
    for sp in sitemap_paths:
        try:
            r = await session.get(f"{host}{sp}", timeout=10)
            if r.status_code == 200 and ("<loc>" in r.text or "<sitemap>" in r.text):
                locs = _LOC_RE.findall(r.text)
                # Check if this is a sitemap index containing a product sitemap
                sub_sm = [l for l in locs if "product" in l.lower() and l.lower().endswith((".xml", ".gz", ".xml.gz"))]
                if sub_sm:
                    try:
                        r_sub = await session.get(sub_sm[0], timeout=10)
                        if r_sub.status_code == 200:
                            locs = _LOC_RE.findall(r_sub.text)
                    except Exception:
                        pass
                
                valid = []
                for u in locs:
                    cu = clean_url(u)
                    if is_valid_pdp(cu, host, domain):
                        valid.append(cu)
                        if len(valid) >= 5:
                            break
                if valid:
                    return valid
        except Exception:
            continue
    return []

async def fetch_homepage_links(session: AsyncSession, host: str, domain: str) -> List[str]:
    try:
        r = await session.get(host, timeout=12)
        if r.status_code == 200:
            from urllib.parse import urljoin
            hrefs = _HREF_RE.findall(r.text)
            valid = []
            for h in hrefs:
                full = clean_url(urljoin(host, h))
                if is_valid_pdp(full, host, domain):
                    if full not in valid:
                        valid.append(full)
                        if len(valid) >= 3:
                            break
            if valid:
                return valid
    except Exception:
        pass
    return []

async def fetch_archive_pdps(domain: str) -> List[str]:
    try:
        host = "https://" + domain.split("/")[0]
        urls = await archive_discovery.archive_urls(domain)
        valid = []
        for u in urls:
            cu = clean_url(u)
            if is_valid_pdp(cu, host, domain):
                if cu not in valid:
                    valid.append(cu)
                    if len(valid) >= 3:
                        break
        return valid
    except Exception as e:
        logger.debug(f"Archive lookup failed for {domain}: {e}")
        return []

async def discover_store(s: dict, sem: asyncio.Semaphore) -> tuple:
    domain = s["domain"]
    host = "https://" + domain.split("/")[0]
    async with sem:
        try:
            async with AsyncSession(impersonate=CHROME_TARGET, timeout=15) as session:
                # Tier 1: Platform API
                urls = await fetch_platform_api(session, host, domain)
                if urls:
                    return domain, "platform_api", urls[:3]

                # Tier 2: Sitemaps
                urls = await fetch_sitemap_pdps(session, host, domain)
                if urls:
                    return domain, "sitemap", urls[:3]

                # Tier 3: Homepage Links
                urls = await fetch_homepage_links(session, host, domain)
                if urls:
                    return domain, "homepage", urls[:3]
        except Exception:
            pass

        # Tier 4: Public Archives (Waymore)
        try:
            urls = await fetch_archive_pdps(domain)
            if urls:
                return domain, "archive", urls[:3]
        except Exception:
            pass

    return domain, "none", []

async def main():
    repo = BACKEND.parent
    targets_file = repo / "docs" / "store_research" / "targets_2000.json"
    targets_data = json.loads(targets_file.read_text(encoding="utf-8"))
    stores = targets_data["stores"]
    logger.info(f"Loaded {len(stores)} targets from {targets_file.name}")

    pins_file = repo / "docs" / "coverage" / "pinned_pages.json"
    pins: Dict[str, List[str]] = json.loads(pins_file.read_text(encoding="utf-8")) if pins_file.exists() else {}
    logger.info(f"Loaded {len(pins)} existing pins from {pins_file.name}")

    # Step 1: Merge local verified sources
    local_added = 0
    # 1. new_arrivals.json
    na_file = BACKEND / "data_app" / "new_arrivals.json"
    if na_file.exists():
        na = json.loads(na_file.read_text(encoding="utf-8"))
        for url in na.get("items", {}).keys():
            cu = clean_url(url)
            u_host = (urlparse(cu).hostname or "").lower().removeprefix("www.")
            for s in stores:
                d = s["domain"]
                base = d.split("/")[0].lower().removeprefix("www.")
                if u_host == base or u_host.endswith("." + base):
                    if is_valid_pdp(cu, "https://" + u_host, d):
                        if d not in pins or not pins[d]:
                            pins[d] = [cu]
                            local_added += 1
                        elif cu not in pins[d] and len(pins[d]) < 3:
                            pins[d].append(cu)

    # 2. coverage_2000.jsonl
    cov_file = BACKEND / "coverage_2000.jsonl"
    if cov_file.exists():
        with open(cov_file, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip(): continue
                r = json.loads(line)
                d = r.get("domain")
                if d and (d not in pins or not pins[d]):
                    working = [p.get("url") for p in r.get("pages", []) if p.get("class") in (
                        "VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "ID_VERIFIED", "DOM_ONLY", "OUT_OF_STOCK"
                    ) and p.get("url")]
                    valid = [clean_url(u) for u in working if is_valid_pdp(clean_url(u), "https://" + d, d)]
                    if valid:
                        pins[d] = valid[:3]
                        local_added += 1

    # 3. archive_candidates.json
    ac_file = repo / "docs" / "coverage" / "archive_candidates.json"
    if ac_file.exists():
        ac = json.loads(ac_file.read_text(encoding="utf-8"))
        for d, urls in ac.items():
            if d and (d not in pins or not pins[d]) and urls:
                valid = [clean_url(u) for u in urls if is_valid_pdp(clean_url(u), "https://" + d, d)]
                if valid:
                    pins[d] = valid[:3]
                    local_added += 1

    # 4. triage files
    for tf in (repo / "docs" / "coverage" / "triage").glob("*pin*.json"):
        try:
            tdata = json.loads(tf.read_text(encoding="utf-8"))
            for d, urls in tdata.items():
                if d and (d not in pins or not pins[d]):
                    ulist = urls if isinstance(urls, list) else [urls]
                    valid = [clean_url(u) for u in ulist if is_valid_pdp(clean_url(u), "https://" + d, d)]
                    if valid:
                        pins[d] = valid[:3]
                        local_added += 1
        except Exception:
            pass

    logger.info(f"Merged local sources. Total stores now pinned: {len(pins)} (added {local_added} stores)")

    # Save checkpoint
    pins_file.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")

    # Step 2: Identify remaining missing stores
    missing_stores = [s for s in stores if s["domain"] not in pins or not pins[s["domain"]]]
    logger.info(f"Stores still needing live discovery: {len(missing_stores)}")

    # Concurrency paced at 8 stores as required by repo rules
    sem = asyncio.Semaphore(8)
    batch_size = 50
    for i in range(0, len(missing_stores), batch_size):
        batch = missing_stores[i:i+batch_size]
        logger.info(f"Processing batch {i // batch_size + 1}/{(len(missing_stores) + batch_size - 1) // batch_size} ({len(batch)} stores)...")
        tasks = [discover_store(s, sem) for s in batch]
        results = await asyncio.gather(*tasks)

        batch_hits = 0
        for domain, method, urls in results:
            if urls:
                pins[domain] = urls
                batch_hits += 1
                logger.info(f"  + {domain} [{method}]: {urls[0]}")

        logger.info(f"Batch finished: {batch_hits}/{len(batch)} stores discovered")
        # Write checkpoint after each batch
        pins_file.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")

    final_covered = sum(1 for s in stores if s["domain"] in pins and pins[s["domain"]])
    logger.info(f"Discovery complete! Total 2000 targets with verified pins: {final_covered} / {len(stores)} ({100 * final_covered // len(stores)}%)")

if __name__ == "__main__":
    asyncio.run(main())
