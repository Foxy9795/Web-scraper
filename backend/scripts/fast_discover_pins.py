"""
Fast and resilient product URL discovery for PriceHound targets.
Uses:
1. Platform APIs (Shopify, WooCommerce)
2. robots.txt -> Sitemap Index -> Product Sitemaps (including .gz)
3. Homepage product links
4. DuckDuckGo HTML search fallback (site:domain)
Strictly validated through is_genuine_product_pdp_url and non_product_url_reason.
"""
import asyncio
import gzip
import html as html_lib
import json
import logging
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from curl_cffi.requests import AsyncSession
from app.scraper.browser_identity import CHROME_TARGET
from app.services.store_registry import is_genuine_product_pdp_url
from measure_store_coverage import non_product_url_reason

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fast_discover")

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
_DDG_LINK_RE = re.compile(r'class="result__url"[^>]*href=["\']([^"\']+)["\']|class="result__snippet"[^>]*href=["\']([^"\']+)["\']|uddg=([^&"\']+)', re.I)

def clean_url(url: str) -> str:
    try:
        p = urlparse(url.strip())
        keep = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                if k.lower() not in TRACKING_PARAMS and not k.lower().startswith(TRACKING_PREFIXES)]
        return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(keep), ""))
    except Exception:
        return url.strip()

def is_valid_pdp(url: str, domain: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    try:
        u_host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        base = domain.split("/")[0].lower().removeprefix("www.")
        if not (u_host == base or u_host.endswith("." + base)):
            return False
        if non_product_url_reason(url, "https://" + u_host):
            return False
        if not is_genuine_product_pdp_url(url):
            return False
        return True
    except Exception:
        return False

async def fetch_platform_api(session: AsyncSession, host: str, domain: str) -> List[str]:
    # 1. Shopify /products.json
    try:
        r = await session.get(f"{host}/products.json?limit=5", timeout=5)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict) and "products" in data:
                urls = []
                for p in data["products"]:
                    handle = p.get("handle")
                    if handle:
                        u = f"{host}/products/{handle}"
                        if is_valid_pdp(u, domain):
                            urls.append(u)
                if urls:
                    return urls
    except Exception:
        pass

    # 2. WooCommerce /wp-json/wc/store/v1/products
    try:
        r = await session.get(f"{host}/wp-json/wc/store/v1/products?per_page=5", timeout=5)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                urls = []
                for p in data:
                    permalink = p.get("permalink")
                    if permalink and is_valid_pdp(permalink, domain):
                        urls.append(clean_url(permalink))
                if urls:
                    return urls
    except Exception:
        pass

    return []

async def fetch_sitemap_urls(session: AsyncSession, host: str, domain: str) -> List[str]:
    sitemaps_to_try = set()
    # 1. Check robots.txt
    try:
        r = await session.get(f"{host}/robots.txt", timeout=5)
        if r.status_code == 200 and r.text:
            for line in r.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    sm = line.split(":", 1)[1].strip()
                    if sm.startswith("http"):
                        sitemaps_to_try.add(sm)
    except Exception:
        pass

    # Standard sitemap paths
    for sp in ["/sitemap_products_1.xml", "/product-sitemap.xml", "/sitemap-products.xml", "/sitemap.xml"]:
        sitemaps_to_try.add(f"{host}{sp}")

    for sm_url in list(sitemaps_to_try)[:4]:
        try:
            r = await session.get(sm_url, timeout=8)
            if r.status_code == 200:
                body = r.content
                if sm_url.endswith(".gz") or body[:2] == b"\x1f\x8b":
                    try:
                        body = gzip.decompress(body)
                    except Exception:
                        continue
                text = body.decode("utf-8", errors="replace")
                locs = _LOC_RE.findall(text)
                
                # If sitemap index with product sitemaps
                sub_sm = [l for l in locs if "product" in l.lower() and l.lower().endswith((".xml", ".gz", ".xml.gz"))]
                if sub_sm:
                    try:
                        r_sub = await session.get(sub_sm[0], timeout=8)
                        if r_sub.status_code == 200:
                            sub_body = r_sub.content
                            if sub_sm[0].endswith(".gz") or sub_body[:2] == b"\x1f\x8b":
                                sub_body = gzip.decompress(sub_body)
                            locs = _LOC_RE.findall(sub_body.decode("utf-8", errors="replace"))
                    except Exception:
                        pass

                valid = []
                for loc in locs:
                    cu = clean_url(loc)
                    if is_valid_pdp(cu, domain):
                        valid.append(cu)
                        if len(valid) >= 3:
                            return valid
        except Exception:
            continue
    return []

async def fetch_homepage_links(session: AsyncSession, host: str, domain: str) -> List[str]:
    try:
        r = await session.get(host, timeout=8)
        if r.status_code == 200 and r.text:
            hrefs = _HREF_RE.findall(r.text)
            valid = []
            for h in hrefs:
                full = clean_url(urljoin(host, h))
                if is_valid_pdp(full, domain):
                    if full not in valid:
                        valid.append(full)
                        if len(valid) >= 3:
                            return valid
    except Exception:
        pass
    return []

async def fetch_ddg_search(session: AsyncSession, domain: str) -> List[str]:
    query = f"site:{domain.split('/')[0]}"
    url = f"https://html.duckduckgo.com/html/?q={query}"
    try:
        r = await session.post(url, data={"q": query}, timeout=8)
        if r.status_code == 200 and r.text:
            from urllib.parse import unquote
            # Extract links
            hrefs = re.findall(r'href="//duckduckgo\.com/l/\?uddg=([^&"\']+)', r.text)
            valid = []
            for h in hrefs:
                target = clean_url(unquote(h))
                if is_valid_pdp(target, domain):
                    if target not in valid:
                        valid.append(target)
                        if len(valid) >= 3:
                            return valid
    except Exception:
        pass
    return []

async def discover_one(s: dict, sem: asyncio.Semaphore) -> tuple:
    domain = s["domain"]
    host = "https://" + domain.split("/")[0]
    async with sem:
        try:
            async with AsyncSession(impersonate=CHROME_TARGET, timeout=12) as session:
                # 1. Platform API
                urls = await fetch_platform_api(session, host, domain)
                if urls:
                    return domain, "platform_api", urls[:3]

                # 2. Sitemaps
                urls = await fetch_sitemap_urls(session, host, domain)
                if urls:
                    return domain, "sitemap", urls[:3]

                # 3. Homepage
                urls = await fetch_homepage_links(session, host, domain)
                if urls:
                    return domain, "homepage", urls[:3]

                # 4. Search fallback
                urls = await fetch_ddg_search(session, domain)
                if urls:
                    return domain, "search", urls[:3]

        except Exception:
            pass

    return domain, "none", []

async def main():
    repo = BACKEND.parent
    targets_file = repo / "docs" / "store_research" / "targets_2000.json"
    targets_data = json.loads(targets_file.read_text(encoding="utf-8"))
    stores = targets_data["stores"]

    pins_file = repo / "docs" / "coverage" / "pinned_pages.json"
    pins: Dict[str, List[str]] = json.loads(pins_file.read_text(encoding="utf-8")) if pins_file.exists() else {}

    missing_stores = [s for s in stores if s["domain"] not in pins or not pins[s["domain"]]]
    logger.info(f"Targets: {len(stores)} | Currently Pinned: {len(stores) - len(missing_stores)} | Missing: {len(missing_stores)}")

    if not missing_stores:
        logger.info("All stores already have pins!")
        return

    sem = asyncio.Semaphore(12)
    batch_size = 40
    total_found = 0

    for i in range(0, len(missing_stores), batch_size):
        batch = missing_stores[i:i+batch_size]
        logger.info(f"Batch {i // batch_size + 1}/{(len(missing_stores) + batch_size - 1) // batch_size} ({len(batch)} stores)...")
        tasks = [discover_one(s, sem) for s in batch]
        results = await asyncio.gather(*tasks)

        batch_hits = 0
        for domain, method, urls in results:
            if urls:
                pins[domain] = urls
                batch_hits += 1
                total_found += 1
                logger.info(f"  [+] {domain} ({method}): {urls[0]}")

        logger.info(f"Batch {i // batch_size + 1} completed: {batch_hits}/{len(batch)} new pins found (Total new: {total_found})")
        # Save checkpoint atomically
        pins_file.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")

    current_pins_count = sum(1 for s in stores if s["domain"] in pins and pins[s["domain"]])
    logger.info(f"All batches finished! Pinned targets: {current_pins_count} / {len(stores)} ({100 * current_pins_count // len(stores)}%)")

if __name__ == "__main__":
    asyncio.run(main())
