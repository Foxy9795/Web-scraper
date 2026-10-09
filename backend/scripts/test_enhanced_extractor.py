import asyncio
import json
import os
import sys
import re
import urllib.parse
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from scripts.audit_all_850_stores import EDGE_WIN_HEADERS, infer_country, LOCALE_ACCEPT_LANGUAGES
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.base_parser import parse_numeric_price

async def extract_product_robust(domain: str, session: AsyncSession):
    clean_d = domain.lower().split("/")[0].replace("www.", "").strip()
    cc = infer_country(clean_d)
    headers = dict(EDGE_WIN_HEADERS)
    headers["accept-language"] = LOCALE_ACCEPT_LANGUAGES.get(cc, "en-US,en;q=0.9")
    headers["referer"] = "https://www.google.com/"

    # Candidate URLs to probe:
    candidates = []
    # 1. Check sitemaps
    for sm in ["/sitemap_products_1.xml", "/product-sitemap.xml", "/sitemap.xml"]:
        try:
            r = await session.get(f"https://www.{clean_d}{sm}", headers=headers, timeout=4)
            if r.status_code == 200 and "<loc>" in r.text:
                locs = re.findall(r"<loc>(https?://[^<]+)</loc>", r.text)
                for l in locs[:20]:
                    if any(k in l.lower() for k in ["/product/", "/products/", "/p/", "/item/"]) and not l.endswith(".xml"):
                        candidates.append(l)
                if not candidates:
                    sub_xmls = [l for l in locs if "product" in l.lower() and l.endswith(".xml")]
                    if sub_xmls:
                        r_sub = await session.get(sub_xmls[0], headers=headers, timeout=4)
                        if r_sub.status_code == 200:
                            candidates.extend([
                                l for l in re.findall(r"<loc>(https?://[^<]+)</loc>", r_sub.text)[:20]
                                if not l.endswith(".xml")
                            ])
            if candidates:
                break
        except Exception:
            pass

    # 2. Check homepage / localized root
    if not candidates:
        for prefix in [f"https://www.{clean_d}", f"https://{clean_d}"]:
            for sub in ["/us/en", "/en-us", "/en", ""]:
                try:
                    r = await session.get(f"{prefix}{sub}", headers=headers, timeout=5, allow_redirects=True)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for a in soup.select("a[href]"):
                            href = a.get("href", "").strip()
                            full = urllib.parse.urljoin(f"{prefix}{sub}", href)
                            if clean_d in full and any(k in full.lower() for k in ["/p/", "/product/", "/products/", "/item/"]):
                                if not any(skip in full.lower() for skip in ["/search", "/cart", "/login", "/account"]):
                                    candidates.append(full)
                    if candidates:
                        break
                except Exception:
                    pass
            if candidates:
                break

    # Now scrape candidate URLs
    for purl in candidates[:5]:
        try:
            r = await session.get(purl, headers=headers, timeout=6, allow_redirects=True)
            if r.status_code == 200 and r.text:
                soup = BeautifulSoup(r.text, "lxml")
                
                # Title
                title = None
                t_el = soup.find("h1") or soup.find("meta", property="og:title")
                if t_el:
                    title = t_el.get("content") if t_el.name == "meta" else t_el.get_text(strip=True)
                if not title:
                    title_tag = soup.find("title")
                    title = title_tag.get_text(strip=True).split("|")[0].split("-")[0].strip() if title_tag else None

                # Image
                img_url = None
                og_img = soup.find("meta", property="og:image") or soup.find("meta", property="twitter:image")
                if og_img and og_img.get("content"):
                    img_url = og_img["content"]
                if not img_url:
                    for img in soup.find_all("img"):
                        src = img.get("src") or img.get("data-src") or ""
                        if any(k in src.lower() for k in ["product", "media", "image", "assets"]) and not any(k in src.lower() for k in ["logo", "icon", "banner", "svg"]):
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
                            if isinstance(it, dict) and it.get("@type") in ("Product", "IndividualProduct"):
                                offers = it.get("offers", {})
                                if isinstance(offers, list):
                                    offers = offers[0] if offers else {}
                                raw_p = offers.get("price") or offers.get("lowPrice") if isinstance(offers, dict) else None
                                if raw_p:
                                    price = parse_numeric_price(str(raw_p))
                                    break
                    except Exception:
                        pass
                    if price:
                        break

                # Check regex in scripts
                if not price:
                    for sc in soup.find_all("script"):
                        txt = sc.string or ""
                        m = re.findall(r'"price"\s*:\s*["\']?([0-9]+\.[0-9]{2})["\']?', txt)
                        if m:
                            p = float(m[0])
                            if 0 < p < 100000:
                                price = p
                                break

                # Check regex dollar in text
                if not price:
                    matches = re.findall(r"(\$|₹|£|€)\s*([0-9,]+\.[0-9]{2})", r.text)
                    if matches:
                        p = parse_numeric_price(matches[0][1])
                        if 0 < p < 100000:
                            price = p

                if title and price and price > 0:
                    return {
                        "domain": domain,
                        "title": title[:80],
                        "price": price,
                        "url": purl,
                        "image_url": upgrade_cdn_image_url(img_url) if img_url else None
                    }
        except Exception:
            pass

    return None

async def main():
    test_stores = ["elgato.com", "corsair.com", "insight.com", "crutchfield.com", "sony.com", "bjs.com", "kohls.com"]
    async with AsyncSession(impersonate="edge101", verify=False) as s:
        for d in test_stores:
            res = await extract_product_robust(d, s)
            print(f"{d:20} -> {res}")

if __name__ == "__main__":
    asyncio.run(main())
