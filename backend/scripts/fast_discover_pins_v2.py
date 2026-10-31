"""
Ultra-fast concurrent product URL discovery engine for PriceHound targets.
Runs platform API, sitemap, homepage, and search strategies concurrently with early exit.
Zero invented values, strict URL validation via is_genuine_product_pdp_url and non_product_url_reason.
"""
import asyncio
import gzip
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from curl_cffi.requests import AsyncSession
from app.scraper.browser_identity import CHROME_TARGET
from app.services.store_registry import is_genuine_product_pdp_url
from measure_store_coverage import non_product_url_reason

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

async def try_platform_api(session: AsyncSession, host: str, domain: str) -> List[str]:
    # 1. Shopify
    for ep in ["/products.json?limit=4", "/collections/all/products.json?limit=4"]:
        try:
            r = await session.get(f"{host}{ep}", timeout=4)
            if r.status_code == 200 and "products" in r.text:
                data = r.json()
                urls = []
                for p in data.get("products", []):
                    h = p.get("handle")
                    if h:
                        u = f"{host}/products/{h}"
                        if is_valid_pdp(u, domain):
                            urls.append(u)
                if urls:
                    return urls[:3]
        except Exception:
            pass

    # 2. WooCommerce
    try:
        r = await session.get(f"{host}/wp-json/wc/store/v1/products?per_page=4", timeout=4)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                urls = [clean_url(p["permalink"]) for p in data if p.get("permalink") and is_valid_pdp(clean_url(p["permalink"]), domain)]
                if urls:
                    return urls[:3]
    except Exception:
        pass
    return []

async def try_sitemaps(session: AsyncSession, host: str, domain: str) -> List[str]:
    candidates = [
        f"{host}/sitemap_products_1.xml",
        f"{host}/product-sitemap.xml",
        f"{host}/sitemap-products.xml",
        f"{host}/sitemap.xml",
    ]
    for sm in candidates:
        try:
            r = await session.get(sm, timeout=4.5)
            if r.status_code == 200 and ("<loc>" in r.text or "sitemap" in r.text.lower()):
                locs = _LOC_RE.findall(r.text)
                sub_sm = [l for l in locs if "product" in l.lower() and l.lower().endswith((".xml", ".gz", ".xml.gz"))]
                if sub_sm:
                    try:
                        r2 = await session.get(sub_sm[0], timeout=4.5)
                        if r2.status_code == 200:
                            locs = _LOC_RE.findall(r2.text)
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

async def try_homepage(session: AsyncSession, host: str, domain: str) -> List[str]:
    try:
        r = await session.get(host, timeout=5)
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

async def try_ddg_search(session: AsyncSession, domain: str) -> List[str]:
    query = f"site:{domain.split('/')[0]}"
    url = f"https://html.duckduckgo.com/html/?q={query}"
    try:
        r = await session.post(url, data={"q": query}, timeout=4.5)
        if r.status_code == 200 and r.text:
            from urllib.parse import unquote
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

async def discover_store(s: dict, sem: asyncio.Semaphore) -> tuple:
    domain = s["domain"]
    host = "https://" + domain.split("/")[0]

    async with sem:
        try:
            async with AsyncSession(impersonate=CHROME_TARGET, timeout=6) as session:
                # Run API, Sitemap, and Homepage concurrently
                tasks = [
                    try_platform_api(session, host, domain),
                    try_sitemaps(session, host, domain),
                    try_homepage(session, host, domain),
                ]
                # Return as soon as any completes with non-empty results
                for coro in asyncio.as_completed(tasks):
                    try:
                        urls = await coro
                        if urls:
                            return domain, urls
                    except Exception:
                        pass

                # If all three returned empty, try search fallback
                urls = await try_ddg_search(session, domain)
                if urls:
                    return domain, urls

        except Exception:
            pass

    return domain, []

async def run_discovery():
    repo = BACKEND.parent
    targets_file = repo / "docs" / "store_research" / "targets_2000.json"
    targets_data = json.loads(targets_file.read_text(encoding="utf-8"))
    stores = targets_data["stores"]

    pins_file = repo / "docs" / "coverage" / "pinned_pages.json"
    pins: Dict[str, List[str]] = json.loads(pins_file.read_text(encoding="utf-8")) if pins_file.exists() else {}

    missing_stores = [s for s in stores if s["domain"] not in pins or not pins[s["domain"]]]
    print(f"Total Targets: {len(stores)} | Pinned: {len(stores) - len(missing_stores)} | Missing: {len(missing_stores)}", flush=True)

    if not missing_stores:
        print("All stores are already pinned!", flush=True)
        return

    sem = asyncio.Semaphore(16)
    batch_size = 30
    total_found = 0
    t_start = time.time()

    for i in range(0, len(missing_stores), batch_size):
        batch = missing_stores[i:i+batch_size]
        b_num = i // batch_size + 1
        b_total = (len(missing_stores) + batch_size - 1) // batch_size
        print(f"--- Batch {b_num}/{b_total} ({len(batch)} stores) ---", flush=True)

        # Wrap each store in an 8-second hard timeout
        async def bounded_discover(store):
            try:
                return await asyncio.wait_for(discover_store(store, sem), timeout=8.0)
            except Exception:
                return store["domain"], []

        results = await asyncio.gather(*[bounded_discover(s) for s in batch])
        batch_hits = 0
        for dom, urls in results:
            if urls:
                pins[dom] = urls
                batch_hits += 1
                total_found += 1
                print(f"  + {dom}: {urls[0]}", flush=True)

        # Save checkpoint
        pins_file.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")
        elapsed = time.time() - t_start
        print(f"Batch {b_num} done: {batch_hits}/{len(batch)} found (Total added: {total_found}) [Elapsed: {elapsed:.1f}s]", flush=True)

    final_covered = sum(1 for s in stores if s["domain"] in pins and pins[s["domain"]])
    print(f"Discovery complete! Total pinned targets: {final_covered} / {len(stores)} ({100 * final_covered // len(stores)}%)", flush=True)

if __name__ == "__main__":
    asyncio.run(run_discovery())
