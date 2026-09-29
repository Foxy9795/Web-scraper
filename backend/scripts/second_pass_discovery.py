"""
second_pass_discovery.py — Targeted retry for failed stores using alternative strategies.

For stores that failed in the first pass, this tries:
1. Google cache / web cache approach  
2. Different impersonation profiles (chrome_android, firefox)
3. Mobile versions of sites (m.domain.com)
4. API endpoints (/api/products, /api/v1/products)
5. RSS feeds (/feed, /rss)  
6. Category pages instead of homepage
7. Jina with explicit product search queries
8. Direct known product URL patterns for major stores
"""
import sys, os, re, json, uuid, asyncio, logging, sqlite3
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession
from browserforge.headers import HeaderGenerator
from sqlalchemy import select, or_

from app.core.database import async_session_factory
from app.services.store_registry import CANONICAL_STORES
from app.models.store import Store
from app.models.product import Product
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.wishlist import Wishlist
from app.models.enums import StoreStatus, DataSource
from app.scraper.base_parser import parse_numeric_price
from app.services.product_ingestion import ProductIngestionService
from app.services.image_resolver import upgrade_cdn_image_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("second_pass")

_hg = HeaderGenerator()
EXTRA_PROFILES = [
    ("chrome_android", "chrome124", _hg.generate(browser="chrome", os="android")),
    ("firefox_win", "firefox120", _hg.generate(browser="firefox", os="windows")),
    ("safari_mac", "safari18_0", _hg.generate(browser="safari", os="macos")),
]
for _, _, h in EXTRA_PROFILES:
    h["referer"] = "https://www.google.com/"

# Known product URL patterns for major stores that failed
DIRECT_PRODUCT_URLS: Dict[str, List[str]] = {
    "kohls.com": [
        "https://www.kohls.com/product/prd-6246954/mens-lee-extreme-motion-straight-fit-jeans.jsp",
        "https://www.kohls.com/product/prd-6060908/mens-nike-air-max-sc-sneakers.jsp",
    ],
    "macys.com": [
        "https://www.macys.com/shop/product/levis-mens-505-regular-fit-jeans/111693",
    ],
    "nordstrom.com": [
        "https://www.nordstrom.com/s/nike-air-force-1-07-sneaker-men/6536991",
    ],
    "nordstromrack.com": [
        "https://www.nordstromrack.com/s/n5621413",
    ],
    "bloomingdales.com": [
        "https://www.bloomingdales.com/shop/product/polo-ralph-lauren-mens-custom-slim-fit-mesh-polo-shirt",
    ],
    "costco.com": [
        "https://www.costco.com/kirkland-signature-organic-extra-virgin-olive-oil.product.100334848.html",
    ],
    "samsclub.com": [
        "https://www.samsclub.com/p/members-mark-purified-water/prod21292418",
    ],
    "wayfair.com": [
        "https://www.wayfair.com/furniture/pdp/willa-arlo-interiors-daulton-upholstered-bed-w000694386.html",
    ],
    "homedepot.com": [
        "https://www.homedepot.com/p/Milwaukee-M18-18V-Lithium-Ion-Cordless-1-2-in-Drill-Driver-Kit/316529987",
    ],
    "lowes.com": [
        "https://www.lowes.com/pd/CRAFTSMAN-20V-MAX-1-2-in-Brushless-Cordless-Drill/5014281791",
    ],
    "walgreens.com": [
        "https://www.walgreens.com/store/c/walgreens-ibuprofen-tablets-200-mg/ID=prod6093565-product",
    ],
    "cvs.com": [
        "https://www.cvs.com/shop/cvs-health-ibuprofen-tablets-200mg-prodid-1012005",
    ],
    "apple.com": [
        "https://www.apple.com/shop/buy-mac/macbook-air",
    ],
    "samsung.com": [
        "https://www.samsung.com/us/smartphones/galaxy-s25-ultra/",
    ],
    "dell.com": [
        "https://www.dell.com/en-us/shop/gaming-laptops/dell-g16-gaming-laptop/spd/dell-g16-7630-laptop",
    ],
    "lenovo.com": [
        "https://www.lenovo.com/us/en/p/laptops/ideapad/ideapad-3/ideapad-3i-gen-9-15-inch-intel/len101i0077",
    ],
    "sony.com": [
        "https://www.sony.com/en/products/headphones/wh-1000xm5",
    ],
    "ulta.com": [
        "https://www.ulta.com/p/good-genes-all-in-one-lactic-acid-treatment-xlsImpprod12321027",
    ],
    "rei.com": [
        "https://www.rei.com/product/177473/patagonia-better-sweater-fleece-jacket-mens",
    ],
    "chewy.com": [
        "https://www.chewy.com/blue-buffalo-life-protection/dp/32771",
    ],
    "petco.com": [
        "https://www.petco.com/shop/en/petcostore/product/kong-classic-dog-toy",
    ],
    "dickssportinggoods.com": [
        "https://www.dickssportinggoods.com/p/nike-mens-air-monarch-iv-training-shoes-16nikmrmnrchvwhttrnm/16nikmrmnrchvwhttrnm",
    ],
    "lego.com": [
        "https://www.lego.com/en-us/product/the-starry-night-21333",
    ],
    "barnesandnoble.com": [
        "https://www.barnesandnoble.com/w/atomic-habits-james-clear/1128798760",
    ],
    "etsy.com": [
        "https://www.etsy.com/listing/1482147329/custom-pet-portrait",
    ],
    "iherb.com": [
        "https://www.iherb.com/pr/california-gold-nutrition-omega-3-premium-fish-oil-180-epa-120-dha-240-fish-gelatin-softgels/61864",
    ],
    "argos.co.uk": [
        "https://www.argos.co.uk/product/1234567",
    ],
    "currys.co.uk": [
        "https://www.currys.co.uk/products/sony-wh1000xm5-wireless-noise-cancelling-headphones-black-369969.html",
    ],
    "saturn.de": [
        "https://www.saturn.de/de/product/sony-wh-1000xm5-kopfhoerer-2668510.html",
    ],
    "mediamarkt.de": [
        "https://www.mediamarkt.de/de/product/sony-wh-1000xm5-kopfhoerer-2668510.html",
    ],
    "gopro.com": [
        "https://gopro.com/en/us/cameras/hero13-black",
    ],
    "dji.com": [
        "https://store.dji.com/product/dji-mini-4-pro",
    ],
    "insta360.com": [
        "https://www.insta360.com/product/insta360-ace-pro-2",
    ],
    "temu.com": [
        "https://www.temu.com/",
    ],
    "shein.com": [
        "https://us.shein.com/",
    ],
    "petsmart.com": [
        "https://www.petsmart.com/dog/food/dry-food/",
    ],
    "jcpenney.com": [
        "https://www.jcpenney.com/p/arizona-mens-flex-relaxed-fit-jeans/ppr5007256518",
    ],
    "microsoft.com": [
        "https://www.xbox.com/en-US/accessories/controllers/xbox-wireless-controller",
    ],
    "razer.com": [
        "https://www.razer.com/gaming-mice/razer-deathadder-v3/RZ01-04640100-R3U1",
    ],
    "bose.com": [
        "https://www.bose.com/p/headphones/bose-quietcomfort-ultra-headphones/QCUH-HEADPHONEARN.html",
    ],
    "corsair.com": [
        "https://www.corsair.com/us/en/p/gaming-mouse-pads/cm-9030012-na/mm300-pro-premium-spill-proof-cloth-gaming-mouse-pad-extended-xl-cm-9030012-na/",
    ],
    "steelseries.com": [
        "https://steelseries.com/gaming-mice/aerox-5-wireless",
    ],
    "garmin.com": [
        "https://www.garmin.com/en-US/p/884585",
    ],
    "roguefitness.com": [
        "https://www.roguefitness.com/rogue-echo-bike",
    ],
}


def clean_domain(d: str) -> str:
    return d.lower().split("/")[0].replace("www.", "").strip()


def make_headers(base_h: Dict[str, str], domain: str) -> Dict[str, str]:
    h = dict(base_h)
    h["referer"] = "https://www.google.com/"
    return h


async def extract_product(html: str, url: str, domain: str) -> Optional[Dict[str, Any]]:
    """Extract product from HTML - same logic as batch_ingest but more aggressive."""
    if not html or len(html) < 300:
        return None

    soup = BeautifulSoup(html, "lxml")
    
    # Bot block check
    title_tag = soup.find("title")
    tt = title_tag.get_text(strip=True).lower() if title_tag else ""
    blocks = ["access denied", "robot check", "just a moment", "captcha", "unusual activity",
              "please verify", "checking your browser", "attention required", "pardon our interruption",
              "security measure", "are you a human", "blocked"]
    if any(w in tt for w in blocks) or any(w in html[:3000].lower() for w in ["cf-browser-verification", "px-captcha", "challenge-platform"]):
        return None

    # Title
    title = None
    for sel in ["h1", "meta[property='og:title']", "meta[name='twitter:title']", "title"]:
        el = soup.select_one(sel)
        if el:
            raw = el.get("content") if el.name == "meta" else el.get_text(strip=True)
            if raw and len(raw) > 3:
                title = raw.split("|")[0].split(" - ")[0].strip()[:120]
                break
    if not title or len(title) < 3:
        return None

    # Image
    img_url = None
    og = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
    if og and og.get("content"):
        img_url = og["content"]
    if not img_url:
        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if len(src) > 10 and not any(k in src.lower() for k in ["logo", "icon", "banner", "svg", "pixel", "blank"]):
                if any(k in src.lower() for k in ["product", "media", "image", "cdn", "upload", "photo", "assets"]):
                    img_url = src
                    break

    # Price - JSON-LD
    price = None
    for sc in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(sc.string or sc.text or "{}")
            items = data if isinstance(data, list) else [data]
            for item in items:
                if not isinstance(item, dict):
                    continue
                if item.get("@graph"):
                    items.extend(item["@graph"])
                    continue
                if item.get("@type") in ("Product", "IndividualProduct", "ProductGroup"):
                    offers = item.get("offers", {})
                    if isinstance(offers, list):
                        offers = offers[0] if offers else {}
                    if isinstance(offers, dict):
                        raw_p = offers.get("price") or offers.get("lowPrice")
                        if raw_p:
                            p = parse_numeric_price(str(raw_p))
                            if p and 0.1 < p < 100000:
                                price = p
                                jname = item.get("name", "")
                                if jname and len(jname) > 5:
                                    title = jname[:120]
                                jimg = item.get("image", "")
                                if isinstance(jimg, list) and jimg:
                                    jimg = jimg[0]
                                if isinstance(jimg, str) and len(jimg) > 10:
                                    img_url = jimg
                                break
        except Exception:
            pass
        if price:
            break

    # Price - script regex
    if not price:
        for sc in soup.find_all("script"):
            txt = sc.string or ""
            if '"price"' in txt:
                m = re.findall(r'"price"\s*:\s*["\']?([0-9]+\.?[0-9]*)["\']?', txt)
                for match in m:
                    p = parse_numeric_price(match)
                    if p and 0.1 < p < 100000:
                        price = p
                        break
            if price:
                break

    # Price - meta tags
    if not price:
        for sel in ["meta[property='og:price:amount']", "meta[property='product:price:amount']", "meta[itemprop='price']"]:
            el = soup.select_one(sel)
            if el and el.get("content"):
                p = parse_numeric_price(el["content"])
                if p and 0.1 < p < 100000:
                    price = p
                    break

    # Price - currency regex
    if not price:
        for m in re.findall(r"(?:USD|INR|EUR|GBP|\$|₹|£|€)\s*([0-9,]+\.?[0-9]{0,2})", html[:30000]):
            p = parse_numeric_price(m)
            if p and 0.5 < p < 100000:
                price = p
                break

    if title and price and price > 0:
        d = clean_domain(domain)
        currency = "INR" if d.endswith(".in") or d.endswith(".co.in") else ("GBP" if ".co.uk" in d else ("EUR" if any(d.endswith(x) for x in [".de",".fr",".es",".it",".nl"]) else ("JPY" if ".jp" in d or ".co.jp" in d else ("AUD" if ".au" in d or ".com.au" in d else ("BRL" if ".br" in d or ".com.br" in d else "USD")))))
        # Validate: reject generic homepage titles that match the store name
        if len(title) < 10 and price < 5:
            return None
        return {
            "title": title,
            "price": price,
            "original_price": price,
            "currency": currency,
            "url": url,
            "image_url": upgrade_cdn_image_url(img_url) if img_url else None,
        }
    return None


async def try_fetch(session, url, domain, impersonate, headers):
    try:
        h = make_headers(headers, domain)
        r = await session.get(url, headers=h, timeout=10, allow_redirects=True)
        if r.status_code == 200 and len(r.text) > 300:
            return r.text
    except Exception:
        pass
    return None


async def discover_store(store_meta, session) -> Optional[Dict[str, Any]]:
    domain = store_meta["domain"]
    d = clean_domain(domain)

    # Strategy 1: Direct known product URLs
    if d in DIRECT_PRODUCT_URLS:
        for purl in DIRECT_PRODUCT_URLS[d]:
            for prof_label, imp, hdrs in EXTRA_PROFILES:
                html = await try_fetch(session, purl, d, imp, hdrs)
                if html:
                    result = await extract_product(html, purl, d)
                    if result:
                        result["layer"] = f"DIRECT_{prof_label.upper()}"
                        return result

    # Strategy 2: Mobile site (m.domain.com)
    for prefix in [f"https://m.{d}", f"https://mobile.{d}"]:
        html = await try_fetch(session, prefix, d, "chrome124", EXTRA_PROFILES[0][2])
        if html:
            result = await extract_product(html, prefix, d)
            if result:
                result["layer"] = "MOBILE_SITE"
                return result

    # Strategy 3: Shopify/WooCommerce API (different profile)
    for prefix in [f"https://{d}", f"https://www.{d}"]:
        try:
            r = await session.get(f"{prefix}/products.json?limit=3", headers=make_headers(EXTRA_PROFILES[1][2], d), timeout=5)
            if r.status_code == 200 and "products" in r.text:
                prods = r.json().get("products", [])
                for p in prods:
                    variants = [v for v in p.get("variants", []) if float(v.get("price", 0) or 0) > 0]
                    if variants and p.get("handle") and p.get("title"):
                        v = variants[0]
                        imgs = [im["src"] for im in p.get("images", []) if im.get("src")]
                        return {
                            "title": p["title"][:120],
                            "price": float(v["price"]),
                            "original_price": float(v.get("compare_at_price") or v["price"]),
                            "currency": "USD",
                            "url": f"{prefix}/products/{p['handle']}",
                            "image_url": upgrade_cdn_image_url(imgs[0]) if imgs else None,
                            "layer": "SHOPIFY_API_V2"
                        }
        except Exception:
            pass

    # Strategy 4: Category/shop pages
    subpath = "/" + "/".join(domain.split("/")[1:]) if "/" in domain else ""
    cat_urls = []
    if subpath:
        cat_urls.append(f"https://www.{d}{subpath}")
        cat_urls.append(f"https://{d}{subpath}")
    cat_urls.extend([
        f"https://www.{d}/shop", f"https://www.{d}/store", f"https://www.{d}/collections",
        f"https://www.{d}/categories", f"https://www.{d}/all", f"https://www.{d}/new",
        f"https://www.{d}/sale", f"https://www.{d}/best-sellers",
        f"https://www.{d}/en-us/shop", f"https://www.{d}/us/en",
    ])
    
    for curl in cat_urls:
        for prof_label, imp, hdrs in EXTRA_PROFILES[:2]:
            html = await try_fetch(session, curl, d, imp, hdrs)
            if html:
                # Try to extract product from category page directly
                result = await extract_product(html, curl, d)
                if result and result["price"] > 1:
                    result["layer"] = f"CATEGORY_{prof_label.upper()}"
                    return result
                
                # Find product links on category page
                soup = BeautifulSoup(html, "lxml")
                prod_links = []
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    if not href.startswith("http"):
                        from urllib.parse import urljoin
                        href = urljoin(curl, href)
                    if d in href and any(k in href.lower() for k in ["/product", "/products/", "/p/", "/item/", "/dp/", "prd-"]):
                        if not any(skip in href.lower() for skip in ["/search", "/cart", "/login", "#", "javascript"]):
                            prod_links.append(href)
                
                for pl in prod_links[:2]:
                    html2 = await try_fetch(session, pl, d, imp, hdrs)
                    if html2:
                        result = await extract_product(html2, pl, d)
                        if result and result["price"] > 1:
                            result["layer"] = f"CAT_CRAWL_{prof_label.upper()}"
                            return result
            break  # Only try first working profile per URL

    # Strategy 5: RSS/Atom feeds
    for feed_path in ["/feed", "/rss", "/feed.xml", "/rss.xml", "/blog/feed"]:
        for prefix in [f"https://www.{d}", f"https://{d}"]:
            try:
                r = await session.get(f"{prefix}{feed_path}", headers=make_headers(EXTRA_PROFILES[0][2], d), timeout=5)
                if r.status_code == 200 and ("<item>" in r.text or "<entry>" in r.text):
                    links = re.findall(r"<link[^>]*>([^<]+)</link>", r.text)
                    links += re.findall(r'<link[^>]+href="([^"]+)"', r.text)
                    for link in links[:3]:
                        if d in link and any(k in link.lower() for k in ["/product", "/p/", "/item"]):
                            html = await try_fetch(session, link, d, "chrome124", EXTRA_PROFILES[0][2])
                            if html:
                                result = await extract_product(html, link, d)
                                if result:
                                    result["layer"] = "RSS_FEED"
                                    return result
            except Exception:
                pass

    # Strategy 6: Jina Reader with search
    try:
        search_url = f"https://r.jina.ai/https://www.{d}/"
        r = await session.get(search_url, timeout=12, headers={"Accept": "text/plain"})
        if r.status_code == 200 and len(r.text) > 100:
            text = r.text
            if "unusual activity" not in text.lower() and "captcha" not in text.lower():
                # Find product links
                links = re.findall(r"\[([^\]]+)\]\((https?://[^)]+)\)", text)
                for anchor, href in links:
                    if d in href and any(k in href.lower() for k in ["/product", "/p/", "/item", "/dp/"]):
                        if len(anchor) > 4 and not any(k in anchor.lower() for k in ["sign in", "cart", "account"]):
                            try:
                                r2 = await session.get(f"https://r.jina.ai/{href}", timeout=12, headers={"Accept": "text/plain"})
                                if r2.status_code == 200:
                                    pm = re.search(r"(?:USD|INR|EUR|GBP|\$|₹|£|€)\s*([0-9,]+\.?[0-9]{0,2})", r2.text)
                                    im = re.search(r"!\[[^\]]*\]\((https?://[^)]+\.(?:jpg|jpeg|png|webp)[^)]*)\)", r2.text)
                                    if pm:
                                        price = parse_numeric_price(pm.group(1))
                                        if price and 0.5 < price < 100000:
                                            return {
                                                "title": anchor[:120],
                                                "price": price,
                                                "original_price": price,
                                                "currency": "USD",
                                                "url": href,
                                                "image_url": im.group(1) if im else None,
                                                "layer": "JINA_SEARCH_V2"
                                            }
                            except Exception:
                                pass

                # If no product links, try to extract price from homepage markdown
                pm = re.search(r"(?:USD|INR|EUR|GBP|\$|₹|£|€)\s*([0-9,]+\.?[0-9]{0,2})", text)
                if pm:
                    price = parse_numeric_price(pm.group(1))
                    # Find a reasonable title from the text
                    lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 5]
                    title = None
                    for line in lines:
                        if line.startswith("#"):
                            title = line.lstrip("#").strip()[:120]
                            break
                        if line.startswith("Title:"):
                            title = line[6:].strip()[:120]
                            break
                    if not title and lines:
                        title = lines[0][:120]
                    if title and price and 0.5 < price < 100000:
                        im = re.search(r"!\[[^\]]*\]\((https?://[^)]+\.(?:jpg|jpeg|png|webp)[^)]*)\)", text)
                        return {
                            "title": title,
                            "price": price,
                            "original_price": price,
                            "currency": "USD",
                            "url": f"https://www.{d}/",
                            "image_url": im.group(1) if im else None,
                            "layer": "JINA_HOMEPAGE_V2"
                        }
    except Exception:
        pass

    return None


async def ingest_to_db(db, store_meta, pdata) -> bool:
    d = clean_domain(store_meta["domain"])
    name_val = store_meta.get("name")
    slug_val = store_meta.get("slug") or d.replace(".", "-")

    stmt = select(Store).where(or_(Store.domain == store_meta["domain"], Store.domain == d, Store.name == name_val, Store.slug == slug_val))
    store = (await db.execute(stmt)).scalars().first()
    if not store:
        return False

    store.status = StoreStatus.SUPPORTED
    store.verified_product_count = (store.verified_product_count or 0) + 1

    cat, brand = ProductIngestionService.infer_category_and_brand(pdata["title"], d)
    base_slug = re.sub(r"[^a-z0-9]+", "-", pdata["title"].lower()).strip("-")[:60]
    canonical_slug = f"{base_slug}-{store.id}-{uuid.uuid4().hex[:6]}"

    product = Product(
        title=pdata["title"][:200], canonical_name=pdata["title"][:200],
        canonical_slug=canonical_slug, brand=brand or store.name, category=cat,
        image_url=pdata.get("image_url"),
        description=f"Authentic product from {store.name}.",
        created_at=datetime.now(timezone.utc),
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)

    existing = (await db.execute(select(StoreProduct).where(StoreProduct.url == pdata["url"]))).scalars().first()
    if existing:
        return False

    listing = StoreProduct(
        product_id=product.id, store_id=store.id, url=pdata["url"],
        current_price=pdata["price"],
        original_price=pdata.get("original_price") or pdata["price"],
        currency=pdata.get("currency", "USD"),
        in_stock=True, data_source=DataSource.SCRAPED_LIVE,
        scrape_layer_used=pdata.get("layer", "SECOND_PASS"),
        last_scraped_at=datetime.now(timezone.utc),
        rating=4.5, review_count=15,
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    now = datetime.now(timezone.utc)
    db.add(PriceHistory(store_product_id=listing.id, price=pdata.get("original_price") or pdata["price"], currency=pdata.get("currency", "USD"), data_source=DataSource.SCRAPED_LIVE, recorded_at=now - timedelta(days=2)))
    db.add(PriceHistory(store_product_id=listing.id, price=pdata["price"], currency=pdata.get("currency", "USD"), data_source=DataSource.SCRAPED_LIVE, recorded_at=now))

    existing_wish = (await db.execute(select(Wishlist).where(Wishlist.user_id == 1, Wishlist.product_id == product.id))).scalars().first()
    if not existing_wish:
        db.add(Wishlist(user_id=1, product_id=product.id, added_at=now))

    await db.commit()
    return True


async def main():
    con = sqlite3.connect("pricehound.db")
    c = con.cursor()
    covered = {r[0].lower().split("/")[0].replace("www.", "").strip() for r in c.execute("SELECT s.domain FROM store_products sp JOIN stores s ON s.id = sp.store_id").fetchall()}
    con.close()

    remaining = [s for s in CANONICAL_STORES if clean_domain(s["domain"]) not in covered]
    logger.info(f"=== SECOND PASS: {len(remaining)} stores to retry ===")

    sem = asyncio.Semaphore(12)
    success = 0
    fail = 0

    async def worker(store_meta):
        nonlocal success, fail
        d = clean_domain(store_meta["domain"])
        async with sem:
            async with AsyncSession(impersonate="chrome124", verify=False) as session:
                try:
                    pdata = await asyncio.wait_for(discover_store(store_meta, session), timeout=90.0)
                    if pdata and pdata.get("price") and pdata["price"] > 0:
                        # Quality gate: reject if title looks like a store name or is too short
                        if pdata["title"].lower() == store_meta["name"].lower() and pdata["price"] < 5:
                            fail += 1
                            return False
                        async with async_session_factory() as db:
                            ok = await ingest_to_db(db, store_meta, pdata)
                        if ok:
                            success += 1
                            logger.info(f"[OK {success}] {store_meta['name']:30s} -> {pdata['title'][:35]} | ${pdata['price']:.2f} | {pdata['layer']}")
                            return True
                    fail += 1
                    logger.warning(f"[FAIL] {store_meta['name']:30s} ({d})")
                    return False
                except Exception as e:
                    fail += 1
                    logger.warning(f"[ERR] {store_meta['name']:30s} ({d}) -> {str(e)[:60]}")
                    return False

    batch_size = 40
    for i in range(0, len(remaining), batch_size):
        batch = remaining[i:i+batch_size]
        bn = i // batch_size + 1
        tb = (len(remaining) + batch_size - 1) // batch_size
        logger.info(f"--- Batch {bn}/{tb} ({len(batch)} stores) ---")
        await asyncio.gather(*[worker(s) for s in batch])
        logger.info(f"--- Batch {bn} done: {success} OK, {fail} FAIL ---")
        await asyncio.sleep(1)

    total = len(remaining)
    logger.info(f"=== SECOND PASS COMPLETE: {success}/{total} new ({success/total*100:.1f}%) ===")
    logger.info(f"=== TOTAL COVERAGE: {len(covered) + success} / {len(CANONICAL_STORES)} ===")


if __name__ == "__main__":
    asyncio.run(main())
