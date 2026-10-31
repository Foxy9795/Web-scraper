"""
Explains WHY each store that did not give a verified price failed, and saves the evidence needed to fix it.

Run it after `measure_store_coverage.py` (read-only GETs of the pages the measurement already tried, at most 2 per store):

    python scripts/diagnose_failures.py --coverage coverage.jsonl --out ../docs/coverage/diagnosis.json --bundle ../docs/coverage/diagnostics.zip [--concurrency 4]

For every store whose outcome is NO_PRICE, NO_PRODUCT_FOUND, DOM_ONLY or UNREACHABLE it fetches the page through the cascade's own fetch layers and records one verdict:

  WALL:<vendor>          a bot wall or challenge page (Akamai, PerimeterX, Cloudflare, DataDome, Imperva, CAPTCHA): not fixable here, the browser extension covers it
  NOT_A_PRODUCT_PAGE     the harness picked a category, search, sale or help page: the discovery step is wrong, not the parser
  JS_SHELL               almost no server-rendered text: the price only exists after JavaScript runs (browser layer or the store's own API)
  PRICE_IN_STATE         the HTML carries a price inside embedded JSON (Next/Nuxt/Redux state) that no extractor took: a parser bug, fixable from the saved HTML
  STRUCTURED_PRESENT     JSON-LD / meta price tags exist but the result was rejected by a trust rule: needs a look at the saved HTML
  PRICE_TEXT_ONLY        price-looking text is visible but nothing structured: a selector is needed
  NO_PRICE_SIGNALS       nothing price-like in the HTML at all
  FETCH_FAILED           the page could not be fetched

The bundle holds the first 120 KB of each non-wall page so the parsers can be fixed against REAL markup. No price is invented here.
"""
import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("PRICEHOUND_DATA_DIR", tempfile.mkdtemp(prefix="diagnose_"))

from bs4 import BeautifulSoup  # noqa: E402

from app.scraper.cascade import ScraperCascade  # noqa: E402
from app.scraper.cascade_helpers import is_challenge_page  # noqa: E402
from app.scraper.trust import is_listing_url  # noqa: E402

TARGET_OUTCOMES = {"NO_PRICE", "NO_PRODUCT_FOUND", "DOM_ONLY", "UNREACHABLE"}
KEEP_BYTES = 120_000
MAX_BUNDLE_BYTES = 50_000_000
WALL_MARKERS = {
    "AKAMAI": ("akamai", "_abck", "ak_bmsc", "bm-verify", "errors.edgesuite.net"),
    "PERIMETERX": ("perimeterx", "px-captcha", "_pxhd", "px-cloud"),
    "CLOUDFLARE": ("cf-chl", "challenge-platform", "turnstile", "just a moment"),
    "DATADOME": ("datadome", "dd_cookie_test", "geo.captcha-delivery.com", "captcha-delivery"),
    "IMPERVA": ("incapsula", "_incap_", "imperva"),
    "CAPTCHA": ("captcha", "are you a human", "robot check", "verify you are human", "access denied"),
}
PRICE_TOKEN = re.compile(r"(?:₹|Rs\.?|INR|\$|£|€|USD|GBP|EUR)\s?\d[\d,]*(?:\.\d{1,2})?")
STATE_PRICE = re.compile(r'"(?:price|salePrice|sellingPrice|offerPrice|currentPrice|finalPrice|discountedPrice|lowPrice)"\s*:\s*"?\d')


PLATFORM_MARKERS = {
    "shopify": ("cdn.shopify.com", "Shopify.theme", "shopify-section"),
    "woocommerce": ("wp-content/plugins/woocommerce", "woocommerce-", "wc-block"),
    "magento": ("Magento_", "mage/cookies", "data-mage-init", "/static/version"),
    "vtex": ("vtex.render-runtime", "vteximg", "vtexassets", "io.vtex"),
    "bigcommerce": ("cdn11.bigcommerce.com", "bigcommerce.com/s-", "BCData"),
    "salesforce-commerce": ("demandware.static", "/on/demandware.store", "dwanalytics", "dwac_"),
    "shopware": ("shopware", "sw-plugin", "/bundles/storefront"),
    "prestashop": ("prestashop", "/modules/ps_"),
    "sap-hybris": ("hybris", "yCmsContentSlot", "/_ui/responsive"),
    "next.js": ("__NEXT_DATA__", "/_next/static"),
    "nuxt": ("__NUXT__", "/_nuxt/"),
}


def detect_platform(html: str) -> list:
    """Storefront platform(s) the markup names. Tells which platform's own public product API to try next; a hint, never evidence of a price."""
    head = html[:400_000]
    return [name for name, markers in PLATFORM_MARKERS.items() if any(m in head for m in markers)]


def wall_vendor(html: str) -> str:
    low = html[:200_000].lower()
    for vendor, markers in WALL_MARKERS.items():
        if any(m in low for m in markers) and (len(html) < 60_000 or vendor != "CAPTCHA"):
            return vendor
    return "UNKNOWN"


def jsonld_has_price(soup) -> bool:
    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        text = tag.string or tag.get_text() or ""
        if re.search(r'"@type"\s*:\s*"?\[?"?Product', text) and re.search(r'"(?:price|lowPrice)"', text):
            return True
    return False


def features(url: str, html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)
    scripts = len(soup.find_all("script"))
    meta_price = bool(soup.find("meta", attrs={"property": re.compile(r"(product|og):price", re.I)}) or soup.find(attrs={"itemprop": "price"}))
    state = [name for name, pat in (("__NEXT_DATA__", "__NEXT_DATA__"), ("__NUXT__", "__NUXT__"), ("__INITIAL_STATE__", "__INITIAL_STATE__"), ("__PRELOADED_STATE__", "__PRELOADED_STATE__"), ("apolloState", "apolloState")) if pat in html]
    return {
        "bytes": len(html),
        "title": (soup.title.get_text(strip=True) if soup.title else "")[:120],
        "visible_text_chars": len(text),
        "scripts": scripts,
        "jsonld_product_price": jsonld_has_price(soup),
        "meta_price": meta_price,
        "state_blobs": state,
        "state_price_keys": len(STATE_PRICE.findall(html)),
        "price_tokens_in_text": len(PRICE_TOKEN.findall(text)),
        "listing_url": bool(is_listing_url(url)),
        "platforms": detect_platform(html),
    }


def verdict(url: str, html, f: dict) -> str:
    if not html:
        return "FETCH_FAILED"
    if is_challenge_page(html):
        vendor = wall_vendor(html)
        if vendor != "UNKNOWN" or f["visible_text_chars"] >= 400 or f["scripts"] < 5:
            return f"WALL:{vendor}"   # an unidentified, script-heavy, nearly empty page is a JavaScript shell, judged below
    if f["listing_url"]:
        return "NOT_A_PRODUCT_PAGE"
    if f["jsonld_product_price"] or f["meta_price"]:
        return "STRUCTURED_PRESENT"
    if f["state_price_keys"] and f["state_blobs"]:
        return "PRICE_IN_STATE"
    if f["visible_text_chars"] < 400 and f["scripts"] >= 5:
        return "JS_SHELL"
    if f["price_tokens_in_text"]:
        return "PRICE_TEXT_ONLY"
    return "NO_PRICE_SIGNALS"


def saved_html(html_dir: Path, domain: str, url: str):
    """The HTML the cascade itself saw when it failed (written by measure_store_coverage.py), so L4 browser pages are judged as rendered, not as a weaker re-fetch."""
    import hashlib
    from urllib.parse import urlparse
    digest = hashlib.sha1(url.encode()).hexdigest()[:12] + ".html"
    # saved under the PAGE's host (a store's own subdomain such as item.rakuten.co.jp differs from the registry domain)
    candidates = [html_dir / (urlparse(url).netloc.lower().removeprefix("www.") or "unknown") / digest, html_dir / domain.split("/")[0].lower().removeprefix("www.") / digest]
    for path in candidates:
        if path.exists():
            return path.read_text(encoding="utf-8", errors="replace")
    return None


async def diagnose_store(cascade: ScraperCascade, record: dict, sem: asyncio.Semaphore, bundle: dict, html_dir: Path) -> dict:
    domain = record["domain"]
    urls = [p["url"] for p in record.get("pages", []) if p.get("url")][:2] or [f"https://www.{domain}/"]
    pages = []
    async with sem:
        for i, url in enumerate(urls):
            html = saved_html(html_dir, domain, url)
            layer = "SAVED_FROM_SCRAPE" if html else ""
            if not html:   # nothing saved (the scrape produced no page): fetch it once with the cascade's own L1/L2 layers
                try:
                    html, layer = await asyncio.wait_for(cascade.fetch_html(url), 60)
                except Exception as exc:
                    html, layer = None, f"ERROR:{type(exc).__name__}"
            f = features(url, html) if html else {}
            v = verdict(url, html, f)
            pages.append({"url": url, "fetch_layer": layer, "verdict": v, **f})
            if html and not v.startswith("WALL"):
                bundle[f"{domain.replace('/', '_')}/{i}.html"] = html[:KEEP_BYTES]
    verdicts = [p["verdict"] for p in pages]
    return {"domain": domain, "name": record.get("name"), "outcome": record.get("outcome"), "verdict": verdicts[0] if len(set(verdicts)) == 1 else "MIXED:" + ",".join(sorted(set(verdicts))), "pages": pages}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coverage", default="coverage.jsonl")
    ap.add_argument("--out", default="diagnosis.json")
    ap.add_argument("--bundle", default="diagnostics.zip")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    latest = {}
    for line in Path(args.coverage).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            latest[rec["domain"]] = rec
    todo = [r for r in latest.values() if r.get("outcome") in TARGET_OUTCOMES]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(todo)} stores to diagnose (of {len(latest)} measured)")
    html_dir = Path(args.coverage + ".html")
    cascade, sem, bundle = ScraperCascade(), asyncio.Semaphore(max(1, min(args.concurrency, 8))), {}
    results = []
    tasks = [asyncio.create_task(diagnose_store(cascade, r, sem, bundle, html_dir)) for r in todo]
    for n, task in enumerate(asyncio.as_completed(tasks), 1):
        results.append(await task)
        if n % 10 == 0:
            print(f"  {n}/{len(todo)} done")
    platforms = Counter(p for r in results if not r["verdict"].startswith("WALL") for page in r["pages"][:1] for p in page.get("platforms", []))
    counts = Counter(r["verdict"].split(":")[0] if r["verdict"].startswith("WALL") else r["verdict"] for r in results)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"counts": dict(counts), "platforms_of_non_wall_failures": dict(platforms), "stores": sorted(results, key=lambda r: (r["verdict"], r["domain"]))}, indent=1), encoding="utf-8")
    with zipfile.ZipFile(args.bundle, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, html in bundle.items():
            z.writestr(name, html)
            if Path(args.bundle).stat().st_size > MAX_BUNDLE_BYTES:   # GitHub refuses files over 100 MB: stop adding pages well before that
                print(f"bundle reached {MAX_BUNDLE_BYTES // 1_000_000} MB: remaining pages left out")
                break
    print("verdicts:")
    for k, v in counts.most_common():
        print(f"  {k:22s} {v}")
    print("storefront platforms among the non-walled failures:", dict(platforms.most_common()))
    print(f"wrote {args.out} and {args.bundle} ({len(bundle)} pages)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
