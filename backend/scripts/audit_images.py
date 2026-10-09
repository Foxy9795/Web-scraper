"""
Image audit: scrape a sample of pages that the coverage harness found working, then fetch every product image URL and check it really serves an image.

    python scripts/audit_images.py --coverage ../docs/coverage/targets_after.jsonl --limit 90 --out images.json

Read-only GETs of public pages. Reports, per page: price found, image_url present, image fetched (HTTP status, content type, bytes, seconds), candidates found.
An image counts as loadable when the response is 200 and the bytes start with a JPEG/PNG/GIF/WebP signature (so a mislabelled content-type that browsers still render is not counted as broken).
"""
import argparse
import asyncio
import json
import os
import random
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="imgaudit_"))

from curl_cffi.requests import AsyncSession  # noqa: E402

from app.scraper.cascade import ScraperCascade  # noqa: E402

_SIGNATURES = (bytes([0xFF, 0xD8, 0xFF]), bytes([0x89]) + b"PNG", b"GIF8", b"RIFF")
_WORKING = ("VERIFIED_FEED", "STRUCTURED_OK", "ID_VERIFIED", "DOM_ONLY")


def sample_pages(coverage_path: str, limit: int, seed: int):
    rows = [json.loads(line) for line in open(coverage_path, encoding="utf-8") if line.strip()]
    pages = []
    for row in rows:
        if row.get("outcome") in _WORKING:
            priced = [p for p in row.get("pages", []) if p.get("price")]
            if priced:
                pages.append((row["domain"], priced[0]["url"]))
    random.Random(seed).shuffle(pages)
    return pages[:limit]


async def check_image(session, url, page_url):
    if not url:
        return {"status": "missing"}
    started = time.time()
    try:
        resp = await session.get(url, timeout=20, headers={"Referer": f"https://{urlparse(page_url).netloc}/"})
    except Exception as exc:
        return {"status": "error", "why": type(exc).__name__}
    body = resp.content or b""
    loadable = resp.status_code == 200 and len(body) > 1500 and (body.startswith(_SIGNATURES) or b"ftypavif" in body[:16])
    return {"status": "ok" if loadable else "broken", "http": resp.status_code, "ctype": resp.headers.get("content-type", ""), "bytes": len(body), "fetch_s": round(time.time() - started, 2)}


async def audit_one(sem, session, cascade, domain, url):
    async with sem:
        started = time.time()
        try:
            data, layer = await asyncio.wait_for(cascade.scrape(url), 100)
        except Exception as exc:
            return {"domain": domain, "url": url, "scrape": f"ERR {type(exc).__name__}"}
        if not data:
            return {"domain": domain, "url": url, "scrape": "none", "scrape_s": round(time.time() - started, 1)}
        return {"domain": domain, "url": url, "scrape": "ok", "layer": layer, "scrape_s": round(time.time() - started, 1), "image_url": data.image_url,
                "n_candidates": len(data.image_candidates or []), "image": await check_image(session, data.image_url, url)}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coverage", required=True)
    ap.add_argument("--limit", type=int, default=90)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--out", default="images.json")
    args = ap.parse_args()
    pages = sample_pages(args.coverage, args.limit, args.seed)
    sem = asyncio.Semaphore(args.concurrency)
    cascade = ScraperCascade()
    async with AsyncSession(impersonate="chrome124") as session:
        results = await asyncio.gather(*(audit_one(sem, session, cascade, d, u) for d, u in pages))
    json.dump(results, open(args.out, "w", encoding="utf-8"), indent=1)
    scraped = [r for r in results if r["scrape"] == "ok"]
    counts = Counter(r["image"]["status"] for r in scraped)
    print(f"pages {len(results)} | scraped {len(scraped)} | image ok {counts['ok']} broken {counts['broken']} missing {counts['missing']} error {counts['error']}")
    for r in scraped:
        if r["image"]["status"] != "ok":
            print(f"  PROBLEM {r['domain']:26} {r['image']} {(r.get('image_url') or 'NONE')[:90]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
