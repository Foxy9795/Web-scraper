"""
Targeted second-pass discovery for remaining stores:
1. /collections/all (finds product cards directly)
2. /shop and /catalog
3. Store internal search (/?s=a, /search?q=t-shirt)
4. /sitemap_index.xml
Strictly validated through is_strictly_valid_pdp.
"""
import asyncio
import gzip
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Dict, List
from urllib.parse import urljoin, urlparse

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from curl_cffi.requests import AsyncSession
from app.scraper.browser_identity import CHROME_TARGET
from clean_and_vet_pins import clean_url, is_strictly_valid_pdp

_LOC_RE = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)\s*(?:\]\]>)?\s*</loc>", re.I)
_HREF_RE = re.compile(r'href=["\']([^"\'#]+)["\']', re.I)

async def probe_store_catalog_and_search(session: AsyncSession, host: str, domain: str) -> List[str]:
    # 1. Check /collections/all and /shop
    catalog_paths = ["/collections/all", "/shop", "/catalog", "/products"]
    for cp in catalog_paths:
        try:
            r = await session.get(f"{host}{cp}", timeout=5)
            if r.status_code == 200 and r.text:
                hrefs = _HREF_RE.findall(r.text)
                valid = []
                for h in hrefs:
                    full = clean_url(urljoin(host, h))
                    if is_strictly_valid_pdp(full, domain):
                        if full not in valid:
                            valid.append(full)
                            if len(valid) >= 3:
                                return valid
        except Exception:
            continue

    # 2. Check /sitemap_index.xml
    try:
        r = await session.get(f"{host}/sitemap_index.xml", timeout=5)
        if r.status_code == 200 and "<loc>" in r.text:
            locs = _LOC_RE.findall(r.text)
            prod_sms = [l for l in locs if any(k in l.lower() for k in ("product", "item", "pdp", "goods"))]
            target_sm = prod_sms[0] if prod_sms else (locs[0] if locs else None)
            if target_sm:
                r2 = await session.get(target_sm, timeout=6)
                if r2.status_code == 200:
                    body = r2.content
                    if target_sm.endswith(".gz") or body[:2] == b"\x1f\x8b":
                        try:
                            body = gzip.decompress(body)
                        except Exception:
                            pass
                    text = body.decode("utf-8", errors="replace")
                    locs2 = _LOC_RE.findall(text)
                    valid = []
                    for loc in locs2:
                        cu = clean_url(loc)
                        if is_strictly_valid_pdp(cu, domain):
                            valid.append(cu)
                            if len(valid) >= 3:
                                return valid
    except Exception:
        pass

    # 3. Store internal search query
    search_paths = ["/search?q=bag", "/?s=bag", "/search?q=shirt", "/?s=shirt"]
    for sp in search_paths:
        try:
            r = await session.get(f"{host}{sp}", timeout=5)
            if r.status_code == 200 and r.text:
                hrefs = _HREF_RE.findall(r.text)
                valid = []
                for h in hrefs:
                    full = clean_url(urljoin(host, h))
                    if is_strictly_valid_pdp(full, domain):
                        if full not in valid:
                            valid.append(full)
                            if len(valid) >= 3:
                                return valid
        except Exception:
            continue

    return []

async def run():
    repo = BACKEND.parent
    targets_data = json.loads((repo / "docs" / "store_research" / "targets_2000.json").read_text(encoding="utf-8"))
    stores = targets_data["stores"]
    pins_file = repo / "docs" / "coverage" / "pinned_pages.json"
    pins: Dict[str, List[str]] = json.loads(pins_file.read_text(encoding="utf-8"))

    missing = [s for s in stores if s["domain"] not in pins or not pins[s["domain"]]]
    print(f"Starting pass 2 on {len(missing)} remaining stores...", flush=True)

    sem = asyncio.Semaphore(16)
    batch_size = 30
    total_found = 0

    for i in range(0, len(missing), batch_size):
        batch = missing[i:i+batch_size]
        b_num = i // batch_size + 1
        b_tot = (len(missing) + batch_size - 1) // batch_size
        print(f"Pass 2 Batch {b_num}/{b_tot} ({len(batch)} stores)...", flush=True)

        async def worker(s):
            dom = s["domain"]
            host = "https://" + dom.split("/")[0]
            async with sem:
                try:
                    async with AsyncSession(impersonate=CHROME_TARGET, timeout=7) as session:
                        return dom, await probe_store_catalog_and_search(session, host, dom)
                except Exception:
                    return dom, []

        results = await asyncio.gather(*[worker(s) for s in batch])
        hits = 0
        for dom, urls in results:
            if urls:
                pins[dom] = urls
                hits += 1
                total_found += 1
                print(f"  [Pass 2 Hit] {dom} -> {urls[0]}", flush=True)

        pins_file.write_text(json.dumps(pins, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Batch {b_num} finished: {hits}/{len(batch)} found (Total added: {total_found})", flush=True)

    final_covered = sum(1 for s in stores if s["domain"] in pins and pins[s["domain"]])
    print(f"Pass 2 complete! Total pinned: {final_covered} / {len(stores)} ({100 * final_covered // len(stores)}%)", flush=True)

if __name__ == "__main__":
    asyncio.run(run())
