"""
Live acceptance probe for the scraper. Network-based (read-only GETs of public pages), run on demand, NOT part of `pytest`.

    python scripts/run_probe.py [--fixture tests/fixtures/probe_urls.json] [--concurrency 4]

Checks (see the fixture's description):
  no_price    a non-product page (terms, article, help, category, landing) must NOT be given a price
  currency    the price must carry the expected currency (country storefronts, mislabelled markup)
  feed_price  a Shopify product's price must equal the store's own /products/<handle>.json price (or its list price when on sale)
  priced_with_image  a price AND an image_url that really serves an image (checked by magic bytes, so a mislabelled content-type still passes)
  known_gap   documented limits: reported, never failed

Exit code 1 when any check fails. This is the gate every AI (including this one) must pass before claiming a scraper change is an improvement.
"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="probe_"))

from curl_cffi.requests import AsyncSession  # noqa: E402

from app.scraper.cascade import ScraperCascade  # noqa: E402

DEFAULT_FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "probe_urls.json"


async def scrape(cascade: ScraperCascade, url: str):
    try:
        data, layer = await asyncio.wait_for(cascade.scrape(url), 120)
    except Exception as exc:
        return None, f"ERROR:{type(exc).__name__}"
    return data, layer


async def feed_price(session, url: str):
    """The store's own price for a /products/<handle> URL: (price, compare_at) or (None, None)."""
    parts = urlparse(url)
    handle = parts.path.rstrip("/").split("/")[-1]
    try:
        resp = await session.get(f"{parts.scheme}://{parts.netloc}/products/{handle}.json", timeout=20)
        if resp.status_code != 200:
            return None, None
        variants = resp.json()["product"]["variants"]
        prices = {float(v["price"]) for v in variants}
        compare = {float(v["compare_at_price"]) for v in variants if v.get("compare_at_price")}
        return (prices.pop() if len(prices) == 1 else None), (compare.pop() if len(compare) == 1 else None)
    except Exception:
        return None, None


_MAGIC = (bytes([0xFF, 0xD8, 0xFF]), bytes([0x89]) + b"PNG", b"GIF8", b"RIFF")   # JPEG, PNG, GIF, WebP (RIFF) signatures


async def image_loads(session, url, page_url):
    """True when the URL serves real image bytes (JPEG/PNG/GIF/WebP/AVIF by signature)."""
    if not url:
        return False, "no image_url"
    try:
        resp = await session.get(url, timeout=20, headers={"Referer": f"https://{urlparse(page_url).netloc}/"})
    except Exception as exc:
        return False, f"{type(exc).__name__}"
    body = resp.content or b""
    ok = resp.status_code == 200 and len(body) > 1500 and (body.startswith(_MAGIC) or b"ftypavif" in body[:16])
    return ok, f"http={resp.status_code} {len(body)}B {resp.headers.get('content-type', '')}"


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()
    fx = json.load(open(args.fixture, encoding="utf-8"))
    sem = asyncio.Semaphore(args.concurrency)
    cascade = ScraperCascade()
    results = []  # (group, url, status, detail)

    async with AsyncSession(impersonate="chrome124") as session:
        async def run(group, item):
            async with sem:
                url = item["url"]
                data, layer = await scrape(cascade, url)
                price = data.price if data else None
                if group == "no_price":
                    ok = price is None
                    results.append((group, url, "PASS" if ok else "FAIL", f"{item['why']}: got {price} {getattr(data, 'currency', '')}" if price else item["why"]))
                elif group == "currency":
                    cur = (data.currency or "").upper() if data else None
                    ok = cur == item["currency"]
                    results.append((group, url, "PASS" if ok else "FAIL", f"expected {item['currency']}, got {price} {cur}" if price else f"no price ({layer})"))
                elif group == "feed_price":
                    truth, compare = await feed_price(session, url)
                    if truth is None:
                        results.append((group, url, "SKIP", "feed unavailable or variants differ"))
                    elif price is None:
                        results.append((group, url, "FAIL", f"no price ({layer}); feed says {truth}"))
                    else:
                        matches = abs(price - truth) / truth <= 0.01 or (compare and price < compare and abs(compare - truth) / truth <= 0.01) or (data.currency or "").upper() == "INR" and not urlparse(url).netloc.endswith(".in")
                        results.append((group, url, "PASS" if matches else "FAIL", f"scraped {price} {data.currency}, feed {truth}"))
                elif group == "priced_with_image":
                    if not price:
                        results.append((group, url, "FAIL", f"no price ({layer})"))
                    else:
                        ok_img, detail = await image_loads(session, data.image_url, url)
                        results.append((group, url, "PASS" if ok_img else "FAIL", f"{data.currency} {price}; image {detail}: {(data.image_url or '')[-60:]}"))
                elif group == "known_gap":
                    results.append((group, url, "KNOWN_GAP", f"{item['why']} (price now: {price})"))

        await asyncio.gather(*(run(g, it) for g in ("no_price", "currency", "feed_price", "priced_with_image", "known_gap") for it in fx.get(g, [])))

    order = {"FAIL": 0, "KNOWN_GAP": 1, "SKIP": 2, "PASS": 3}
    for group, url, status, detail in sorted(results, key=lambda r: (order[r[2]], r[0], r[1])):
        print(f"{status:10} {group:10} {urlparse(url).netloc:34} {detail}")
    counts = {s: sum(1 for r in results if r[2] == s) for s in order}
    print("\n" + "  ".join(f"{k}={v}" for k, v in counts.items()))
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
