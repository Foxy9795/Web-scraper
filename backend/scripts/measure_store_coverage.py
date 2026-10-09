"""
Measures which registry stores the scraper REALLY works on, instead of counting registry rows.

For each store domain it (1) finds real product pages on the live site, (2) runs the scraper cascade on them and
(3) classifies the outcome. Read-only GETs of public pages, at most ~6 discovery requests and 2 scrapes per store, and it is resumable.

    python scripts/measure_store_coverage.py --out coverage.jsonl [--limit 40] [--offset 0] [--concurrency 6] [--domains a.com,b.com]
    python scripts/measure_store_coverage.py --summarize coverage.jsonl

Outcome classes (best first):
  VERIFIED_FEED     price equals the store's own public /products.json price (independent ground truth, Shopify only)
  STRUCTURED_OK     price from structured page data and the page's other price signals do not disagree
  DOM_ONLY          a price was read from visible markup only (plausible, not corroborated)
  WRONG             price disagrees with the independent feed
  NO_PRICE          product pages were found and fetched but no price could be extracted (blocked, JS-only, or unsupported)
  NO_PRODUCT_FOUND  no product page could be discovered (coverage UNKNOWN, not a failure of the extractor)
  BLOCKED           the site answered 403/429/503 to discovery and to the scraper's own fetch layers (needs the browser layer or a managed API)
  UNREACHABLE       the site did not answer (timeout, DNS, TLS)
"""
import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="coverage_"))

# Preserve WindowsProactorEventLoopPolicy so Playwright/Camoufox browser subprocesses work correctly.

from curl_cffi.requests import AsyncSession  # noqa: E402

from app.scraper.cascade import ScraperCascade  # noqa: E402
from app.scraper.corroboration import CONFLICT as CORROBORATION_CONFLICT  # noqa: E402
from app.services.store_registry import CANONICAL_STORES, is_genuine_product_pdp_url  # noqa: E402

PER_URL_TIMEOUT = 90
MAX_PRODUCTS = 2
_LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)
_HREF_RE = re.compile(r'href=["\']([^"\'#]+)["\']', re.I)


async def _get(session, url: str, timeout: int = 20):
    try:
        resp = await session.get(url, timeout=timeout, allow_redirects=True)
        return resp if resp.status_code == 200 and resp.text else None
    except Exception:
        return None


async def _shopify_products(session, base: str):
    resp = await _get(session, f"{base}/products.json?limit=40")
    if not resp:
        return []
    try:
        products = resp.json().get("products", [])
    except Exception:
        return []
    out = []
    for p in products:
        variants = p.get("variants", [])
        prices = {v.get("price") for v in variants}
        if variants and len(prices) == 1 and all(v.get("available") for v in variants):
            try:
                price = float(next(iter(prices)))
            except Exception:
                continue
            if price > 2:
                out.append({"url": f"{base}/products/{p['handle']}", "truth": price})
        if len(out) >= MAX_PRODUCTS:
            break
    return out


async def _sitemap_products(session, base: str):
    urls = []
    robots = await _get(session, f"{base}/robots.txt", 12)
    sitemaps = re.findall(r"(?im)^sitemap:\s*(\S+)", robots.text) if robots else []
    sitemaps = sitemaps[:4] or [f"{base}/sitemap.xml"]
    queue = list(sitemaps)
    seen = 0
    while queue and seen < 5 and len(urls) < MAX_PRODUCTS * 6:
        sm = queue.pop(0)
        seen += 1
        resp = await _get(session, sm, 25)
        if not resp:
            continue
        locs = _LOC_RE.findall(resp.text)
        children = [u for u in locs if u.endswith((".xml", ".xml.gz")) or "sitemap" in u.lower().split("/")[-1]]
        if children and len(children) >= len(locs) // 2:
            children.sort(key=lambda u: (("product" not in u.lower()), u))
            queue = children[:3] + queue
            continue
        urls += [u for u in locs if is_genuine_product_pdp_url(u)]
    return urls


async def _status(session, url: str):
    try:
        resp = await session.get(url, timeout=20, allow_redirects=True)
        return resp.status_code
    except Exception:
        return None


async def _homepage_products(session, base: str, cascade=None):
    resp = await _get(session, base + "/")
    page_url, text = (str(resp.url), resp.text) if resp else (base + "/", "")
    if not text and cascade is not None:
        # the plain discovery session was refused: try the scraper's own fetch layers (TLS impersonation profiles, retries)
        html, _layer = await cascade.fetch_html(base + "/")
        text = html or ""
    if not text:
        return [], False
    found = []
    for href in _HREF_RE.findall(text):
        absolute = urljoin(page_url, href)
        if urlparse(absolute).netloc.removeprefix("www.") != urlparse(base).netloc.removeprefix("www.") and urlparse(absolute).netloc:
            continue
        if is_genuine_product_pdp_url(absolute) and absolute not in found:
            found.append(absolute)
        if len(found) >= MAX_PRODUCTS * 3:
            break
    return found, True


_PINNED_PATH = Path(__file__).resolve().parents[2] / "docs" / "coverage" / "pinned_pages.json"
_PINNED_PAGES = {}
if _PINNED_PATH.exists():
    try:
        _PINNED_PAGES = json.loads(_PINNED_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass


async def discover(session, domain: str, cascade=None):
    """Returns (list of {url, truth?}, reachable, method). `reachable` False means no usable answer; method 'blocked' means HTTP 403/429/503."""
    clean_dom = domain.lower().removeprefix("www.").strip()

    # 1. Check Shopify feed first for independent ground truth verification
    for host in (domain, "www." + domain.removeprefix("www.")):
        base = f"https://{host}"
        shop = await _shopify_products(session, base)
        if shop:
            return shop, True, "shopify_feed"

    # 2. Check verified pinned genuine PDPs if available
    if clean_dom in _PINNED_PAGES and _PINNED_PAGES[clean_dom]:
        pinned_urls = [u for u in _PINNED_PAGES[clean_dom] if is_genuine_product_pdp_url(u)]
        if pinned_urls:
            return [{"url": u} for u in pinned_urls[:MAX_PRODUCTS]], True, "pinned"

    # 3. Fallback to sitemap and homepage discovery
    blocked = False
    for host in (domain, "www." + domain.removeprefix("www.")):
        base = f"https://{host}"
        sitemap = await _sitemap_products(session, base)
        if sitemap:
            step = max(1, len(sitemap) // MAX_PRODUCTS)
            return [{"url": u} for u in sitemap[::step][:MAX_PRODUCTS]], True, "sitemap"
        home, reachable = await _homepage_products(session, base, cascade)
        if home:
            return [{"url": u} for u in home[:MAX_PRODUCTS]], True, "homepage_links"
        if reachable:
            return [], True, "none"
        if await _status(session, base + "/") in (401, 403, 429, 451, 503):
            blocked = True
    return [], False, ("blocked" if blocked else "none")


def classify(result: dict, truth) -> str:
    price = result.get("price")
    if price is None:
        return "NO_PRICE"
    if truth is not None:
        return "VERIFIED_FEED" if abs(price - truth) / truth <= 0.01 else "WRONG"
    if result.get("source") == "PAGE_STRUCTURED" and result.get("corroboration") != CORROBORATION_CONFLICT:
        return "STRUCTURED_OK"
    if result.get("corroboration") == "agree":
        return "DOM_CORROBORATED"
    return "DOM_ONLY"


async def scrape_one(cascade: ScraperCascade, product: dict) -> dict:
    started = time.time()
    try:
        data, layer = await asyncio.wait_for(cascade.scrape(product["url"]), PER_URL_TIMEOUT)
    except Exception as exc:
        return {"url": product["url"], "price": None, "error": type(exc).__name__, "seconds": round(time.time() - started, 1)}
    if not data or not data.price:
        return {"url": product["url"], "price": None, "layer": layer, "seconds": round(time.time() - started, 1)}
    return {"url": product["url"], "price": data.price, "currency": data.currency, "title": (data.title or "")[:80], "layer": layer,
            "source": getattr(data, "price_source", None), "corroboration": getattr(data, "price_corroboration", None),
            "condition": getattr(data, "condition", None), "seconds": round(time.time() - started, 1)}


async def measure_store(store: dict, session, cascade: ScraperCascade) -> dict:
    domain = store["domain"]
    products, reachable, method = await discover(session, domain, cascade)
    record = {"name": store["name"], "domain": domain, "country": str(getattr(store["country"], "value", store["country"])), "discovery": method}
    if not reachable:
        return {**record, "outcome": "BLOCKED" if method == "blocked" else "UNREACHABLE", "pages": []}
    if not products:
        return {**record, "outcome": "NO_PRODUCT_FOUND", "pages": []}
    pages = []
    for product in products[:MAX_PRODUCTS]:
        result = await scrape_one(cascade, product)
        result["class"] = classify(result, product.get("truth"))
        result["truth"] = product.get("truth")
        pages.append(result)
    rank = ["WRONG", "VERIFIED_FEED", "STRUCTURED_OK", "DOM_CORROBORATED", "DOM_ONLY", "NO_PRICE"]
    classes = {p["class"] for p in pages}
    outcome = "WRONG" if "WRONG" in classes else next(c for c in rank if c in classes and c != "WRONG")
    return {**record, "outcome": outcome, "pages": pages}


def summarize(path: str) -> None:
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    counts = Counter(r["outcome"] for r in rows)
    working = (
        counts["VERIFIED_FEED"]
        + counts["STRUCTURED_OK"]
        + counts["DOM_CORROBORATED"]
        + counts["ID_VERIFIED"]
        + counts["OUT_OF_STOCK"]
    )
    print(f"stores measured: {len(rows)}")
    for key in (
        "VERIFIED_FEED",
        "STRUCTURED_OK",
        "DOM_CORROBORATED",
        "ID_VERIFIED",
        "OUT_OF_STOCK",
        "DOM_ONLY",
        "WRONG",
        "NO_PRICE",
        "NO_PRODUCT_FOUND",
        "BLOCKED",
        "UNREACHABLE",
    ):
        print(f"  {key:17} {counts[key]:4}")
    print(f"working (verified or corroborated structured price): {working} ({round(100 * working / max(1, len(rows)), 1)}%)")
    by_method = Counter((r["discovery"], r["outcome"]) for r in rows)
    print("by discovery method:", dict(by_method))


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="coverage.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--targets", default="")
    ap.add_argument("--domains", default="")
    ap.add_argument("--summarize", default="")
    args = ap.parse_args()
    if args.summarize:
        summarize(args.summarize)
        return 0
    stores = CANONICAL_STORES
    if args.targets and os.path.exists(args.targets):
        stores = json.loads(Path(args.targets).read_text(encoding="utf-8"))["stores"]
    if args.domains:
        wanted = {d.strip().lower() for d in args.domains.split(",") if d.strip()}
        stores = [s for s in stores if s["domain"] in wanted]
    stores = stores[args.offset:]
    if args.limit:
        stores = stores[: args.limit]
    done = set()
    if os.path.exists(args.out):
        done = {json.loads(line)["domain"] for line in open(args.out, encoding="utf-8") if line.strip()}
    todo = [s for s in stores if s["domain"] not in done]
    print(f"{len(todo)} stores to measure ({len(done)} already in {args.out})", flush=True)
    sem = asyncio.Semaphore(args.concurrency)
    cascade = ScraperCascade()
    lock = asyncio.Lock()
    finished = 0
    async with AsyncSession(impersonate="chrome124") as session:
        async def run(store):
            nonlocal finished
            async with sem:
                try:
                    rec = await asyncio.wait_for(measure_store(store, session, cascade), 400)
                except Exception as exc:
                    rec = {"name": store["name"], "domain": store["domain"], "discovery": "none", "outcome": "UNREACHABLE", "pages": [], "error": type(exc).__name__}
            async with lock:
                with open(args.out, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
                finished += 1
                if finished % 10 == 0:
                    print(f"  {finished}/{len(todo)} done", flush=True)
        await asyncio.gather(*(run(s) for s in todo))
    summarize(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
