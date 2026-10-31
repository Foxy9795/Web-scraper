"""
High-yield Pass 3 discovery for the remaining ~420 stores.
Properly handles path prefixes (e.g. asics.com/in), parses full sitemap.xml files,
checks robots.txt for sitemap declarations, and extracts product locs.
Strictly vetted with clean_and_vet_pins.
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
from urllib.parse import urljoin, urlparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from curl_cffi.requests import AsyncSession
from app.scraper.browser_identity import CHROME_TARGET
from clean_and_vet_pins import clean_url, is_strictly_valid_pdp

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("discover_pass3")

_LOC_RE = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)\s*(?:\]\]>)?\s*</loc>", re.I)
_HREF_RE = re.compile(r'href=["\']([^"\'#]+)["\']', re.I)

async def discover_store_deep(session: AsyncSession, domain: str) -> List[str]:
    parts = domain.split("/", 1)
    base_host = parts[0]
    prefix = ("/" + parts[1].strip("/")) if len(parts) > 1 else ""

    hosts_to_try = [f"https://{base_host}", f"https://www.{base_host}"]
    if base_host.startswith("www."):
        hosts_to_try = [f"https://{base_host}", f"https://{base_host[4:]}"]

    for host in hosts_to_try:
        base_url = f"{host}{prefix}"
        
        # 1. Check robots.txt for sitemaps
        sitemaps = set()
        try:
            r = await session.get(f"{host}/robots.txt", timeout=4)
            if r.status_code == 200 and r.text:
                for line in r.text.splitlines():
                    if line.lower().startswith("sitemap:"):
                        sm = line.split(":", 1)[1].strip()
                        if sm.startswith("http"):
                            sitemaps.add(sm)
        except Exception:
            pass

        # Standard sitemap paths
        sitemaps.add(f"{base_url}/sitemap.xml")
        sitemaps.add(f"{host}/sitemap.xml")
        sitemaps.add(f"{base_url}/sitemap_index.xml")
        sitemaps.add(f"{base_url}/product-sitemap.xml")
        sitemaps.add(f"{base_url}/sitemap_products_1.xml")

        # Probe sitemaps
        for sm_url in list(sitemaps)[:3]:
            try:
                r = await session.get(sm_url, timeout=3.5)
                if r.status_code == 200 and ("<loc>" in r.text or "sitemap" in r.text.lower()):
                    body = r.content
                    if sm_url.endswith(".gz") or body[:2] == b"\x1f\x8b":
                        try:
                            body = gzip.decompress(body)
                        except Exception:
                            continue
                    text = body.decode("utf-8", errors="replace")
                    locs = _LOC_RE.findall(text)
                    
                    # If this is an index, check child sitemaps with "product" or "item" or first few
                    sub_sms = [l for l in locs if any(k in l.lower() for k in ("product", "item", "pdp", "catalog", "goods", "detail")) and l.lower().endswith((".xml", ".gz", ".xml.gz"))]
                    if not sub_sms and any(l.endswith((".xml", ".gz", ".xml.gz")) for l in locs[:3]):
                        sub_sms = [l for l in locs[:2] if l.endswith((".xml", ".gz", ".xml.gz"))]

                    if sub_sms:
                        try:
                            r_sub = await session.get(sub_sms[0], timeout=3.5)
                            if r_sub.status_code == 200:
                                sub_body = r_sub.content
                                if sub_sms[0].endswith(".gz") or sub_body[:2] == b"\x1f\x8b":
                                    sub_body = gzip.decompress(sub_body)
                                locs = _LOC_RE.findall(sub_body.decode("utf-8", errors="replace"))
                        except Exception:
                            pass

                    valid = []
                    for loc in locs:
                        cu = clean_url(loc)
                        if is_strictly_valid_pdp(cu, domain):
                            valid.append(cu)
                            if len(valid) >= 3:
                                return valid
                    if valid:
                        return valid
            except Exception:
                continue

        # 2. Check /products.json
        for ep in [f"{base_url}/products.json?limit=5"]:
            try:
                r = await session.get(ep, timeout=3.0)
                if r.status_code == 200 and "products" in r.text:
                    data = r.json()
                    valid = []
                    for p in data.get("products", []):
                        h = p.get("handle")
                        if h:
                            u = f"{host}/products/{h}"
                            if is_strictly_valid_pdp(u, domain):
                                valid.append(u)
                    if valid:
                        return valid[:3]
            except Exception:
                pass

        # 3. Check /collections/all or /shop
        for ep in [f"{base_url}/collections/all", f"{base_url}/shop"]:
            try:
                r = await session.get(ep, timeout=3.5)
                if r.status_code == 200 and r.text:
                    hrefs = _HREF_RE.findall(r.text)
                    valid = []
                    for h in hrefs:
                        full = clean_url(urljoin(ep, h))
                        if is_strictly_valid_pdp(full, domain):
                            if full not in valid:
                                valid.append(full)
                                if len(valid) >= 3:
                                    return valid
            except Exception:
                pass

    return []

async def main():
    repo = BACKEND.parent
    targets_data = json.loads((repo / "docs" / "store_research" / "targets_2000.json").read_text(encoding="utf-8"))
    stores = targets_data["stores"]

    pins_file = repo / "docs" / "coverage" / "pinned_pages.json"
    pins: Dict[str, List[str]] = json.loads(pins_file.read_text(encoding="utf-8"))

    missing = [s for s in stores if s["domain"] not in pins or not pins[s["domain"]]]
    logger.info(f"Pass 3 Deep Discovery on {len(missing)} remaining stores...")

    sem = asyncio.Semaphore(16)
    batch_size = 25
    total_added = 0

    for i in range(0, len(missing), batch_size):
        batch = missing[i:i+batch_size]
        b_num = i // batch_size + 1
        b_tot = (len(missing) + batch_size - 1) // batch_size
        logger.info(f"--- Pass 3 Batch {b_num}/{b_tot} ({len(batch)} stores) ---")

        async def worker(s):
            dom = s["domain"]
            async with sem:
                try:
                    async with AsyncSession(impersonate=CHROME_TARGET, timeout=7) as session:
                        res = await asyncio.wait_for(discover_store_deep(session, dom), timeout=7.0)
                        return dom, res
                except Exception:
                    return dom, []

        results = await asyncio.gather(*[worker(s) for s in batch])
        batch_hits = 0
        for dom, urls in results:
            if urls:
                pins[dom] = urls
                batch_hits += 1
                total_added += 1
                logger.info(f"  [Pass 3 Hit] {dom}: {urls[0]}")

        # Save checkpoint
        pins_file.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info(f"Batch {b_num} done: {batch_hits}/{len(batch)} found (Total added: {total_added})")

    final_covered = sum(1 for s in stores if s["domain"] in pins and pins[s["domain"]])
    logger.info(f"Pass 3 Complete! Total strictly pinned targets: {final_covered} / {len(stores)} ({100 * final_covered // len(stores)}%)")

if __name__ == "__main__":
    asyncio.run(main())
