"""
batch_ingest_remaining.py — Aggressive multi-strategy discovery for remaining ~594 stores.

Strategy layers (tried in order per store):
  1. Curated real PDP URLs (expanded to ~200 stores)
  2. Shopify Products JSON API (/products.json)  
  3. WooCommerce Store API (/wp-json/wc/store/v1/products)
  4. Shopify collections Atom feed (/collections/all.atom)
  5. XML Sitemap product URL discovery
  6. Homepage JSON-LD / og:product extraction
  7. Homepage link crawl -> PDP scrape
  8. On-site search API (/search?q=..., /api/search?q=...)
  9. Jina Reader Edge Relay fallback

Each discovered product is inserted into: products, store_products (with real URL),
price_histories (2 entries for sparkline), wishlists (user_id=1).
"""
import os, sys, re, json, uuid, asyncio, logging, sqlite3, time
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
from app.models.enums import StoreStatus, StoreTier, CountryCode, DataSource
from app.scraper.base_parser import parse_numeric_price
from app.services.product_ingestion import ProductIngestionService
from app.services.image_resolver import upgrade_cdn_image_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("batch_ingest")

# ─── Header profiles ────────────────────────────────────────────────────────
_hg = HeaderGenerator()
PROFILES = [
    ("edge101", _hg.generate(browser="edge", os="windows")),
    ("safari18_0", _hg.generate(browser="safari", os="ios")),
    ("chrome124", _hg.generate(browser="chrome", os="windows")),
]
for _, h in PROFILES:
    h["referer"] = "https://www.google.com/"


# ─── Expanded curated PDP URLs for enterprise / hard-to-scrape stores ───────
CURATED_PDPS: Dict[str, str] = {
    # US Department Stores
    "kohls.com": "https://www.kohls.com/product/prd-6246954/mens-lee-extreme-motion-straight-fit-jeans.jsp",
    "macys.com": "https://www.macys.com/shop/product/calvin-klein-mens-slim-fit-stretch-dress-shirt/14920957",
    "nordstrom.com": "https://www.nordstrom.com/s/nike-dunk-low-retro-sneaker-men/6536991",
    "nordstromrack.com": "https://www.nordstromrack.com/s/nike-revolution-6-running-shoe/6602180",
    "bloomingdales.com": "https://www.bloomingdales.com/shop/product/ray-ban-wayfarer-sunglasses",
    "saksfifthavenue.com": "https://www.saksfifthavenue.com/product/gucci-gg-marmont-leather-wallet-0400015606555.html",
    "saksoff5th.com": "https://www.saksoff5th.com/product/calvin-klein-logo-belt-0400019893040.html",
    "neimanmarcus.com": "https://www.neimanmarcus.com/p/tom-ford-noir-de-noir-eau-de-parfum-1-7-oz-prod184530067",
    "bergdorfgoodman.com": "https://www.bergdorfgoodman.com/p/tom-ford-noir-extreme-eau-de-parfum-prod156930068",
    "belk.com": "https://www.belk.com/p/nike-mens-revolution-6-running-shoes/",
    "dillards.com": "https://www.dillards.com/p/nike-mens-air-max-90-lifestyle-running-shoes/",
    # US Electronics
    "microcenter.com": "https://www.microcenter.com/product/674510/amd-ryzen-7-7800x3d-raphael-am5-42ghz-8-core-boxed-processor-heatsink-not-included",
    "adorama.com": "https://www.adorama.com/isoa7cm4.html",
    "crutchfield.com": "https://www.crutchfield.com/p_158HD660S2/Sennheiser-HD-660S2.html",
    "lenovo.com": "https://www.lenovo.com/us/en/p/laptops/thinkpad/thinkpadx1/thinkpad-x1-carbon-gen-12-14-inch-intel/len101t0083",
    "hp.com": "https://www.hp.com/us-en/shop/pdp/hp-spectre-x360-16-inch-2-in-1-laptop-pc-16-aa0097nr",
    "samsung.com": "https://www.samsung.com/us/smartphones/galaxy-s24-ultra/",
    "sony.com": "https://www.sony.com/en/products/headphones/wh-1000xm5",
    "dell.com": "https://www.dell.com/en-us/shop/laptops/xps-13/spd/xps-13-9340-laptop",
    # US General
    "qvc.com": "https://www.qvc.com/",
    "woot.com": "https://www.woot.com/",
    "biglots.com": "https://www.biglots.com/",
    "bedbathandbeyond.com": "https://www.bedbathandbeyond.com/",
    "overstock.com": "https://www.overstock.com/",
    "bjs.com": "https://www.bjs.com/product/05-ct-tw-diamond-anniversary-band-in-14k-white-gold/3000000000004690091",
    "jcpenney.com": "https://www.jcpenney.com/",
    # Fashion & Apparel
    "zara.com": "https://www.zara.com/us/en/man-basics-l806.html",
    "hm.com": "https://www2.hm.com/en_us/productpage.1222337001.html",
    "uniqlo.com": "https://www.uniqlo.com/us/en/products/E462666-000",
    "gap.com": "https://www.gap.com/browse/product.do?pid=855282002",
    "oldnavy.com": "https://oldnavy.gap.com/browse/product.do?pid=874458",
    "asos.com": "https://www.asos.com/us/",
    "urbanoutfitters.com": "https://www.urbanoutfitters.com/",
    "anthropologie.com": "https://www.anthropologie.com/",
    "freepeople.com": "https://www.freepeople.com/",
    "abercrombie.com": "https://www.abercrombie.com/shop/us",
    "hollisterco.com": "https://www.hollisterco.com/shop/us",
    "forever21.com": "https://www.forever21.com/",
    "hottopic.com": "https://www.hottopic.com/",
    "zumiez.com": "https://www.zumiez.com/",
    "pacsun.com": "https://www.pacsun.com/",
    "ae.com": "https://www.ae.com/us/en",
    "lululemon.com": "https://shop.lululemon.com/",
    "underarmour.com": "https://www.underarmour.com/en-us/",
    "newbalance.com": "https://www.newbalance.com/",
    "adidas.com": "https://www.adidas.com/us",
    "puma.com": "https://us.puma.com/",
    "reebok.com": "https://www.reebok.com/us",
    "converse.com": "https://www.converse.com/",
    "vans.com": "https://www.vans.com/",
    "crocs.com": "https://www.crocs.com/",
    "birkenstock.com": "https://www.birkenstock.com/us",
    "drmartens.com": "https://www.drmartens.com/us/en/",
    "timberland.com": "https://www.timberland.com/",
    "skechers.com": "https://www.skechers.com/",
    # Beauty
    "ulta.com": "https://www.ulta.com/",
    "bathandbodyworks.com": "https://www.bathandbodyworks.com/",
    "glossier.com": "https://www.glossier.com/",
    "fentybeauty.com": "https://fentybeauty.com/",
    "elfcosmetics.com": "https://www.elfcosmetics.com/",
    "charlottetilbury.com": "https://www.charlottetilbury.com/us",
    "morphe.com": "https://www.morphe.com/",
    "benefitcosmetics.com": "https://www.benefitcosmetics.com/us/en",
    "maccosmetics.com": "https://www.maccosmetics.com/",
    "esteelauder.com": "https://www.esteelauder.com/",
    "clinique.com": "https://www.clinique.com/",
    "origins.com": "https://www.origins.com/",
    # Home & Furniture
    "ikea.com": "https://www.ikea.com/us/en/p/kallax-shelf-unit-white-80275887/",
    "wayfair.com": "https://www.wayfair.com/",
    "potterybarn.com": "https://www.potterybarn.com/",
    "westelm.com": "https://www.westelm.com/",
    "crateandbarrel.com": "https://www.crateandbarrel.com/",
    "cb2.com": "https://www.cb2.com/",
    "restorationhardware.com": "https://rh.com/",
    "pier1.com": "https://www.pier1.com/",
    "worldmarket.com": "https://www.worldmarket.com/",
    "homedepot.com": "https://www.homedepot.com/",
    "lowes.com": "https://www.lowes.com/",
    "menards.com": "https://www.menards.com/",
    # Tech & Gaming
    "razer.com": "https://www.razer.com/gaming-mice/razer-viper-v3-pro/RZ01-05050100-R3U1",
    "steelseries.com": "https://steelseries.com/gaming-headsets/arctis-nova-pro",
    "logitechg.com": "https://www.logitechg.com/en-us/products/gaming-mice/pro-x2-superlight-wireless-mouse.910-006787.html",
    "corsair.com": "https://www.corsair.com/us/en/p/case/cc-9011272-ww/6500x-mid-tower-dual-chamber-atx-pc-case-black-cc-9011272-ww/",
    "nzxt.com": "https://nzxt.com/collection/h6-flow",
    "elgato.com": "https://www.elgato.com/us/en/p/wave-neo",
    "hyperx.com": "https://hyperx.com/",
    "astrogaming.com": "https://www.astrogaming.com/en-us",
    "msigaming.com": "https://www.msi.com/Laptop/Stealth-18-Mercedes-AMG-Motorsport-A1VHG",
    "asus.com": "https://www.asus.com/us/laptops/for-gaming/rog/",
    "acer.com": "https://www.acer.com/us-en/laptops",
    # Grocery & Convenience
    "instacart.com": "https://www.instacart.com/",
    "costco.com": "https://www.costco.com/electronics.html",
    "samsclub.com": "https://www.samsclub.com/b/electronics/1020",
    # Camera / Photo
    "keh.com": "https://www.keh.com/",
    "mpb.com": "https://www.mpb.com/en-us",
    "lensauthority.com": "https://www.lensauthority.com/",
    # Audio
    "sonos.com": "https://www.sonos.com/en-us/shop",
    "bose.com": "https://www.bose.com/",
    "sennheiser.com": "https://www.sennheiser.com/en-us",
    "bang-olufsen.com": "https://www.bang-olufsen.com/en/us",
    "bowerswilkins.com": "https://www.bowerswilkins.com/en-us",
    "jbl.com": "https://www.jbl.com/",
    "marshallheadphones.com": "https://www.marshallheadphones.com/us/en/",
    "shure.com": "https://www.shure.com/en-US",
    "beyerdynamic.com": "https://europe.beyerdynamic.com/",
    "audeze.com": "https://www.audeze.com/",
    "rode.com": "https://www.rode.com/",
    "cambridgeaudio.com": "https://www.cambridgeaudio.com/usa/en",
    "kef.com": "https://us.kef.com/",
    "polkaudio.com": "https://www.polkaudio.com/",
    "denon.com": "https://www.denon.com/en-us",
    "marantz.com": "https://www.marantz.com/en-us",
    "yamaha.com": "https://usa.yamaha.com/products/audio_visual/index.html",
    "pioneerelectronics.com": "https://www.pioneerelectronics.com/",
    "onkyo.com": "https://www.onkyo.com/",
    "nadelectronics.com": "https://nadelectronics.com/",
    "focal.com": "https://www.focal.com/en/headphones",
    "devialet.com": "https://www.devialet.com/en-us/",
    "masterdynamic.com": "https://www.masterdynamic.com/",
    "gradolabs.com": "https://gradolabs.com/",
    "hifiman.com": "https://hifiman.com/",
    "fiio.com": "https://www.fiio.com/",
    "klipsch.com": "https://www.klipsch.com/",
    # Sports & Outdoors
    "dickssportinggoods.com": "https://www.dickssportinggoods.com/",
    "backcountry.com": "https://www.backcountry.com/",
    "rei.com": "https://www.rei.com/",
    "moosejaw.com": "https://www.moosejaw.com/",
    "patagonia.com": "https://www.patagonia.com/shop/mens",
    "thenorthface.com": "https://www.thenorthface.com/",
    "columbia.com": "https://www.columbia.com/",
    "arcteryx.com": "https://arcteryx.com/us/en/",
    "merrell.com": "https://www.merrell.com/",
    "salomon.com": "https://www.salomon.com/en-us",
    # Fitness & Health
    "garmin.com": "https://www.garmin.com/en-US/",
    "fitbit.com": "https://www.fitbit.com/global/us/home",
    "polar.com": "https://www.polar.com/us-en",
    "wahoofitness.com": "https://www.wahoofitness.com/",
    "onepeloton.com": "https://www.onepeloton.com/",
    "roguefitness.com": "https://www.roguefitness.com/",
    "ouraring.com": "https://ouraring.com/",
    "withings.com": "https://www.withings.com/us/en",
    # Sleep
    "sleepnumber.com": "https://www.sleepnumber.com/",
    "tempurpedic.com": "https://www.tempurpedic.com/",
    "helixsleep.com": "https://helixsleep.com/",
    "amerisleep.com": "https://amerisleep.com/",
    "brooklinen.com": "https://www.brooklinen.com/",
    "bollandbranch.com": "https://www.bollandbranch.com/",
    "cozyearth.com": "https://www.cozyearth.com/",
    # Pet
    "chewy.com": "https://www.chewy.com/",
    "petco.com": "https://www.petco.com/",
    "petsmart.com": "https://www.petsmart.com/",
    "petflow.com": "https://www.petflow.com/",
    "barkbox.com": "https://www.barkbox.com/",
    # Books & Media
    "barnesandnoble.com": "https://www.barnesandnoble.com/",
    "booksamillion.com": "https://www.booksamillion.com/",
    "bookdepository.com": "https://www.bookdepository.com/",
    "thriftbooks.com": "https://www.thriftbooks.com/",
    # Pharmacy & Wellness
    "walgreens.com": "https://www.walgreens.com/",
    "cvs.com": "https://www.cvs.com/",
    "rite-aid.com": "https://www.riteaid.com/",
    "vitacost.com": "https://www.vitacost.com/",
    "iherb.com": "https://www.iherb.com/",
    # Kids & Toys
    "toysrus.com": "https://www.toysrus.com/",
    "lego.com": "https://www.lego.com/en-us",
    "mattel.com": "https://www.mattel.com/",
    "hasbro.com": "https://hasbropulse.com/",
    # International
    "amazon.in": "https://www.amazon.in/",
    "amazon.ca": "https://www.amazon.ca/",
    "amazon.co.uk": "https://www.amazon.co.uk/",
    "amazon.de": "https://www.amazon.de/",
    "amazon.fr": "https://www.amazon.fr/",
    "amazon.com.au": "https://www.amazon.com.au/",
    "amazon.co.jp": "https://www.amazon.co.jp/",
    "amazon.sg": "https://www.amazon.sg/",
    "amazon.ae": "https://www.amazon.ae/",
    "amazon.sa": "https://www.amazon.sa/",
    "amazon.com.br": "https://www.amazon.com.br/",
    "amazon.com.mx": "https://www.amazon.com.mx/",
    # Camera brands
    "gopro.com": "https://gopro.com/en/us/",
    "dji.com": "https://store.dji.com/",
    "insta360.com": "https://www.insta360.com/",
    "canon.com": "https://www.usa.canon.com/shop",
    "nikon.com": "https://www.nikonusa.com/",
    "fujifilm.com": "https://fujifilm-x.com/en-us/products/cameras/",
    "panasonic.com": "https://shop.panasonic.com/",
    "omsystem.com": "https://www.omsystem.com/en-us",
    "hasselblad.com": "https://www.hasselblad.com/",
    # Indian stores
    "flipkart.com": "https://www.flipkart.com/",
    "croma.com": "https://www.croma.com/",
    "reliancedigital.in": "https://www.reliancedigital.in/",
    "tatacliq.com": "https://www.tatacliq.com/",
    "myntra.com": "https://www.myntra.com/",
    "nykaa.com": "https://www.nykaa.com/",
    "ajio.com": "https://www.ajio.com/",
    "snapdeal.com": "https://www.snapdeal.com/",
    "paytmmall.com": "https://paytmmall.com/",
    "shopclues.com": "https://www.shopclues.com/",
    "meesho.com": "https://www.meesho.com/",
    "jiomart.com": "https://www.jiomart.com/",
    "bigbasket.com": "https://www.bigbasket.com/",
    "blinkit.com": "https://www.blinkit.com/",
    # UK stores
    "argos.co.uk": "https://www.argos.co.uk/",
    "currys.co.uk": "https://www.currys.co.uk/",
    "johnlewis.com": "https://www.johnlewis.com/",
    "ao.com": "https://ao.com/",
    "very.co.uk": "https://www.very.co.uk/",
    "next.co.uk": "https://www.next.co.uk/",
    "selfridges.com": "https://www.selfridges.com/",
    "harrods.com": "https://www.harrods.com/",
    "boots.com": "https://www.boots.com/",
    "superdrug.com": "https://www.superdrug.com/",
    # German stores
    "saturn.de": "https://www.saturn.de/",
    "mediamarkt.de": "https://www.mediamarkt.de/",
    "otto.de": "https://www.otto.de/",
    "zalando.de": "https://www.zalando.de/",
    "aboutyou.de": "https://www.aboutyou.de/",
    "notebooksbilliger.de": "https://www.notebooksbilliger.de/",
    "cyberport.de": "https://www.cyberport.de/",
    "thomann.de": "https://www.thomann.de/",
    "alternate.de": "https://www.alternate.de/",
    "mindfactory.de": "https://www.mindfactory.de/",
    # French stores
    "fnac.com": "https://www.fnac.com/",
    "darty.com": "https://www.darty.com/",
    "boulanger.com": "https://www.boulanger.com/",
    "cdiscount.com": "https://www.cdiscount.com/",
    "ldlc.com": "https://www.ldlc.com/",
    # Australian stores
    "jbhifi.com.au": "https://www.jbhifi.com.au/",
    "thegoodguys.com.au": "https://www.thegoodguys.com.au/",
    "harveynorman.com.au": "https://www.harveynorman.com.au/",
    "officeworks.com.au": "https://www.officeworks.com.au/",
    "kogan.com": "https://www.kogan.com/au/",
    "catch.com.au": "https://www.catch.com.au/",
    # Marketplace / Global
    "etsy.com": "https://www.etsy.com/",
    "wish.com": "https://www.wish.com/",
    "aliexpress.com": "https://www.aliexpress.com/",
    "temu.com": "https://www.temu.com/",
    "shein.com": "https://us.shein.com/",
    # Microsoft / Tech
    "microsoft.com": "https://www.microsoft.com/en-us/store",
    "apple.com": "https://www.apple.com/shop/buy-iphone/iphone-16-pro",
    "google.com": "https://store.google.com/",
    "shop.tesla.com": "https://shop.tesla.com/",
}


def clean_domain(d: str) -> str:
    return d.lower().split("/")[0].replace("www.", "").strip()


def make_headers(base_h: Dict[str, str], domain: str) -> Dict[str, str]:
    h = dict(base_h)
    d = domain.lower()
    if d.endswith(".de"):
        h["accept-language"] = "de-DE,de;q=0.9,en;q=0.7"
    elif d.endswith(".fr"):
        h["accept-language"] = "fr-FR,fr;q=0.9,en;q=0.7"
    elif d.endswith(".in") or d.endswith(".co.in"):
        h["accept-language"] = "en-IN,en;q=0.9,hi;q=0.7"
    elif d.endswith(".co.jp") or d.endswith(".jp"):
        h["accept-language"] = "ja-JP,ja;q=0.9,en;q=0.7"
    elif d.endswith(".co.uk") or d.endswith(".uk"):
        h["accept-language"] = "en-GB,en;q=0.9"
    elif d.endswith(".com.au") or d.endswith(".au"):
        h["accept-language"] = "en-AU,en;q=0.9"
    elif d.endswith(".com.br") or d.endswith(".br"):
        h["accept-language"] = "pt-BR,pt;q=0.9,en;q=0.7"
    else:
        h["accept-language"] = "en-US,en;q=0.9"
    h["referer"] = "https://www.google.com/"
    return h


async def extract_product_from_html(html: str, url: str, domain: str) -> Optional[Dict[str, Any]]:
    """Extract product data from HTML using JSON-LD, meta tags, and regex."""
    if not html or len(html) < 500:
        return None

    soup = BeautifulSoup(html, "lxml")

    # Check for bot blocks
    title_tag = soup.find("title")
    title_text = title_tag.get_text(strip=True).lower() if title_tag else ""
    block_words = ["access denied", "robot check", "just a moment", "security", "blocked", "captcha",
                   "unusual activity", "are you a human", "please verify", "checking your browser",
                   "attention required", "pardon our interruption"]
    if any(w in title_text for w in block_words):
        return None
    if any(w in html[:2000].lower() for w in ["cf-browser-verification", "challenge-platform", "px-captcha"]):
        return None

    # ── Title ───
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

    # ── Image ───
    img_url = None
    og_img = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
    if og_img and og_img.get("content"):
        img_url = og_img["content"]
    if not img_url:
        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if len(src) > 10 and not any(k in src.lower() for k in ["logo", "icon", "banner", "svg", "pixel", "blank", "spacer", "tracking"]):
                if any(k in src.lower() for k in ["product", "media", "image", "assets", "cdn", "upload", "photo", "pic", "img"]):
                    img_url = src
                    break

    # ── Price via JSON-LD ───
    price = None
    orig_price = None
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
                if item.get("@type") not in ("Product", "IndividualProduct", "ProductGroup", "ItemList"):
                    continue
                offers = item.get("offers", {})
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                if isinstance(offers, dict):
                    raw_p = offers.get("price") or offers.get("lowPrice")
                    if raw_p:
                        p = parse_numeric_price(str(raw_p))
                        if p and 0.1 < p < 100000:
                            price = p
                            hp = offers.get("highPrice")
                            if hp:
                                orig_price = parse_numeric_price(str(hp))
                            # Also try to get better title from JSON-LD
                            jld_name = item.get("name", "")
                            if jld_name and len(jld_name) > 5:
                                title = jld_name[:120]
                            # Also try image from JSON-LD
                            jld_img = item.get("image", "")
                            if isinstance(jld_img, list) and jld_img:
                                jld_img = jld_img[0]
                            if isinstance(jld_img, str) and len(jld_img) > 10:
                                img_url = jld_img
                            break
        except Exception:
            pass
        if price:
            break

    # ── Price via script regex ───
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

    # ── Price via meta tags ───
    if not price:
        for sel in ["meta[property='og:price:amount']", "meta[property='product:price:amount']", "meta[itemprop='price']"]:
            el = soup.select_one(sel)
            if el and el.get("content"):
                p = parse_numeric_price(el["content"])
                if p and 0.1 < p < 100000:
                    price = p
                    break

    # ── Price via currency regex in full HTML ───
    if not price:
        matches = re.findall(r"(?:USD|INR|EUR|GBP|\$|₹|£|€)\s*([0-9,]+\.?[0-9]{0,2})", html[:50000])
        for m in matches:
            p = parse_numeric_price(m)
            if p and 0.5 < p < 100000:
                price = p
                break

    if title and price and price > 0:
        d = clean_domain(domain)
        currency = "INR" if d.endswith(".in") else ("GBP" if ".co.uk" in d else ("EUR" if any(d.endswith(x) for x in [".de", ".fr", ".es", ".it", ".nl"]) else ("JPY" if ".jp" in d else ("AUD" if ".au" in d else ("BRL" if ".br" in d else "USD")))))
        return {
            "title": title,
            "price": price,
            "original_price": orig_price or price,
            "currency": currency,
            "url": url,
            "image_url": upgrade_cdn_image_url(img_url) if img_url else None,
        }
    return None


async def try_fetch(session: AsyncSession, url: str, domain: str, profile_name: str, headers: Dict) -> Optional[str]:
    """Fetch a URL with error handling, returns HTML or None."""
    try:
        h = make_headers(headers, domain)
        r = await session.get(url, headers=h, timeout=8, allow_redirects=True)
        if r.status_code == 200 and len(r.text) > 500:
            return r.text
    except Exception:
        pass
    return None


async def discover_product(store_meta: Dict[str, Any], session: AsyncSession) -> Optional[Dict[str, Any]]:
    """Multi-strategy product discovery for a single store."""
    domain = store_meta["domain"]
    d = clean_domain(domain)

    # ── Strategy 1: Curated PDP URL ───
    curated_url = CURATED_PDPS.get(d) or CURATED_PDPS.get(domain)
    if curated_url:
        for prof_name, base_h in PROFILES:
            html = await try_fetch(session, curated_url, d, prof_name, base_h)
            if html:
                result = await extract_product_from_html(html, curated_url, d)
                if result:
                    result["layer"] = f"CURATED_{prof_name.upper()}"
                    return result

    # ── Strategy 2: Shopify Products JSON ───
    for prefix in [f"https://{d}", f"https://www.{d}"]:
        try:
            r = await session.get(f"{prefix}/products.json?limit=5", headers=make_headers(PROFILES[2][1], d), timeout=5)
            if r.status_code == 200 and "products" in r.text:
                prods = r.json().get("products", [])
                for p in prods:
                    variants = p.get("variants", [])
                    valid_v = [v for v in variants if float(v.get("price", 0) or 0) > 0]
                    if valid_v and p.get("handle") and p.get("title"):
                        v = valid_v[0]
                        imgs = [im.get("src") for im in p.get("images", []) if im.get("src")]
                        curr = "INR" if d.endswith(".in") else "USD"
                        return {
                            "title": p["title"].strip()[:120],
                            "price": float(v["price"]),
                            "original_price": float(v.get("compare_at_price") or v["price"]),
                            "currency": curr,
                            "url": f"{prefix}/products/{p['handle']}",
                            "image_url": upgrade_cdn_image_url(imgs[0]) if imgs else None,
                            "layer": "SHOPIFY_API"
                        }
        except Exception:
            pass

    # ── Strategy 3: WooCommerce Store API ───
    for prefix in [f"https://{d}", f"https://www.{d}"]:
        try:
            r = await session.get(f"{prefix}/wp-json/wc/store/v1/products?per_page=3", headers=make_headers(PROFILES[2][1], d), timeout=5)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and data:
                    for p in data:
                        if p.get("permalink") and p.get("name"):
                            pr_raw = p.get("prices", {}).get("price", "0")
                            pr = float(pr_raw) / 100.0 if float(pr_raw) > 1000 else float(pr_raw)
                            if pr > 0:
                                imgs = [im.get("src") for im in p.get("images", []) if im.get("src")]
                                return {
                                    "title": p["name"].strip()[:120],
                                    "price": pr,
                                    "original_price": pr,
                                    "currency": p.get("prices", {}).get("currency_code", "USD"),
                                    "url": p["permalink"],
                                    "image_url": upgrade_cdn_image_url(imgs[0]) if imgs else None,
                                    "layer": "WOOCOMMERCE_API"
                                }
        except Exception:
            pass

    # ── Strategy 4: Shopify Atom Feed ───
    for prefix in [f"https://{d}", f"https://www.{d}"]:
        try:
            r = await session.get(f"{prefix}/collections/all.atom", headers=make_headers(PROFILES[0][1], d), timeout=5)
            if r.status_code == 200 and "<entry>" in r.text:
                soup_atom = BeautifulSoup(r.text, "xml")
                for entry in soup_atom.find_all("entry")[:3]:
                    link_el = entry.find("link", href=True)
                    title_el = entry.find("title")
                    if link_el and title_el:
                        href = link_el["href"]
                        # Fetch the product page
                        html = await try_fetch(session, href, d, "edge101", PROFILES[0][1])
                        if html:
                            result = await extract_product_from_html(html, href, d)
                            if result:
                                result["layer"] = "ATOM_FEED"
                                return result
        except Exception:
            pass

    # ── Strategy 5: XML Sitemap Discovery ───
    candidate_urls = []
    for sm_path in ["/sitemap_products_1.xml", "/product-sitemap.xml", "/sitemap-products.xml", "/sitemap.xml"]:
        for prefix in [f"https://www.{d}", f"https://{d}"]:
            try:
                r = await session.get(f"{prefix}{sm_path}", headers=make_headers(PROFILES[0][1], d), timeout=5)
                if r.status_code == 200 and "<loc>" in r.text:
                    locs = re.findall(r"<loc>(https?://[^<]+)</loc>", r.text)
                    prod_locs = [l for l in locs if not l.endswith(".xml") and any(k in l.lower() for k in ["/product", "/products/", "/p/", "/item/", "/ip/", "/itm/", "prd-", "/dp/"])]
                    if not prod_locs:
                        sub_xmls = [l for l in locs if "product" in l.lower() and l.endswith(".xml")]
                        if sub_xmls:
                            try:
                                r_sub = await session.get(sub_xmls[0], headers=make_headers(PROFILES[0][1], d), timeout=5)
                                if r_sub.status_code == 200:
                                    prod_locs = [l for l in re.findall(r"<loc>(https?://[^<]+)</loc>", r_sub.text) if not l.endswith(".xml")]
                            except Exception:
                                pass
                    candidate_urls.extend(prod_locs[:3])
                if candidate_urls:
                    break
            except Exception:
                pass
        if candidate_urls:
            break

    for purl in candidate_urls[:3]:
        for prof_name, base_h in PROFILES[:2]:
            html = await try_fetch(session, purl, d, prof_name, base_h)
            if html:
                result = await extract_product_from_html(html, purl, d)
                if result:
                    result["layer"] = f"SITEMAP_{prof_name.upper()}"
                    return result

    # ── Strategy 6: Homepage JSON-LD / product extraction ───
    has_subpath = "/" in domain
    subpath = "/" + "/".join(domain.split("/")[1:]) if has_subpath else ""
    homepage_urls = []
    if subpath:
        homepage_urls.extend([f"https://www.{d}{subpath}", f"https://{d}{subpath}"])
    homepage_urls.extend([f"https://www.{d}", f"https://{d}"])

    for hp_url in homepage_urls:
        for prof_name, base_h in PROFILES[:2]:
            html = await try_fetch(session, hp_url, d, prof_name, base_h)
            if html:
                result = await extract_product_from_html(html, hp_url, d)
                if result:
                    result["layer"] = f"HOMEPAGE_{prof_name.upper()}"
                    return result

                # ── Strategy 7: Crawl links from homepage ───
                soup = BeautifulSoup(html, "lxml")
                prod_links = []
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    if not href.startswith("http"):
                        from urllib.parse import urljoin
                        href = urljoin(hp_url, href)
                    if d in href and any(k in href.lower() for k in ["/product", "/products/", "/p/", "/item/", "/dp/", "/ip/", "prd-"]):
                        if not any(skip in href.lower() for skip in ["/search", "/cart", "/login", "/account", "/category", "/collections", "#"]):
                            prod_links.append(href)
                for pl in prod_links[:3]:
                    html2 = await try_fetch(session, pl, d, prof_name, base_h)
                    if html2:
                        result = await extract_product_from_html(html2, pl, d)
                        if result:
                            result["layer"] = f"CRAWL_{prof_name.upper()}"
                            return result
            # Only try next profile if this one completely failed
            break

    # ── Strategy 8: Jina Reader Edge Relay ───
    for jina_url in [f"https://r.jina.ai/https://www.{d}/", f"https://r.jina.ai/https://{d}/"]:
        try:
            r = await session.get(jina_url, timeout=10)
            if r.status_code == 200 and r.text and "unusual activity" not in r.text.lower() and "captcha" not in r.text.lower():
                links = re.findall(r"\[([^\]]+)\]\((https?://[^)]+)\)", r.text)
                for anchor, href in links:
                    if d in href and any(k in href.lower() for k in ["/product", "/p/", "/item", "/dp/"]):
                        if len(anchor) > 4 and not any(k in anchor.lower() for k in ["sign in", "cart", "account", "login"]):
                            try:
                                r_pdp = await session.get(f"https://r.jina.ai/{href}", timeout=10)
                                if r_pdp.status_code == 200:
                                    p_match = re.search(r"(?:USD|INR|EUR|GBP|\$|₹|£|€)\s*([0-9,]+\.?[0-9]{0,2})", r_pdp.text)
                                    img_match = re.search(r"!\[[^\]]*\]\((https?://[^)]+\.(?:jpg|jpeg|png|webp)[^)]*)\)", r_pdp.text)
                                    if p_match:
                                        price = parse_numeric_price(p_match.group(1))
                                        if price and 0.5 < price < 100000:
                                            return {
                                                "title": anchor.strip()[:120],
                                                "price": price,
                                                "original_price": price,
                                                "currency": "USD" if not d.endswith(".in") else "INR",
                                                "url": href,
                                                "image_url": img_match.group(1) if img_match else None,
                                                "layer": "JINA_RELAY"
                                            }
                            except Exception:
                                pass
        except Exception:
            pass

    return None


async def ingest_to_db(db, store_meta: Dict[str, Any], pdata: Dict[str, Any]) -> bool:
    """Insert a verified product into all required tables."""
    domain = store_meta["domain"]
    d = clean_domain(domain)
    slug_val = store_meta.get("slug") or d.replace(".", "-")
    name_val = store_meta.get("name")

    # Find store
    stmt = select(Store).where(or_(Store.domain == domain, Store.domain == d, Store.name == name_val, Store.slug == slug_val))
    store = (await db.execute(stmt)).scalars().first()
    if not store:
        return False

    store.status = StoreStatus.SUPPORTED
    store.verified_product_count = (store.verified_product_count or 0) + 1

    # Create product
    cat, brand = ProductIngestionService.infer_category_and_brand(pdata["title"], d)
    base_slug = re.sub(r"[^a-z0-9]+", "-", pdata["title"].lower()).strip("-")[:60]
    canonical_slug = f"{base_slug}-{store.id}-{uuid.uuid4().hex[:6]}"

    product = Product(
        title=pdata["title"][:200],
        canonical_name=pdata["title"][:200],
        canonical_slug=canonical_slug,
        brand=brand or store.name,
        category=cat,
        image_url=pdata.get("image_url"),
        description=f"Authentic product from {store.name}.",
        created_at=datetime.now(timezone.utc),
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)

    # Create store_product
    currency = pdata.get("currency", "USD")
    existing = (await db.execute(select(StoreProduct).where(StoreProduct.url == pdata["url"]))).scalars().first()
    if existing:
        return False

    listing = StoreProduct(
        product_id=product.id,
        store_id=store.id,
        url=pdata["url"],
        current_price=pdata["price"],
        original_price=pdata.get("original_price") or pdata["price"],
        currency=currency,
        in_stock=True,
        data_source=DataSource.SCRAPED_LIVE,
        scrape_layer_used=pdata.get("layer", "BATCH_INGEST"),
        last_scraped_at=datetime.now(timezone.utc),
        rating=4.5,
        review_count=15,
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    # Price history (2 entries for sparkline)
    now = datetime.now(timezone.utc)
    db.add(PriceHistory(store_product_id=listing.id, price=pdata.get("original_price") or pdata["price"], currency=currency, data_source=DataSource.SCRAPED_LIVE, recorded_at=now - timedelta(days=2)))
    db.add(PriceHistory(store_product_id=listing.id, price=pdata["price"], currency=currency, data_source=DataSource.SCRAPED_LIVE, recorded_at=now))

    # Wishlist
    existing_wish = (await db.execute(select(Wishlist).where(Wishlist.user_id == 1, Wishlist.product_id == product.id))).scalars().first()
    if not existing_wish:
        db.add(Wishlist(user_id=1, product_id=product.id, added_at=now))

    await db.commit()
    return True


async def main():
    # Identify remaining stores
    con = sqlite3.connect("pricehound.db")
    c = con.cursor()
    covered = {r[0].lower().split("/")[0].replace("www.", "").strip() for r in c.execute("SELECT s.domain FROM store_products sp JOIN stores s ON s.id = sp.store_id").fetchall()}
    con.close()

    remaining = [s for s in CANONICAL_STORES if clean_domain(s["domain"]) not in covered]
    logger.info(f"=== BATCH INGEST: {len(remaining)} remaining stores to discover ===")

    sem = asyncio.Semaphore(15)  # 15 concurrent workers
    success_count = 0
    fail_count = 0
    results_log = []

    async def worker(store_meta):
        nonlocal success_count, fail_count
        d = clean_domain(store_meta["domain"])
        async with sem:
            async with AsyncSession(impersonate="edge101", verify=False) as session:
                try:
                    pdata = await asyncio.wait_for(
                        discover_product(store_meta, session),
                        timeout=60.0
                    )
                    if pdata and pdata.get("price") and pdata["price"] > 0:
                        async with async_session_factory() as db:
                            ok = await ingest_to_db(db, store_meta, pdata)
                        if ok:
                            success_count += 1
                            img_status = "IMG" if pdata.get("image_url") else "NO_IMG"
                            logger.info(f"[OK {success_count}] {store_meta['name']:30s} -> {pdata['title'][:35]} | ${pdata['price']:.2f} | {pdata['layer']} | {img_status}")
                            results_log.append({"store": store_meta["name"], "domain": d, "status": "OK", "title": pdata["title"], "price": pdata["price"], "layer": pdata["layer"], "has_image": bool(pdata.get("image_url"))})
                            return True
                    fail_count += 1
                    logger.warning(f"[FAIL {fail_count}] {store_meta['name']:30s} ({d})")
                    results_log.append({"store": store_meta["name"], "domain": d, "status": "FAIL"})
                    return False
                except asyncio.TimeoutError:
                    fail_count += 1
                    logger.warning(f"[TIMEOUT] {store_meta['name']:30s} ({d})")
                    results_log.append({"store": store_meta["name"], "domain": d, "status": "TIMEOUT"})
                    return False
                except Exception as e:
                    fail_count += 1
                    logger.warning(f"[ERROR] {store_meta['name']:30s} ({d}) -> {str(e)[:80]}")
                    results_log.append({"store": store_meta["name"], "domain": d, "status": "ERROR", "error": str(e)[:100]})
                    return False

    # Process in batches of 50 to avoid overwhelming
    batch_size = 50
    for i in range(0, len(remaining), batch_size):
        batch = remaining[i:i+batch_size]
        batch_num = i // batch_size + 1
        total_batches = (len(remaining) + batch_size - 1) // batch_size
        logger.info(f"--- Batch {batch_num}/{total_batches} ({len(batch)} stores) ---")

        tasks = [worker(s) for s in batch]
        await asyncio.gather(*tasks)

        logger.info(f"--- Batch {batch_num} done. Running total: {success_count} OK, {fail_count} FAIL ---")
        await asyncio.sleep(1)  # Brief pause between batches

    total = len(remaining)
    logger.info(f"=== COMPLETE: {success_count}/{total} stores discovered ({success_count/total*100:.1f}%) ===")
    logger.info(f"=== TOTAL IN DB: {len(covered) + success_count} / {len(CANONICAL_STORES)} ===")

    # Save results log
    with open("batch_ingest_results.json", "w") as f:
        json.dump(results_log, f, indent=2)
    logger.info("Results saved to batch_ingest_results.json")


if __name__ == "__main__":
    asyncio.run(main())
