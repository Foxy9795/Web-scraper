import asyncio
import os
import sys
import re
import json
import urllib.parse
from typing import Optional, Dict, Any, List
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import sqlite3
from app.services.store_registry import CANONICAL_STORES
from app.scraper.base_parser import parse_numeric_price
from app.services.image_resolver import upgrade_cdn_image_url
from scripts.audit_all_850_stores import (
    CURATED_REAL_PDPS,
    EDGE_WIN_HEADERS,
    SAFARI_IOS_HEADERS,
    CHROME_WIN_HEADERS,
    CHROME_ANDROID_HEADERS,
    LOCALE_ACCEPT_LANGUAGES,
    infer_country,
)

PROFILES = [
    ("edge101", EDGE_WIN_HEADERS),
    ("safari18_0", SAFARI_IOS_HEADERS),
    ("chrome124", CHROME_WIN_HEADERS),
]

def make_headers(base_h, domain):
    cc = infer_country(domain)
    h = dict(base_h)
    h["accept-language"] = LOCALE_ACCEPT_LANGUAGES.get(cc, "en-US,en;q=0.9")
    h["referer"] = "https://www.google.com/"
    return h

async def resolve_store_product(domain: str, session: AsyncSession):
    clean_d = domain.lower().split("/")[0].replace("www.", "").strip()

    # 1. Curated Tier 1
    if clean_d in CURATED_REAL_PDPS or domain in CURATED_REAL_PDPS:
        purl = CURATED_REAL_PDPS.get(clean_d) or CURATED_REAL_PDPS.get(domain)
        pdata = await extract_pdp_data(purl, clean_d, session)
        if pdata:
            return pdata

    # 2. Shopify API
    for prefix in [f"https://{clean_d}", f"https://www.{clean_d}"]:
        try:
            r = await session.get(f"{prefix}/products.json?limit=5", headers=make_headers(CHROME_WIN_HEADERS, clean_d), timeout=4)
            if r.status_code == 200 and "products" in r.text:
                prods = r.json().get("products", [])
                for p in prods:
                    variants = p.get("variants", [])
                    valid_v = [v for v in variants if float(v.get("price", 0) or 0) > 0]
                    if valid_v and p.get("handle") and p.get("title"):
                        v = valid_v[0]
                        imgs = [im.get("src") for im in p.get("images", []) if im.get("src")]
                        return {
                            "title": p["title"].strip(),
                            "price": float(v["price"]),
                            "original_price": float(v.get("compare_at_price") or v["price"]),
                            "currency": "USD" if not clean_d.endswith(".in") else "INR",
                            "url": f"{prefix}/products/{p['handle']}",
                            "image_url": upgrade_cdn_image_url(imgs[0]) if imgs else None,
                            "layer": "SHOPIFY_API"
                        }
        except Exception:
            pass

    # 3. WooCommerce API
    for prefix in [f"https://{clean_d}", f"https://www.{clean_d}"]:
        try:
            r = await session.get(f"{prefix}/wp-json/wc/store/v1/products?per_page=3", headers=make_headers(CHROME_WIN_HEADERS, clean_d), timeout=4)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 0:
                    for p in data:
                        if p.get("permalink") and p.get("name"):
                            pr_raw = p.get("prices", {}).get("price", "0")
                            pr = float(pr_raw) / 100.0 if float(pr_raw) > 1000 else float(pr_raw)
                            if pr > 0:
                                imgs = [im.get("src") for im in p.get("images", []) if im.get("src")]
                                return {
                                    "title": p["name"].strip(),
                                    "price": pr,
                                    "original_price": pr,
                                    "currency": p.get("prices", {}).get("currency_code", "USD"),
                                    "url": p["permalink"],
                                    "image_url": upgrade_cdn_image_url(imgs[0]) if imgs else None,
                                    "layer": "WOOCOMMERCE_API"
                                }
        except Exception:
            pass

    # 4. Sitemaps
    candidates = []
    for sm in ["/sitemap_products_1.xml", "/product-sitemap.xml", "/sitemap-products.xml", "/sitemap.xml"]:
        for prefix in [f"https://www.{clean_d}", f"https://{clean_d}"]:
            try:
                r = await session.get(f"{prefix}{sm}", headers=make_headers(EDGE_WIN_HEADERS, clean_d), timeout=4)
                if r.status_code == 200 and "<loc>" in r.text:
                    locs = re.findall(r"<loc>(https?://[^<]+)</loc>", r.text)
                    prod_locs = [
                        l for l in locs
                        if not l.endswith(".xml") and any(k in l.lower() for k in ["/product/", "/products/", "/p/", "/item/", "/ip/", "/itm/"])
                    ]
                    if not prod_locs:
                        sub_xmls = [l for l in locs if "product" in l.lower() and l.endswith(".xml")]
                        if sub_xmls:
                            r_sub = await session.get(sub_xmls[0], headers=make_headers(EDGE_WIN_HEADERS, clean_d), timeout=4)
                            if r_sub.status_code == 200:
                                prod_locs = [l for l in re.findall(r"<loc>(https?://[^<]+)</loc>", r_sub.text) if not l.endswith(".xml")]
                    if prod_locs:
                        candidates.extend(prod_locs[:5])
                if candidates:
                    break
            except Exception:
                pass
        if candidates:
            break

    # 5. Atom feed
    if not candidates:
        for prefix in [f"https://{clean_d}", f"https://www.{clean_d}"]:
            try:
                r = await session.get(f"{prefix}/collections/all.atom", headers=make_headers(EDGE_WIN_HEADERS, clean_d), timeout=4)
                if r.status_code == 200 and "<entry>" in r.text:
                    soup = BeautifulSoup(r.text, "xml")
                    for entry in soup.find_all("entry")[:3]:
                        l_el = entry.find("link", href=True)
                        if l_el:
                            candidates.append(l_el["href"])
                if candidates:
                    break
            except Exception:
                pass

    # 6. Homepage & navigation links
    if not candidates:
        for prefix in [f"https://www.{clean_d}", f"https://{clean_d}"]:
            for sub in ["/us/en", "/en-us", "/en", ""]:
                try:
                    r = await session.get(f"{prefix}{sub}", headers=make_headers(EDGE_WIN_HEADERS, clean_d), timeout=5, allow_redirects=True)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for a in soup.select("a[href]"):
                            href = a.get("href", "").strip()
                            full = urllib.parse.urljoin(f"{prefix}{sub}", href)
                            if clean_d in full and any(k in full.lower() for k in ["/p/", "/product/", "/products/", "/item/", "/itm/", "/ip/"]):
                                if not any(skip in full.lower() for skip in ["/search", "/cart", "/login", "/account", "/category", "/collections"]):
                                    candidates.append(full)
                    if candidates:
                        break
                except Exception:
                    pass
            if candidates:
                break

    # Extract from candidates
    for purl in candidates[:4]:
        pdata = await extract_pdp_data(purl, clean_d, session)
        if pdata:
            return pdata

    return None


async def extract_pdp_data(url: str, domain: str, session: AsyncSession) -> Optional[Dict[str, Any]]:
    for prof_name, base_h in PROFILES:
        try:
            headers = make_headers(base_h, domain)
            r = await session.get(url, headers=headers, timeout=6, allow_redirects=True)
            if r.status_code == 200 and r.text and len(r.text) > 500:
                soup = BeautifulSoup(r.text, "lxml")

                # Title
                title = None
                t_el = soup.find("h1") or soup.find("meta", property="og:title")
                if t_el:
                    title = t_el.get("content") if t_el.name == "meta" else t_el.get_text(strip=True)
                if not title:
                    title_tag = soup.find("title")
                    if title_tag:
                        title = title_tag.get_text(strip=True).split("|")[0].split("-")[0].strip()

                if not title or len(title) < 3 or any(w in title.lower() for w in ["access denied", "robot check", "just a moment", "security measure", "blocked"]):
                    continue

                # Image
                img_url = None
                og_img = soup.find("meta", property="og:image") or soup.find("meta", property="twitter:image")
                if og_img and og_img.get("content"):
                    img_url = og_img["content"]
                if not img_url:
                    for img in soup.find_all("img"):
                        src = img.get("src") or img.get("data-src") or ""
                        if any(k in src.lower() for k in ["product", "media", "image", "assets", "kohlsimg", "scene7", "upload", "cdn"]) and not any(k in src.lower() for k in ["logo", "icon", "banner", "svg", "pixel", "blank"]):
                            img_url = src
                            break

                # Price
                price = None
                # Check JSON-LD
                for sc in soup.find_all("script", type="application/ld+json"):
                    try:
                        j = json.loads(sc.string or sc.text or "{}")
                        items = j if isinstance(j, list) else [j]
                        for it in items:
                            if isinstance(it, dict) and it.get("@type") in ("Product", "IndividualProduct", "ProductGroup"):
                                offers = it.get("offers", {})
                                if isinstance(offers, list):
                                    offers = offers[0] if offers else {}
                                raw_p = offers.get("price") or offers.get("lowPrice") if isinstance(offers, dict) else None
                                if raw_p:
                                    p_val = parse_numeric_price(str(raw_p))
                                    if p_val and 0 < p_val < 100000:
                                        price = p_val
                                        break
                    except Exception:
                        pass
                    if price:
                        break

                # Check regex in scripts
                if not price:
                    for sc in soup.find_all("script"):
                        txt = sc.string or ""
                        if '"price"' in txt or '"priceCurrency"' in txt:
                            m = re.findall(r'"price"\s*:\s*["\']?([0-9]+\.[0-9]{2})["\']?', txt)
                            if m:
                                p_val = float(m[0])
                                if 0 < p_val < 100000:
                                    price = p_val
                                    break

                # Check regex currency in text
                if not price:
                    matches = re.findall(r"(?:USD|INR|EUR|GBP|\$|₹|£|€)\s*([0-9,]+\.[0-9]{2})", r.text)
                    valid_matches = [parse_numeric_price(m) for m in matches if parse_numeric_price(m) and 0.5 < parse_numeric_price(m) < 100000]
                    if valid_matches:
                        price = valid_matches[0]

                if title and price and price > 0:
                    return {
                        "title": title[:100],
                        "price": price,
                        "original_price": price,
                        "currency": "USD" if not domain.endswith(".in") else "INR",
                        "url": url,
                        "image_url": upgrade_cdn_image_url(img_url) if img_url else None,
                        "layer": f"RESOLVER_{prof_name.upper()}"
                    }
        except Exception:
            pass

    return None

async def main():
    test_stores = CANONICAL_STORES[100:150]
    sem = asyncio.Semaphore(15)
    async def worker(s):
        domain = s["domain"]
        async with sem:
            async with AsyncSession(impersonate="edge101", verify=False) as session:
                res = await resolve_store_product(domain, session)
                return (domain, res)

    tasks = [worker(s) for s in test_stores]
    results = await asyncio.gather(*tasks)
    found = [r for r in results if r[1] is not None]
    print(f"Discovered in batch of 50 stores: {len(found)} / {len(test_stores)} ({len(found)/len(test_stores)*100:.1f}%)")
    for r in found[:10]:
        print(f"  {r[0]:25} -> {r[1]['title'][:30]} | ${r[1]['price']} | {r[1]['layer']}")

if __name__ == "__main__":
    asyncio.run(main())
