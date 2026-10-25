import json
import logging
import os
import urllib.parse
import asyncio
import re
import random
import time
from typing import Callable, List, Dict, Any, Optional, Tuple, Set, Union
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.base_parser import parse_numeric_price
from app.services.currency import infer_currency_from_domain_or_text
from app.scraper.browser_identity import CHROME_TARGET, CHROME_WIN_UA, CHROME_MAC_UA

logger = logging.getLogger("pricehound.search_scrapers")

KNOWN_BRANDS = {
    # Tech & PC
    "apple", "samsung", "sony", "nike", "msi", "asus", "dell", "hp", "lenovo",
    "bose", "lg", "logitech", "corsair", "intel", "amd", "nvidia", "adidas",
    "puma", "canon", "nikon", "playstation", "xbox", "nintendo", "dji", "anker",
    "under armour", "asics", "new balance", "reebok", "hoka", "on cloud", "gigabyte",
    "zotac", "evga", "pny", "acer", "razer",
    # Appliances & Home
    "philips", "pigeon", "ninja", "instant pot", "cosori", "cuisinart", "panasonic",
    "havells", "prestige", "butterfly", "bajaj", "morphy richards", "dyson", "shark",
    "irobot", "kitchenaid", "whirlpool", "bosch", "siemens", "electrolux", "kenwood",
    "braun", "tefal", "breville", "delonghi", "keurig", "nespresso", "hamilton beach",
    "black+decker", "sunbeam", "oster", "krups", "midea", "haier", "godrej", "voltas"
}

ACCESSORY_NEGATIVE_TERMS = {
    "case", "cover", "protector", "sleeve", "skin", "adapter", "cable", "cord",
    "charger", "stand", "mount", "bracket", "strap", "band", "ear pads",
    "replacement pads", "box only", "manual", "decal", "sticker", "heat sink cover",
    "accessory kit", "air fryer rack", "parchment paper", "silicone liner"
}

APPLIANCE_KEYWORDS = {
    "fryer", "cooker", "oven", "blender", "microwave", "toaster", "kettle", "refrigerator",
    "dishwasher", "vacuum", "purifier", "iron", "mixer", "grinder", "airfryer", "food processor",
    "juicer", "espresso", "coffee maker"
}

TECH_KEYWORDS = {
    "gpu", "rtx", "gtx", "graphics card", "graphic card", "motherboard", "processor",
    "cpu", "ram", "ssd", "laptop", "monitor", "tv", "camera", "drone", "geforce", "radeon"
}

APPAREL_KEYWORDS = {
    "shoes", "shoe", "sneakers", "sneaker", "running", "hoodie", "jacket", "shirt",
    "t-shirt", "shorts", "pants", "socks", "jersey", "cleats", "boots", "vomero",
    "pegasus", "air max", "air force", "dunk", "jordan", "blazer", "ultraboost", "kayano"
}

DESKTOP_USER_AGENTS = [
    CHROME_WIN_UA,
    CHROME_MAC_UA,
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
]

# Strict entity extraction regexes
GPU_REGEX = re.compile(r"\b(?:rtx|gtx|rx|arc)?\s*(5090|5080|5070|5060|4090|4080|4070|4060|3090|3080|3070|3060|3050|2080|2070|2060|1660|1650|7900|7800|7700|7600|6900|6800|6700|6600|6500|580|570)\b", re.IGNORECASE)
TI_SUPER_REGEX = re.compile(r"\b(ti|super|xtx|xt)\b", re.IGNORECASE)
VRAM_REGEX = re.compile(r"\b(24|16|12|10|8|6|4)\s*(?:gb|g)\b", re.IGNORECASE)
SHOE_MODEL_REGEX = re.compile(r"\b(vomero|pegasus|invincible|kayano|nimbus|ultraboost|ghost|clifton|mach|bondi)\s*(\d{1,2})\b", re.IGNORECASE)
PHONE_MODEL_REGEX = re.compile(r"\b(iphone|galaxy\s*s|pixel)\s*(\d{1,2}(?:\s*(?:pro\s*max|pro|plus|ultra|mini))?)\b", re.IGNORECASE)
HEADPHONE_MODEL_REGEX = re.compile(r"\b(1000xm[345]|qc45|qc35|airpods\s*(?:pro\s*\d?|max|\d))\b", re.IGNORECASE)
CONSOLE_MODEL_REGEX = re.compile(r"\b(xbox\s*series\s*[xs]|xbox\s*one\s*[xs]|xbox\s*360|ps5\s*(?:pro|slim|digital)?|playstation\s*5\s*(?:pro|slim|digital)?|ps4|playstation\s*4|switch\s*oled|switch\s*lite|nintendo\s*switch)\b", re.IGNORECASE)
ACCESSORY_REGEX = re.compile(r"\b(controller|gamepad|joystick|remote|headset|earphones|skin|case|stand|dock|cable|charger|cover|faceplate|adapter|battery\s*pack|thumb\s*grips)\b", re.IGNORECASE)


PRODUCT_TYPE_PATTERNS = [
    ("air_fryer", re.compile(r"\b(air\s*fryer|airfryer|fryer)\b", re.IGNORECASE)),
    ("shoe", re.compile(r"\b(shoes?|sneakers?|cleats?|boots?|running|vomero|pegasus|air\s*max|air\s*force|dunk|jordan|ultraboost|kayano)\b", re.IGNORECASE)),
    ("gpu", re.compile(r"\b(gpu|graphics\s*card|graphic\s*card|geforce|rtx|gtx|radeon)\b", re.IGNORECASE)),
    ("headphone", re.compile(r"\b(headphones?|earbuds?|earphones?|headset|1000xm\d|airpods)\b", re.IGNORECASE)),
    ("laptop", re.compile(r"\b(laptop|notebook|macbook|thinkpad|ideapad|zenbook)\b", re.IGNORECASE)),
    ("phone", re.compile(r"\b(smartphone|phone|iphone|galaxy\s*s\d|pixel\s*\d)\b", re.IGNORECASE)),
    ("console", re.compile(r"\b(xbox|playstation|ps5|ps4|nintendo|switch)\b", re.IGNORECASE)),
    ("blender", re.compile(r"\b(blender|mixer|grinder|juicer|food\s*processor)\b", re.IGNORECASE)),
    ("microwave", re.compile(r"\b(microwave|oven|toaster|otg)\b", re.IGNORECASE)),
]


def extract_product_type(text: str) -> str:
    for p_type, regex in PRODUCT_TYPE_PATTERNS:
        if regex.search(text):
            return p_type
    return ""


def is_store_relevant_for_product(store_name: str, title: str, category: Optional[str] = None, brand: Optional[str] = None) -> bool:
    """
    Guarantees that stores across all 850+ canonical retailers are only queried/evaluated for matching verticals.
    E.g. Nike is NEVER queried for Air Fryers, GPUs, or kitchen appliances;
    Micro Center or Newegg are never queried for Running Shoes, Dresses, or Cosmetics.
    Hypermarket flagships (Amazon, Walmart, Target, Costco, eBay, etc.) remain eligible across all categories.
    """
    from app.services.store_registry import find_store_by_domain, STORE_VERTICAL_MAP, infer_verticals_from_product, StoreVertical

    s_clean = (store_name or "").lower().strip()
    if "://" in s_clean or "/" in s_clean:
        s_clean = s_clean.replace("https://", "").replace("http://", "").split("/")[0]
    if s_clean.startswith("www."):
        s_clean = s_clean[4:]

    vert = STORE_VERTICAL_MAP.get(s_clean)
    if not vert:
        store_meta = find_store_by_domain(s_clean)
        if store_meta:
            vert = STORE_VERTICAL_MAP.get(store_meta["domain"])

    if vert:
        if vert == StoreVertical.HYPERMARKET:
            return True
        product_verts = infer_verticals_from_product(title, category, brand)
        return vert in product_verts

    t_lower = (title or "").lower()
    c_lower = (category or "").lower()
    b_lower = (brand or "").lower()
    tokens = set(re.findall(r"\b[a-zA-Z0-9]+\b", t_lower))

    # Fallback heuristic for unmapped domains
    if "nike" in s_clean:
        if any(k in tokens for k in APPLIANCE_KEYWORDS) or any(k in tokens for k in TECH_KEYWORDS):
            return False
        if b_lower == "nike" or "nike" in tokens:
            return True
        if c_lower in {"apparel", "shoes", "footwear", "clothing", "sportswear"}:
            return True
        if any(k in tokens for k in APPAREL_KEYWORDS):
            return True
        return False

    if any(s in s_clean for s in ["bhphoto", "newegg", "gamestop", "microcenter"]):
        if any(k in tokens for k in APPAREL_KEYWORDS) and not any(k in tokens for k in TECH_KEYWORDS):
            return False

    return True


def extract_core_model_signature(text: str) -> Dict[str, str]:
    """
    Extracts precise model signature (Console, GPU, VRAM, phone, shoe, headphone, accessory).
    """
    sig = {}
    t_clean = text.lower()

    # 1. Gaming Console Model
    con_m = CONSOLE_MODEL_REGEX.search(t_clean)
    if con_m:
        sig["console"] = re.sub(r"\s+", " ", con_m.group(1).strip())

    # 2. Accessory detection
    acc_m = ACCESSORY_REGEX.search(t_clean)
    if acc_m:
        sig["accessory"] = acc_m.group(1).strip()

    # 3. GPU Model
    gpu_m = GPU_REGEX.search(t_clean)
    if gpu_m:
        gpu_num = gpu_m.group(1)
        suffix = ""
        ti_m = TI_SUPER_REGEX.search(t_clean[gpu_m.end():gpu_m.end() + 12])
        if ti_m:
            suffix = f" {ti_m.group(1)}"
        sig["gpu"] = f"{gpu_num}{suffix}".strip()

    # 4. VRAM
    vram_m = VRAM_REGEX.search(t_clean)
    if vram_m:
        sig["vram"] = f"{vram_m.group(1)}gb"

    # 5. Shoe Model
    shoe_m = SHOE_MODEL_REGEX.search(t_clean)
    if shoe_m:
        sig["shoe"] = f"{shoe_m.group(1)} {shoe_m.group(2)}".strip()

    # 6. Phone Model
    phone_m = PHONE_MODEL_REGEX.search(t_clean)
    if phone_m:
        sig["phone"] = f"{phone_m.group(1)} {phone_m.group(2)}".strip()

    # 7. Headphone Model
    hp_m = HEADPHONE_MODEL_REGEX.search(t_clean)
    if hp_m:
        sig["headphone"] = hp_m.group(1).strip()

    return sig


def are_model_signatures_compatible(target_sig: Dict[str, str], cand_sig: Dict[str, str]) -> bool:
    """
    Validates that the candidate does not conflict with the target's core product model.
    Enforces strict mutual exclusion for gaming consoles (Series X vs S, PS5 vs PS4)
    and accessories vs standalone hardware.
    """
    # 1. Console Invariant (Series X must NEVER match Series S!)
    if "console" in target_sig:
        if "console" not in cand_sig:
            return False
        # Normalize: 'xbox series x' vs 'xbox series s'
        t_con = target_sig["console"].replace(" ", "")
        c_con = cand_sig["console"].replace(" ", "")
        if "seriesx" in t_con and "seriess" in c_con:
            return False
        if "seriess" in t_con and "seriesx" in c_con:
            return False
        if "ps5" in t_con and "ps4" in c_con:
            return False
        if "ps4" in t_con and "ps5" in c_con:
            return False
        if "switcholed" in t_con and "switchlite" in c_con:
            return False

    # 2. Main Hardware vs Accessory Segregation
    # If target is a console (and not an accessory itself), candidate must not be a standalone accessory
    if "console" in target_sig and "accessory" not in target_sig:
        if "accessory" in cand_sig and "console" not in cand_sig:
            return False
    if "accessory" in target_sig and "console" not in target_sig:
        if "console" in cand_sig and "accessory" not in cand_sig:
            return False

    # 3. GPU Invariant
    if "gpu" in target_sig:
        if "gpu" not in cand_sig or target_sig["gpu"] != cand_sig["gpu"]:
            return False

    # 4. VRAM Invariant
    if "vram" in target_sig and "vram" in cand_sig:
        if target_sig["vram"] != cand_sig["vram"]:
            return False

    # 5. Shoe Invariant
    if "shoe" in target_sig:
        if "shoe" not in cand_sig or target_sig["shoe"] != cand_sig["shoe"]:
            return False

    # 6. Phone Invariant
    if "phone" in target_sig:
        if "phone" not in cand_sig or target_sig["phone"] != cand_sig["phone"]:
            return False

    # 7. Headphone Invariant
    if "headphone" in target_sig:
        if "headphone" not in cand_sig or target_sig["headphone"] != cand_sig["headphone"]:
            return False

    return True


def extract_smart_search_queries(title: str, brand: str = "") -> List[str]:
    """
    Extracts high-precision search queries for retailer search engines.
    """
    if not title:
        return []

    clean = re.sub(r"[,\(\)\[\]\|/\\_\-–—]", " ", title)
    clean = re.sub(r"\s+", " ", clean).strip()
    words = clean.split()

    found_brand = brand.lower().strip() if brand else ""
    if not found_brand:
        for b in KNOWN_BRANDS:
            if b in clean.lower().split():
                found_brand = b
                break

    sig = extract_core_model_signature(title)
    queries = []

    if found_brand:
        b_cap = found_brand.capitalize()
        if "gpu" in sig:
            vram_part = f" {sig['vram'].upper()}" if "vram" in sig else ""
            queries.append(f"{b_cap} GeForce RTX {sig['gpu'].upper()}{vram_part}")
            queries.append(f"{b_cap} RTX {sig['gpu'].upper()}{vram_part}")
        elif "shoe" in sig:
            queries.append(f"{b_cap} {sig['shoe'].title()}")
        elif "phone" in sig:
            queries.append(f"{b_cap} {sig['phone'].title()}")
        elif "headphone" in sig:
            queries.append(f"{b_cap} {sig['headphone'].upper()}")
        else:
            # General brand query
            queries.append(f"{b_cap} {' '.join(words[1:4]) if words[0].lower() == found_brand else ' '.join(words[:3])}")

    meaningful = [w for w in words if w.lower() not in {"and", "with", "the", "for", "dual", "express", "interface", "gpu", "memory", "graphic", "graphics", "card"}]
    if len(meaningful) >= 2:
        queries.append(" ".join(meaningful[:4]))

    if len(words) >= 3:
        queries.append(" ".join(words[:3]))

    seen = set()
    deduped = []
    for q in queries:
        q_norm = q.lower().strip()
        if q_norm not in seen and len(q_norm) > 3:
            seen.add(q_norm)
            deduped.append(q)

    return deduped or [title[:40]]


def calculate_title_similarity(s1: str, s2: str, target_brand: str = "") -> float:
    score, is_valid = calculate_advanced_title_similarity(s1, s2, target_brand)
    return score if is_valid else 0.0


def calculate_advanced_title_similarity(target: str, candidate: str, target_brand: str = "") -> Tuple[float, bool]:
    """
    Routes directly to the hardened is_exact_entity_match engine in app.scraper.entity_matcher.
    Enforces accessory segregation, console hardware model exclusion, GPU/VRAM spec invariants,
    and brand-ecosystem resolution.
    """
    from app.scraper.entity_matcher import is_exact_entity_match
    return is_exact_entity_match(target, candidate, target_brand)


def _walmart_product_href(href: str) -> str:
    """Walmart wraps sponsored results in /sp/track?...&rd=<encoded product url>. Unwrap it; a link that is not a product page returns ''."""
    if not href:
        return ""
    if not href.startswith("http"):
        href = f"https://www.walmart.com{href}"
    parsed = urllib.parse.urlparse(href)
    if parsed.path.startswith("/sp/track"):
        target = urllib.parse.parse_qs(parsed.query).get("rd", [""])[0]
        href = urllib.parse.unquote(target)
        if href and not href.startswith("http"):
            href = f"https://www.walmart.com{href}"
        parsed = urllib.parse.urlparse(href)
    return href if parsed.netloc.endswith("walmart.com") and "/ip/" in parsed.path else ""


def _amazon_card_currency(domain: str, price_text: str) -> str:
    """An unambiguous code or symbol on the card wins (amazon.de shows "INR 81,154.92" to a shopper in India); a bare "$" is ambiguous
    (US, CA, AU, SG ...) so the store's own domain decides."""
    text = price_text or ""
    code = re.match(r"\s*([A-Z]{3})\b", text)
    if code and code.group(1) in ("USD", "CAD", "AUD", "INR", "GBP", "EUR", "JPY", "SGD", "AED", "SEK", "PLN", "MXN", "BRL", "TRY", "CNY", "SAR", "EGP", "NZD", "ZAR"):
        return code.group(1)
    for symbol, cur in (("₹", "INR"), ("£", "GBP"), ("€", "EUR")):
        if symbol in text:
            return cur
    return infer_currency_from_domain_or_text(domain, text)


_AMAZON_GATES: Dict[int, "asyncio.Semaphore"] = {}


def _amazon_gate() -> "asyncio.Semaphore":
    """At most two Amazon search pages in flight per event loop: five at once were answered with an empty page and every Amazon site came back empty."""
    loop_id = id(asyncio.get_running_loop())
    if loop_id not in _AMAZON_GATES:
        _AMAZON_GATES.clear()
        _AMAZON_GATES[loop_id] = asyncio.Semaphore(2)
    return _AMAZON_GATES[loop_id]


async def search_amazon_live(query: str, domain: str = "amazon.com") -> List[Dict[str, Any]]:
    if not query:
        return []
    async with _amazon_gate():
        for attempt in range(2):
            items = await _search_amazon_once(query, domain)
            if items is not None:
                return items
            await asyncio.sleep(1.5 + attempt)      # a refused or empty page: one more try after a pause
    return []


async def _search_amazon_once(query: str, domain: str) -> Optional[List[Dict[str, Any]]]:
    """The search page's cards, or None when the page was not served (so the caller may retry)."""

    encoded_query = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.{domain}/s?k={encoded_query}"

    headers = {
        "User-Agent": DESKTOP_USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    # Pin the currency only where the store's default is known; other Amazon sites keep their own.
    cookies = {"i18n-prefs": {"amazon.com": "USD", "amazon.in": "INR"}[domain], "lc-main": "en_US"} if domain in ("amazon.com", "amazon.in") else {}

    try:
        async with AsyncSession(impersonate=CHROME_TARGET, cookies=cookies) as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text or "api-services-support@amazon" in r.text[:200000]:
                return None

            soup = BeautifulSoup(r.text, "lxml")
            items = []
            dp_links = soup.find_all("a", href=re.compile(r"/dp/([A-Z0-9]{10})"))
            seen_asins = set()

            for a in dp_links:
                m = re.search(r"/dp/([A-Z0-9]{10})", a["href"])
                if not m:
                    continue
                asin = m.group(1)
                if asin in seen_asins:
                    continue

                card = a
                for _ in range(6):
                    if card.parent and card.parent.name not in ["body", "html"]:
                        card = card.parent

                title_el = card.select_one("h2 a span, h2 span, a span.a-text-normal, a.a-link-normal[title], img.s-image")
                price_el = card.select_one("span.a-price:not(.a-text-price) span.a-offscreen, span.a-price span.a-offscreen")
                orig_price_el = card.select_one("span.a-price.a-text-price span.a-offscreen")
                img_el = card.select_one("img.s-image, img")
                rating_el = card.select_one("span.a-icon-alt")
                reviews_el = card.select_one("span.a-size-base.s-underline-text")

                title = ""
                if title_el:
                    if title_el.name == "img":
                        title = title_el.get("alt", "")
                    else:
                        title = title_el.get_text(strip=True)
                if not title and a.get_text(strip=True):
                    title = a.get_text(strip=True)

                if not title or not price_el or len(title) < 5:
                    continue

                p_text = price_el.get_text(strip=True)
                price = parse_numeric_price(p_text)
                if not price or price <= 0:
                    continue

                curr = _amazon_card_currency(domain, p_text)

                orig_price = parse_numeric_price(orig_price_el.get_text(strip=True)) if orig_price_el else None
                if not orig_price:
                    strike_el = card.select_one("span.a-text-strike, span[data-a-strike='true']")
                    if strike_el:
                        orig_price = parse_numeric_price(strike_el.get_text(strip=True))

                # Sanitize original price (e.g. handle Amazon India lakh comma / decimal artifacts)
                if orig_price and price:
                    if orig_price > price * 3:
                        if round(orig_price / 100, 2) >= price:
                            orig_price = round(orig_price / 100, 2)
                        else:
                            orig_price = price
                    elif orig_price < price:
                        orig_price = price

                # Check stock status
                card_str = card.get_text(strip=True).lower()
                in_stock = not ("currently unavailable" in card_str or "out of stock" in card_str or "temporarily out of stock" in card_str)

                pdp_url = f"https://www.{domain}/dp/{asin}"
                img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                rating = None
                if rating_el:
                    m_r = re.search(r"([\d.]+)\s+out of", rating_el.get_text(strip=True))
                    if m_r:
                        try:
                            rating = float(m_r.group(1))
                        except ValueError:
                            pass

                review_count = None
                if reviews_el:
                    m_c = re.search(r"([\d,]+)", reviews_el.get_text(strip=True))
                    if m_c:
                        try:
                            review_count = int(m_c.group(1).replace(",", ""))
                        except ValueError:
                            pass

                seen_asins.add(asin)
                store_display = "Amazon US" if domain == "amazon.com" else ("Amazon India" if domain == "amazon.in" else f"Amazon ({domain})")

                items.append({
                    "title": title,
                    "price": price,
                    "original_price": orig_price,
                    "currency": curr,
                    "url": pdp_url,
                    "image_url": img_url,
                    "store_name": store_display,
                    "domain": domain,
                    "sku": asin,
                    "rating": rating,
                    "review_count": review_count,
                    "in_stock": in_stock,
                })

            return items
    except Exception as e:
        logger.debug(f"Amazon search error for '{query}': {e}")
        return None


async def search_flipkart_live(query: str) -> List[Dict[str, Any]]:
    if not query:
        return []

    encoded_query = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.flipkart.com/search?q={encoded_query}"

    headers = {
        "User-Agent": DESKTOP_USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with AsyncSession(impersonate=CHROME_TARGET) as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text:
                return []

            soup = BeautifulSoup(r.text, "lxml")
            items = []
            cards = soup.select("div[data-id]")

            for c in cards[:10]:
                data_id = c.get("data-id", "")
                t_el = c.select_one("div.RG5Slk, div.KzDlHZ, div._4rR01T, a.wjcEIp, a.s1Q9rs, a.IRpwTa")
                p_el = c.select_one("div.hZ3P6w, div.Nx9bqj, div._30jeq3, div.hl05eU, div.Nx9bqj.CxhGGd")
                orig_p_el = c.select_one("div.kRYCnD, div.yRaY8j, div._3I9_wc, div._25b18c strike, div.yRaY8j.A68aAq, strike")
                a_el = c.select_one("a.k7wcnx, a.CGtC5Q, a.wjcEIp, a._1fQZEK, a[href*='/p/']")
                img_el = c.select_one("img.UCc1lI, img.DByuf4, img._396cs4, img")
                rating_el = c.select_one("div.MKiFS6, div._3LWZlK")

                title = ""
                if t_el:
                    title = t_el.get_text(strip=True)
                elif img_el and img_el.get("alt"):
                    title = img_el.get("alt", "")

                title = title.replace("Add to Compare", "").strip()

                if not title or not p_el:
                    continue

                price = parse_numeric_price(p_el.get_text(strip=True))
                if not price or price <= 0:
                    continue

                orig_price = parse_numeric_price(orig_p_el.get_text(strip=True)) if orig_p_el else None
                if orig_price and price:
                    if orig_price > price * 3:
                        if round(orig_price / 100, 2) >= price:
                            orig_price = round(orig_price / 100, 2)
                        else:
                            orig_price = price
                    elif orig_price < price:
                        orig_price = price

                # Check stock status on card
                card_text = c.get_text(strip=True).lower()
                in_stock = not ("notify me" in card_text or "out of stock" in card_text or "sold out" in card_text or "currently unavailable" in card_text)

                href = a_el.get("href", "") if a_el else ""
                if href and not href.startswith("http"):
                    href = f"https://www.flipkart.com{href}"

                img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                rating = None
                if rating_el:
                    try:
                        rating = float(rating_el.get_text(strip=True))
                    except ValueError:
                        pass

                items.append({
                    "title": title,
                    "price": price,
                    "original_price": orig_price,
                    "currency": "INR",
                    "url": href or search_url,
                    "image_url": img_url,
                    "store_name": "Flipkart",
                    "domain": "flipkart.com",
                    "sku": data_id,
                    "rating": rating,
                    "in_stock": in_stock,
                })

            return items
    except Exception as e:
        logger.debug(f"Flipkart search error for '{query}': {e}")
        return []


async def search_nike_live(query: str, domain: str = "nike.com") -> List[Dict[str, Any]]:
    if not query:
        return []

    encoded_query = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.{domain}/w?q={encoded_query}"

    headers = {
        "User-Agent": DESKTOP_USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with AsyncSession(impersonate=CHROME_TARGET) as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text:
                return []

            soup = BeautifulSoup(r.text, "lxml")
            items = []
            cards = soup.select("div.product-card, div[data-testid='product-card']")

            for card in cards[:8]:
                title_el = card.select_one("div.product-card__title, a.product-card__link-overlay, div[data-testid='product-card__title']")
                price_el = card.select_one("div.product-price, div[data-testid='product-price'], span.is--current-price")
                link_el = card.select_one("a.product-card__link-overlay, a[data-testid='product-card__link-overlay']")
                img_el = card.select_one("img.product-card__hero-image, img")

                if not title_el or not price_el:
                    continue

                title = title_el.get_text(strip=True)
                price = parse_numeric_price(price_el.get_text(strip=True))
                if not price or price <= 0:
                    continue

                href = link_el.get("href", "") if link_el else ""
                img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                items.append({
                    "title": title,
                    "price": price,
                    "currency": "INR" if ".in" in domain else "USD",
                    "url": href or search_url,
                    "image_url": img_url,
                    "store_name": "Nike India" if ".in" in domain else "Nike US",
                    "domain": domain,
                    "sku": "",
                })

            return items
    except Exception as e:
        logger.debug(f"Nike search error for '{query}': {e}")
        return []


async def search_walmart_live(query: str) -> List[Dict[str, Any]]:
    if not query:
        return []

    encoded_query = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.walmart.com/search?q={encoded_query}"

    headers = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with AsyncSession(impersonate="safari17_2_ios") as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text or "Robot or human?" in r.text:
                return []

            soup = BeautifulSoup(r.text, "lxml")
            items = []
            cards = soup.select("div[data-item-id]")

            for card in cards[:10]:
                title_el = card.select_one("span[data-automation-id='product-title'], a span.w_iUH7, h2, a span")
                price_el = card.select_one("span[itemprop='price'], div[data-testid='unified-global-product-price'], [data-testid='ugpp-main-price'], div[data-automation-id='product-price'] span.w_iUH7, div[data-automation-id='product-price']")
                was_el = card.select_one("span[data-automation-id='was-price'], span.strike, div[data-automation-id='was-price']")
                link_el = card.select_one("a[link-identifier], a[href*='/ip/'], a")
                img_el = card.select_one("img[data-testid='productTileImage'], img")

                title = title_el.get_text(strip=True)
                # Strip leading promotional tags like "In 500+ people's carts "
                title = re.sub(r"^In\s+\d+\+?\s+people's\s+carts\s+", "", title, flags=re.I).strip()

                price = None
                orig_price = None

                # 1. Check unified global product price element / aria-label first
                ugpp = card.select_one("[data-testid='unified-global-product-price']")
                if ugpp:
                    aria = ugpp.get("aria-label", "")
                    m_aria = re.search(r"Price\s+\$\s*([\d,]+(?:\.\d{2})?)", aria)
                    if m_aria:
                        price = float(m_aria.group(1).replace(",", ""))

                if not price and price_el:
                    price = parse_numeric_price(price_el.get_text(strip=True))

                if was_el:
                    orig_price = parse_numeric_price(was_el.get_text(strip=True))

                if not price:
                    card_text = card.get_text(separator=" ", strip=True)
                    decimal_prices = re.findall(r"\$\s*([\d,]+\.\d{2})", card_text)
                    if decimal_prices:
                        price = float(decimal_prices[0].replace(",", ""))
                        if not orig_price and len(decimal_prices) > 1 and float(decimal_prices[1].replace(",", "")) > price:
                            orig_price = float(decimal_prices[1].replace(",", ""))
                    else:
                        all_prices = re.findall(r"\$\s*([\d,]+)", card_text)
                        if all_prices:
                            price = float(all_prices[0].replace(",", ""))

                if not price or price <= 0 or price > 20000:
                    continue

                if not orig_price:
                    orig_price = price

                href = _walmart_product_href(link_el.get("href", "") if link_el else "")
                if not href:
                    continue   # sponsored tracking link that does not reveal a product page: not a product we can name

                img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None
                card_text_lower = card.get_text(separator=" ").lower()
                in_stock = not any(k in card_text_lower for k in ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"])
                if card.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
                    in_stock = False

                items.append({
                    "title": title,
                    "price": price,
                    "original_price": orig_price,
                    "currency": "USD",
                    "url": href or search_url,
                    "image_url": img_url,
                    "store_name": "Walmart US",
                    "domain": "walmart.com",
                    "sku": card.get("data-item-id", ""),
                    "in_stock": in_stock,
                })

            return items
    except Exception as e:
        logger.debug(f"Walmart search error for '{query}': {e}")
        return []


async def search_newegg_live(query: str, max_results: int = 10) -> List[Dict[str, Any]]:
    """Live search scraper for Newegg using the high-performance NeweggSolver."""
    if not query:
        return []
    try:
        from app.scraper.newegg_solver import newegg_solver
        return await newegg_solver.search_newegg_live(query, max_results=max_results)
    except Exception as e:
        logger.debug(f"Newegg search error for '{query}': {e}")
        return []


async def search_bhphoto_live(query: str) -> List[Dict[str, Any]]:
    if not query:
        return []

    encoded_query = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.bhphotovideo.com/c/search?Ntt={encoded_query}"

    headers = {
        "User-Agent": DESKTOP_USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        async with AsyncSession(impersonate=CHROME_TARGET) as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text:
                return []

            soup = BeautifulSoup(r.text, "lxml")
            items = []
            cards = soup.select("div[data-selenium='miniProductPage']")

            for card in cards[:6]:
                title_el = card.select_one("span[data-selenium='miniProductPageName'], a[data-selenium='miniProductPageProductNameLink'], a[data-selenium='miniProductPageTitleLink']")
                link_el = card.select_one("a[data-selenium='miniProductPageProductNameLink'], a[data-selenium='miniProductPageTitleLink']")
                img_el = card.select_one("img[data-selenium='miniProductPageImg'], img")

                # The price is split in two nodes: "$799" and the superscript cents "99".
                whole_el = card.select_one("[data-selenium='uppedDecimalPriceFirst']")
                cents_el = card.select_one("[data-selenium='uppedDecimalPriceSecond']")
                price_el = card.select_one("span[data-selenium='uppedDecimalPriceString'], span[data-selenium='price']")
                if not title_el or not (whole_el or price_el):
                    continue

                title = title_el.get_text(strip=True)
                if whole_el:
                    cents = re.sub(r"\D", "", cents_el.get_text()) if cents_el else ""
                    price = parse_numeric_price(f"{whole_el.get_text(strip=True)}.{cents or '00'}")
                else:
                    price = parse_numeric_price(price_el.get_text(strip=True))
                if not price or price <= 0:
                    continue

                # Stock: only what the card states; a card that says nothing is not treated as unavailable.
                stock_el = card.select_one("[data-selenium='stockStatus'], [data-selenium='stockInfo']")
                stock_text = stock_el.get_text(" ", strip=True).lower() if stock_el else ""
                in_stock = not any(k in stock_text for k in ("out of stock", "unavailable", "discontinued", "backorder", "sold out", "notify"))

                href = link_el.get("href", "") if link_el else ""
                if href and not href.startswith("http"):
                    href = f"https://www.bhphotovideo.com{href}"

                img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                items.append({
                    "title": title,
                    "price": price,
                    "currency": "USD",
                    "url": href or search_url,
                    "image_url": img_url,
                    "store_name": "B&H Photo US",
                    "domain": "bhphotovideo.com",
                    "sku": "",
                    "in_stock": in_stock,
                })

            return items
    except Exception as e:
        logger.debug(f"B&H Photo search error for '{query}': {e}")
        return []

# ── Stores' own public search endpoints (first-party, normal requests) ────────────────────────────────────────────────
_PLATFORM_SEARCH_ABSENT: Dict[str, float] = {}   # domain -> time of a "no such endpoint" (404 / 410) answer
_PLATFORM_SEARCH_TTL = 6 * 3600.0

# ── Persisted capability map: which kind of store each domain is, so only the matching endpoint is probed ─────────────
STORE_CAPABILITY_TTL_SECONDS = 7 * 86400.0
_CAPABILITY_WALLED_TTL_SECONDS = 86400.0           # a 403 wall is re-checked daily: it is often a passing rate limit
STORE_PLATFORMS = ("shopify", "woo", "magento", "html", "js_only", "walled")
_CAPS: Optional[Dict[str, Dict[str, Any]]] = None
_CAPS_DIRTY = False
_CAPS_PATH_OVERRIDE: Optional[str] = None


def _caps_path() -> str:
    if _CAPS_PATH_OVERRIDE:
        return _CAPS_PATH_OVERRIDE
    from app.core.config import settings
    return settings.data_path("store_capabilities.json")


def _caps_load() -> Dict[str, Dict[str, Any]]:
    global _CAPS
    if _CAPS is None:
        _CAPS = {}
        try:
            with open(_caps_path(), "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                _CAPS = {d: e for d, e in raw.items() if isinstance(e, dict) and e.get("platform") in STORE_PLATFORMS and isinstance(e.get("checked_at"), (int, float))}
        except FileNotFoundError:
            pass
        except Exception as exc:
            logger.debug(f"[Capabilities] unreadable map, starting empty: {type(exc).__name__}")
    return _CAPS


def store_capability(domain: str) -> Optional[str]:
    """The platform last seen for `domain` (shopify|woo|magento|html|js_only|walled), or None when unknown or older than the TTL."""
    entry = _caps_load().get((domain or "").lower())
    if not entry:
        return None
    ttl = _CAPABILITY_WALLED_TTL_SECONDS if entry["platform"] == "walled" else STORE_CAPABILITY_TTL_SECONDS
    return entry["platform"] if time.time() - entry["checked_at"] < ttl else None


def _caps_set(domain: str, platform: str) -> None:
    global _CAPS_DIRTY
    if platform not in STORE_PLATFORMS or not domain:
        return
    caps = _caps_load()
    prev = caps.get(domain.lower())
    # re-confirming the same platform only refreshes the clock; the file is rewritten at the end of a sweep, not per store
    caps[domain.lower()] = {"platform": platform, "checked_at": time.time()}
    if not prev or prev.get("platform") != platform or time.time() - prev.get("checked_at", 0) > 3600:
        _CAPS_DIRTY = True


def flush_store_capabilities() -> bool:
    """Writes the map atomically (temp file in the same folder, then replace). True when a file was written."""
    global _CAPS_DIRTY
    if not _CAPS_DIRTY or _CAPS is None:
        return False
    path = _caps_path()
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(_CAPS, fh, separators=(",", ":"), sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        _CAPS_DIRTY = False
        return True
    except Exception as exc:
        logger.debug(f"[Capabilities] could not save: {type(exc).__name__}: {exc}")
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


async def _platform_search_one(session, domain: str, query: str) -> List[Dict[str, Any]]:
    """
    WooCommerce Store API `?search=` and Shopify predictive `search/suggest.json`: both are the endpoints the store's own search box calls. A store whose platform is
    already known (capability map) is asked through that one endpoint only. Only a 404 / 410 from every endpoint tried marks the store as having none (6 h);
    a timeout or other transient failure never does.
    """
    if time.monotonic() - _PLATFORM_SEARCH_ABSENT.get(domain, -1e9) < _PLATFORM_SEARCH_TTL:
        return []
    cap = store_capability(domain)
    if cap in ("html", "magento", "js_only", "walled"):
        return []
    base = f"https://{domain}"
    q = urllib.parse.quote_plus(query)
    items: List[Dict[str, Any]] = []
    statuses: List[int] = []
    errored = False
    if cap in (None, "woo"):
        try:
            r = await session.get(f"{base}/wp-json/wc/store/v1/products?search={q}&per_page=6", timeout=7, headers={"Accept": "application/json"})
            statuses.append(r.status_code)
            if r.status_code == 200 and r.text.lstrip().startswith("["):
                _caps_set(domain, "woo")
                for it in r.json()[:6]:
                    prices = it.get("prices") or {}
                    try:
                        minor = int(prices.get("currency_minor_unit"))
                        price = int(str(prices.get("price") or "")) / (10 ** minor)
                    except (TypeError, ValueError):
                        continue
                    rng = prices.get("price_range")
                    if price <= 0 or not prices.get("currency_code") or (isinstance(rng, dict) and rng.get("min_amount") != rng.get("max_amount")):
                        continue
                    images = [i.get("src") for i in (it.get("images") or []) if isinstance(i, dict) and i.get("src")]
                    items.append({
                        "title": re.sub(r"<[^>]+>", "", str(it.get("name") or "")).strip(), "price": round(price, minor), "currency": str(prices["currency_code"]).upper(),
                        "url": it.get("permalink") or "", "image_url": images[0] if images else None, "domain": domain, "store_name": domain,
                        "in_stock": bool(it.get("is_in_stock", True)),
                    })
                return items
        except Exception as exc:
            errored = True
            logger.debug(f"[PlatformSearch] {domain} (woo): {type(exc).__name__}: {exc}")
    if cap in (None, "shopify"):
        try:
            r = await session.get(f"{base}/search/suggest.json?q={q}&resources[type]=product&resources[limit]=6", timeout=7, headers={"Accept": "application/json"})
            statuses.append(r.status_code)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                _caps_set(domain, "shopify")
                products = (((r.json().get("resources") or {}).get("results") or {}).get("products")) or []
                if products:
                    cart = await session.get(f"{base}/cart.js", timeout=7, headers={"Accept": "application/json"})
                    currency = (cart.json().get("currency") or "").upper() if cart.status_code == 200 and cart.text.lstrip().startswith("{") else ""
                    if re.match(r"^[A-Z]{3}$", currency):
                        for it in products[:6]:
                            price = parse_numeric_price(str(it.get("price") or ""))
                            path = it.get("url") or ""
                            if price and price > 0 and path:
                                items.append({
                                    "title": str(it.get("title") or "").strip(), "price": price, "currency": currency, "url": base + path.split("?")[0],
                                    "image_url": it.get("image") or None, "domain": domain, "store_name": domain, "in_stock": bool(it.get("available", True)),
                                })
                return items
        except Exception as exc:
            errored = True
            logger.debug(f"[PlatformSearch] {domain} (shopify): {type(exc).__name__}: {exc}")
    if not errored and statuses:
        if all(s in (404, 410) for s in statuses):
            _PLATFORM_SEARCH_ABSENT[domain] = time.monotonic()
            if cap is None:
                _caps_set(domain, "html")      # neither platform endpoint exists: an ordinary storefront, reached through its search page
        elif all(s == 403 for s in statuses):
            _caps_set(domain, "walled")        # refused outright: not worked around
    return items


_GENERIC_SEARCH_PATHS = ("/search?q={q}", "/?s={q}&post_type=product", "/catalogsearch/result/?q={q}", "/search/?q={q}")
_GENERIC_SEARCH_ABSENT: Dict[str, float] = {}
SWEEP_DEADLINE_SECONDS = 420.0
# A store with an unknown platform may need the Woo probe, the Shopify probe (+ cart.js) and up to three search pages in a row (~45 s worst case); a store whose
# platform is known needs one endpoint. Amazon sites wait behind the two-page Amazon gate, so they get longer.
SWEEP_STORE_BUDGET_SECONDS = 50.0
SWEEP_STORE_BUDGET_KNOWN_SECONDS = 25.0
SWEEP_STORE_BUDGET_AMAZON_SECONDS = 100.0


def _store_budget(domain: str) -> float:
    if "amazon." in domain:
        return SWEEP_STORE_BUDGET_AMAZON_SECONDS
    return SWEEP_STORE_BUDGET_KNOWN_SECONDS if store_capability(domain) else SWEEP_STORE_BUDGET_SECONDS


def _same_site(host: str, domain: str) -> bool:
    strip = lambda h: (h or "").lower().removeprefix("www.")  # noqa: E731
    return strip(host) == strip(domain) or strip(host).endswith("." + strip(domain))


async def _generic_search_one(session, domain: str, query: str, max_hits: int = 3) -> List[Dict[str, Any]]:
    """
    A store that is neither Shopify nor WooCommerce: open its own search page (the one its search box leads to) and keep the product links whose text names this
    product. No price is guessed from a result card: the product page is opened and read afterwards (discovery verification), so these candidates carry none.
    Only 404 / 410 on every page tried marks the store as having no search page (6 h); timeouts and other failures do not.
    """
    from app.services.store_registry import is_genuine_product_pdp_url, find_store_by_domain
    if time.monotonic() - _GENERIC_SEARCH_ABSENT.get(domain, -1e9) < _PLATFORM_SEARCH_TTL:
        return []
    cap = store_capability(domain)
    if cap in ("js_only", "walled", "shopify", "woo"):
        return []
    templates = tuple(t for t in _GENERIC_SEARCH_PATHS if "catalogsearch" in t) if cap == "magento" else _GENERIC_SEARCH_PATHS
    meta = find_store_by_domain(domain) or {}
    tries = 0
    reached = False
    statuses: List[int] = []
    errored = False
    shell_pages = 0
    for template in templates:
        if tries >= 3:
            break
        tries += 1
        try:
            r = await session.get(f"https://{domain}{template.format(q=urllib.parse.quote_plus(query))}", timeout=8, allow_redirects=True,
                                  headers={"Accept": "text/html,application/xhtml+xml"})
        except Exception as exc:
            errored = True
            logger.debug(f"[GenericSearch] {domain}: {type(exc).__name__}")
            continue
        statuses.append(r.status_code)
        if r.status_code != 200 or len(r.text or "") < 2000:
            continue
        reached = True
        soup = BeautifulSoup(r.text, "lxml")
        found: Dict[str, Tuple[float, str, Optional[str]]] = {}
        anchors = soup.select("a[href]")
        for a in anchors:
            img = a.find("img")
            text = (a.get_text(" ", strip=True) or a.get("title") or (img.get("alt") if img else "") or "").strip()
            if len(text) < 8:
                continue
            url = urllib.parse.urljoin(str(r.url), a["href"]).split("#")[0]
            if not _same_site(urllib.parse.urlparse(url).netloc, domain) or not is_genuine_product_pdp_url(url):
                continue
            score, ok = calculate_advanced_title_similarity(query, text)
            if not ok or score < 0.5:
                continue
            src = (img.get("src") or img.get("data-src")) if img else None
            if url not in found or score > found[url][0]:
                found[url] = (score, text, urllib.parse.urljoin(url, src) if src else None)
        if found:
            _caps_set(domain, "magento" if "catalogsearch" in template else "html")
            best = sorted(found.items(), key=lambda kv: -kv[1][0])[:max_hits]
            return [{
                "title": text, "price": None, "currency": infer_currency_from_domain_or_text(domain, "") or "USD", "url": url, "image_url": image,
                "domain": domain, "store_name": meta.get("name") or domain, "in_stock": True,
            } for url, (score, text, image) in best]
        if len(anchors) < 8 and len(soup.find_all("script")) >= 3:
            shell_pages += 1       # a near-empty page driven by script: results are drawn by JavaScript
    if shell_pages and shell_pages == sum(1 for s in statuses if s == 200):
        _caps_set(domain, "js_only")
    elif not reached and not errored and statuses and all(s in (404, 410) for s in statuses):
        _GENERIC_SEARCH_ABSENT[domain] = time.monotonic()
    elif not reached and not errored and statuses and all(s == 403 for s in statuses):
        _caps_set(domain, "walled")
    return []


def _dedicated_search(domain: str, query: str):
    """The existing first-party searcher for stores that have one (a coroutine), else None."""
    if domain.startswith("amazon."):
        return search_amazon_live(query, domain)
    if domain == "walmart.com":
        return search_walmart_live(query)
    if domain == "flipkart.com":
        return search_flipkart_live(query)
    if domain == "newegg.com":
        return search_newegg_live(query)
    if domain == "bhphotovideo.com":
        return search_bhphoto_live(query)
    return None


async def search_platform_stores_live(
    query: str, domains: List[str], concurrency: int = 64, on_progress: Optional[Callable[[Dict[str, Any]], None]] = None, deadline: float = SWEEP_DEADLINE_SECONDS,
    partial_out: Optional[List[Dict[str, Any]]] = None, already_searched: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Asks every store in `domains` to search itself, with no store left out. Stores with a dedicated searcher (Amazon sites, Walmart, Flipkart, Newegg, B&H) use it
    (Amazon behind its two-at-a-time gate), unless they are in `already_searched` (another source in the same discovery has asked them: they count as swept without
    a second request). WooCommerce and Shopify stores answer through the endpoint their own search box calls (prices are the store's own); every other store is
    asked through its search page. Each finished store is reported through `on_progress` as a `stores_progress` event, so the dashboard shows the real count.
    Whatever was found when `deadline` seconds have passed is returned (and left in `partial_out`).
    """
    if not query or not domains:
        return []
    gate = asyncio.Semaphore(concurrency)
    results: List[Dict[str, Any]] = partial_out if partial_out is not None else []
    total = len(domains)
    done = 0
    answered = 0       # stores that have some kind of search we could use
    skip = {d.lower() for d in (already_searched or ())}

    def finish(domain: str, hits: List[Dict[str, Any]], searchable: bool) -> None:
        nonlocal done, answered
        results.extend(hits)
        done += 1
        if hits or searchable:
            answered += 1
        if on_progress:
            on_progress({"type": "stores_progress", "done": done, "total": total, "domain": domain, "hits": len(hits)})

    async def one(session, domain: str):
        if domain.lower() in skip:
            finish(domain, [], True)
            return
        hits: List[Dict[str, Any]] = []
        try:
            dedicated = _dedicated_search(domain, query)
            if dedicated is not None:
                hits = list(await asyncio.wait_for(dedicated, _store_budget(domain)) or [])
            else:
                async with gate:
                    async def ask() -> List[Dict[str, Any]]:
                        cap = store_capability(domain)
                        if cap in ("walled", "js_only"):
                            return []
                        found: List[Dict[str, Any]] = []
                        if cap in (None, "shopify", "woo"):
                            found = await _platform_search_one(session, domain, query)
                        if found or store_capability(domain) in ("shopify", "woo"):
                            return found
                        if cap in ("html", "magento") or time.monotonic() - _PLATFORM_SEARCH_ABSENT.get(domain, -1e9) < _PLATFORM_SEARCH_TTL:
                            found = await _generic_search_one(session, domain, query)
                        return found
                    hits = await asyncio.wait_for(ask(), _store_budget(domain))
        except Exception as exc:
            logger.debug(f"[Sweep] {domain}: {type(exc).__name__}")
        now = time.monotonic()
        no_search = (now - _PLATFORM_SEARCH_ABSENT.get(domain, -1e9) < _PLATFORM_SEARCH_TTL and now - _GENERIC_SEARCH_ABSENT.get(domain, -1e9) < _PLATFORM_SEARCH_TTL) \
            or store_capability(domain) in ("walled", "js_only")
        finish(domain, hits, not no_search)

    async with AsyncSession(impersonate=CHROME_TARGET) as session:
        tasks = [asyncio.ensure_future(one(session, d)) for d in domains]
        try:
            await asyncio.wait(tasks, timeout=deadline)
        finally:
            for t in tasks:
                if not t.done():
                    t.cancel()
            flush_store_capabilities()
    if on_progress:
        on_progress({"type": "scope", "registered": total, "searchable": answered, "without_search": max(0, total - answered)})
    return results


async def search_meta_stores_live(
    query: str,
    target_title: str = "",
    category: Optional[str] = None,
    brand: Optional[str] = None,
    telemetry_collector: Optional[Dict[str, Any]] = None,
    partial_out: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Scans dynamically across the entire 850+ registered global and regional stores via multi-engine meta-crawler.
    Uses dynamic vertical clustering to route queries across all relevant retailers in the catalog,
    complemented by unconstrained organic product crawls to discover long-tail store listings.
    """
    from app.services.store_registry import (
        find_store_by_domain,
        extract_domain_from_url,
        infer_verticals_from_product,
        get_stores_for_verticals,
        is_genuine_product_pdp_url,
        CANONICAL_STORES,
    )
    clean_q = query.strip()
    match_title = target_title.strip() or clean_q
    headers = {
        "User-Agent": DESKTOP_USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    
    # 1. Infer product verticals and extract matching store domains from the 850-store catalog
    verticals = infer_verticals_from_product(match_title, category, brand)
    vertical_stores = get_stores_for_verticals(verticals)
    vertical_domains = [s["domain"] for s in vertical_stores if s.get("domain")]

    # 2. Partition targeted vertical domains and Tier-A/B stores into dynamic site clusters (batches of 6 domains)
    cluster_size = 8
    from app.models.enums import StoreTier
    all_scoped_domains = list(dict.fromkeys(vertical_domains if vertical_domains else [s["domain"] for s in CANONICAL_STORES if s.get("domain")]))




    domain_clusters = [all_scoped_domains[i:i + cluster_size] for i in range(0, len(all_scoped_domains), cluster_size)]

    # 3. Construct targeted meta-crawler queries covering all relevant stores across the 850-store catalog
    meta_queries: List[str] = []
    for cluster in domain_clusters:
        site_str = " OR ".join(f"site:{d}" for d in cluster)
        meta_queries.append(f"{clean_q} {site_str}")

    # Unconstrained organic queries to catch long-tail stores from the 850-catalog that index this product
    meta_queries.append(f'"{clean_q}" price buy online')
    meta_queries.append(f'"{clean_q}" inurl:product OR inurl:p OR inurl:ip OR inurl:dp OR inurl:item')

    # `partial_out` is the caller's list: when this search is cut off by its time limit, what was found so far is still there.
    candidates: List[Dict[str, Any]] = partial_out if partial_out is not None else []
    seen_urls: Set[str] = set()
    concurrency_sem = asyncio.Semaphore(10)

    _ddg_failed = False

    async def _scan_ddg(q_str: str):
        nonlocal _ddg_failed
        if _ddg_failed:
            return
        async with concurrency_sem:
            try:
                ddg_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(q_str)}"
                async with AsyncSession(impersonate=CHROME_TARGET) as s:
                    r = await s.get(ddg_url, headers=headers, timeout=4)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for res in soup.select(".result"):
                            title_a = res.select_one(".result__title a")
                            if not title_a:
                                continue
                            title_text = title_a.get_text(strip=True)
                            raw_href = title_a.get("href", "").strip()
                            m = re.search(r"uddg=([^&]+)", raw_href)
                            target_url = urllib.parse.unquote(m.group(1)) if m else raw_href
                            if not target_url.startswith("http"):
                                continue
                            dom = extract_domain_from_url(target_url)
                            if not dom or target_url in seen_urls:
                                continue
                            store_meta = find_store_by_domain(dom)
                            if not store_meta:
                                continue
                            seen_urls.add(target_url)
                            if not is_store_relevant_for_product(dom, match_title or title_text, category, brand) or not is_genuine_product_pdp_url(target_url):
                                continue

                            # Live PDP price resolution
                            scraped_pdp = None
                            try:
                                from app.scraper.all_850_stores import get_store_config, scrape_dedicated_store_pdp
                                cfg = get_store_config(dom)
                                pdp_headers = {
                                    "User-Agent": random.choice(DESKTOP_USER_AGENTS),
                                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                                    "Accept-Language": "en-US,en;q=0.9",
                                }
                                if "bestbuy.com" in dom:
                                    pdp_headers["Cookie"] = "intl_splash=false; vt=1;"
                                async with AsyncSession(impersonate=cfg.impersonate_profile) as s_pdp:
                                    r_pdp = await s_pdp.get(target_url, headers=pdp_headers, timeout=9, allow_redirects=True)
                                    if r_pdp.status_code == 200 and r_pdp.text:
                                        scraped_pdp = await scrape_dedicated_store_pdp(r_pdp.text, target_url, match_title, brand)
                                        if scraped_pdp and scraped_pdp.in_stock and scraped_pdp.price and scraped_pdp.price > 0:
                                            candidates.append({
                                                "title": scraped_pdp.title or title_text,
                                                "price": scraped_pdp.price,
                                                "original_price": scraped_pdp.original_price,
                                                "currency": scraped_pdp.currency,
                                                "url": target_url,
                                                "store_name": store_meta["name"],
                                                "domain": dom,
                                                "sku": "",
                                                "image_url": scraped_pdp.image_url,
                                                "in_stock": bool(scraped_pdp.in_stock),
                                            })
                            except Exception as e:
                                logger.debug(f"Direct PDP live fetch error for {target_url}: {e}")

                            # Search-engine snippet prices are never used (scraper/trust.py): without a fetched,
                            # validated product page there is no price.
            except Exception as e:
                _ddg_failed = True
                logger.debug(f"DDG scan error for '{q_str}': {e}")

    async def _scan_yahoo(q_str: str):
        async with concurrency_sem:
            try:
                yah_url = f"https://search.yahoo.com/search?p={urllib.parse.quote_plus(q_str)}"
                async with AsyncSession(impersonate=CHROME_TARGET) as s:
                    r = await s.get(yah_url, headers=headers, timeout=9)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for res in soup.select(".algo, li div.compTitle, h3.title, div.relSearch"):
                            title_a = res.select_one("h3 a, a.fz-20, a")
                            if not title_a:
                                title_a = res.find("a", href=lambda h: h and ("/RU=" in h or h.startswith("http")))
                            if not title_a:
                                continue
                            title_text = title_a.get_text(strip=True)
                            raw_href = title_a.get("href", "").strip()
                            m = re.search(r"/RU=([^/]+)/", raw_href)
                            target_url = urllib.parse.unquote(m.group(1)) if m else raw_href
                            if not target_url.startswith("http"):
                                continue
                            dom = extract_domain_from_url(target_url)
                            if not dom or target_url in seen_urls:
                                continue
                            store_meta = find_store_by_domain(dom)
                            if not store_meta:
                                continue
                            seen_urls.add(target_url)
                            if not is_store_relevant_for_product(dom, match_title or title_text, category, brand) or not is_genuine_product_pdp_url(target_url):
                                continue

                            scraped_pdp = None
                            try:
                                from app.scraper.all_850_stores import get_store_config, scrape_dedicated_store_pdp
                                cfg = get_store_config(dom)
                                pdp_headers = {
                                    "User-Agent": random.choice(DESKTOP_USER_AGENTS),
                                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                                    "Accept-Language": "en-US,en;q=0.9",
                                }
                                if "bestbuy.com" in dom:
                                    pdp_headers["Cookie"] = "intl_splash=false; vt=1;"
                                async with AsyncSession(impersonate=cfg.impersonate_profile) as s_pdp:
                                    r_pdp = await s_pdp.get(target_url, headers=pdp_headers, timeout=9, allow_redirects=True)
                                    if r_pdp.status_code == 200 and r_pdp.text:
                                        scraped_pdp = await scrape_dedicated_store_pdp(r_pdp.text, target_url, match_title, brand)
                                        if scraped_pdp and scraped_pdp.in_stock and scraped_pdp.price and scraped_pdp.price > 0:
                                            candidates.append({
                                                "title": scraped_pdp.title or title_text,
                                                "price": scraped_pdp.price,
                                                "original_price": scraped_pdp.original_price,
                                                "currency": scraped_pdp.currency,
                                                "url": target_url,
                                                "store_name": store_meta["name"],
                                                "domain": dom,
                                                "sku": "",
                                                "image_url": scraped_pdp.image_url,
                                                "in_stock": bool(scraped_pdp.in_stock),
                                            })
                            except Exception as e:
                                logger.debug(f"Direct PDP live fetch error for {target_url}: {e}")

                            # Search-engine snippet prices are never used (scraper/trust.py): without a fetched,
                            # validated product page there is no price.
            except Exception as e:
                logger.debug(f"Yahoo scan error for '{q_str}': {e}")

    async def _scan_bing(q_str: str):
        async with concurrency_sem:
            try:
                bing_url = f"https://www.bing.com/search?q={urllib.parse.quote_plus(q_str)}"
                async with AsyncSession(impersonate=CHROME_TARGET) as s:
                    r = await s.get(bing_url, headers=headers, timeout=9)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for res in soup.select("li.b_algo"):
                            title_a = res.select_one("h2 a")
                            if not title_a:
                                continue
                            title_text = title_a.get_text(strip=True)
                            target_url = title_a.get("href", "").strip()
                            if "bing.com/ck/a" in target_url:
                                m_u = re.search(r"[?&]u=a1([^&]+)", target_url)
                                if m_u:
                                    try:
                                        import base64
                                        b64_str = m_u.group(1)
                                        b64_str += "=" * ((4 - len(b64_str) % 4) % 4)
                                        dec = base64.b64decode(b64_str).decode("utf-8", errors="ignore")
                                        if dec.startswith("http"):
                                            target_url = dec
                                    except Exception:
                                        pass
                            if not target_url.startswith("http") or "bing.com" in target_url:
                                continue
                            dom = extract_domain_from_url(target_url)
                            if not dom or target_url in seen_urls:
                                continue
                            store_meta = find_store_by_domain(dom)
                            if not store_meta:
                                continue
                            seen_urls.add(target_url)
                            if not is_store_relevant_for_product(dom, match_title or title_text, category, brand) or not is_genuine_product_pdp_url(target_url):
                                continue

                            scraped_pdp = None
                            try:
                                from app.scraper.all_850_stores import get_store_config, scrape_dedicated_store_pdp
                                cfg = get_store_config(dom)
                                pdp_headers = {
                                    "User-Agent": random.choice(DESKTOP_USER_AGENTS),
                                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                                    "Accept-Language": "en-US,en;q=0.9",
                                }
                                async with AsyncSession(impersonate=cfg.impersonate_profile) as s_pdp:
                                    r_pdp = await s_pdp.get(target_url, headers=pdp_headers, timeout=9, allow_redirects=True)
                                    if r_pdp.status_code == 200 and r_pdp.text:
                                        scraped_pdp = await scrape_dedicated_store_pdp(r_pdp.text, target_url, match_title, brand)
                                        if scraped_pdp and scraped_pdp.in_stock and scraped_pdp.price and scraped_pdp.price > 0:
                                            candidates.append({
                                                "title": scraped_pdp.title or title_text,
                                                "price": scraped_pdp.price,
                                                "original_price": scraped_pdp.original_price,
                                                "currency": scraped_pdp.currency,
                                                "url": target_url,
                                                "store_name": store_meta["name"],
                                                "domain": dom,
                                                "sku": "",
                                                "image_url": scraped_pdp.image_url,
                                                "in_stock": bool(scraped_pdp.in_stock),
                                            })
                            except Exception as e:
                                logger.debug(f"Bing direct PDP live fetch error for {target_url}: {e}")

                            # Search-engine snippet prices are never used (scraper/trust.py): without a fetched,
                            # validated product page there is no price.
            except Exception as e:
                logger.debug(f"Bing scan error for '{q_str}': {e}")

    scan_tasks = []
    for q_meta in meta_queries:
        scan_tasks.append(_scan_ddg(q_meta))
        scan_tasks.append(_scan_yahoo(q_meta))
    for q_meta in meta_queries:
        scan_tasks.append(_scan_bing(q_meta))

    await asyncio.gather(*scan_tasks, return_exceptions=True)

    if telemetry_collector is not None:
        telemetry_collector.update({
            "total_catalog_stores": len(CANONICAL_STORES),
            "verticals_targeted": [v.value.replace("_", " ").title() for v in verticals],
            "stores_in_scope": len(vertical_stores),
            "stores_scanned_count": len(vertical_stores),
            "candidates_evaluated": len(seen_urls),
        })

    return candidates



# Stores that answer a server's search request with 403 / a challenge page. They are not worked around: the user opens the search in their own
# browser and the extension reads the product page they open.
WALLED_STORE_SEARCHES = (
    ("Newegg", "newegg", "https://www.newegg.com/p/pl?d={q}"),
    ("Micro Center", "microcenter", "https://www.microcenter.com/search/search_results.aspx?Ntt={q}"),
    ("Amazon UK", None, "https://www.amazon.co.uk/s?k={q}"),
)
DISCOVERY_TIME_BUDGET_SECONDS = 120.0   # checked between queries; time spent inside an all-stores sweep is not counted against it
LITE_SWEEP_DEADLINE_SECONDS = 90.0      # later queries (model number, GTIN...) ask the stores known to answer a JSON search (Shopify / Woo) again
# Stores asked by their own dedicated source in every discovery (named below); the sweep counts them as swept without a second request.
_NAMED_SOURCE_DOMAINS = {"amazon.com", "amazon.in", "amazon.co.uk", "amazon.ca", "amazon.de", "walmart.com", "newegg.com", "flipkart.com", "bhphotovideo.com", "nike.com"}
_SEARCH_TASK_TIMEOUT_SECONDS = 70.0


async def _bounded(coro, partial: Optional[List[Dict[str, Any]]] = None, timeout: Optional[float] = None):
    """One slow store search must not hold the whole discovery: it is abandoned after a minute, and what it had found by then (`partial`) is kept."""
    try:
        return await asyncio.wait_for(coro, timeout or _SEARCH_TASK_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        return list(partial) if partial else []


def _asin_of(url: str) -> Optional[str]:
    m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", url or "")
    return m.group(1) if m else None


def _rank(item: Dict[str, Any]) -> Tuple[int, float]:
    return (1 if item.get("_known_asin") else 0, item.get("similarity_score", 0))


def _add_asin_probes(best_by_domain: Dict[str, Dict[str, Any]], known_asins: Optional[Set[str]], match_against: str, registry_domains: List[str],
                     on_progress: Optional[Callable[[Dict[str, Any]], None]] = None) -> int:
    """
    An Amazon listing's ASIN is shared by Amazon's marketplaces: for every registered Amazon site that produced no candidate, `amazon.<tld>/dp/<ASIN>` becomes a
    candidate with no price. It is stored only if that product page is opened and read afterwards (discovery verification), exactly like a search-page link.
    """
    asin, title = None, match_against
    for dom, item in best_by_domain.items():
        if dom.startswith("amazon.") and _asin_of(item.get("url", "")):
            asin, title = _asin_of(item["url"]), item.get("title") or match_against
            break
    if not asin and known_asins:
        asin = sorted(known_asins)[0]
    if not asin:
        return 0
    added = 0
    for dom in registry_domains:
        if not dom.startswith("amazon.") or dom in best_by_domain:
            continue
        best_by_domain[dom] = {
            "title": title, "price": None, "currency": infer_currency_from_domain_or_text(dom, "") or "USD", "url": f"https://www.{dom}/dp/{asin}",
            "image_url": None, "domain": dom, "store_name": dom, "in_stock": True, "similarity_score": 1.0, "asin_probe": True,
        }
        added += 1
        if on_progress:
            on_progress({"type": "candidate", "store": dom, "domain": dom, "price": None, "currency": None})
    return added


def _search_discovery_enabled() -> bool:
    from app.core.config import settings
    return bool(getattr(settings, "ENABLE_SEARCH_DISCOVERY", False))


async def _search_engine_candidates(query: str, title: str, gtin: Optional[str]) -> List[Dict[str, Any]]:
    from app.services.search_discovery import find_candidates
    return await find_candidates(title or query, gtin)


async def discover_cross_store_listings(
    query: str,
    target_title: str = "",
    min_similarity: float = 0.55,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    return_telemetry: bool = False,
    known_asins: Optional[Set[str]] = None,
    on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
    gtin: Optional[str] = None,
) -> Union[List[Dict[str, Any]], Tuple[List[Dict[str, Any]], Dict[str, Any]]]:
    """
    Executes concurrent live discovery across the entire 850-store ecosystem:
    - Direct live scrapers (Amazon US, IN, UK, Walmart, Flipkart, Nike, B&H Photo, Newegg)
    - Dynamic multi-engine 850-store meta-crawler partitioned across retail verticals
    Filters candidates with product type invariants, brand invariance, and hardware model verification.
    """
    start_time = time.time()
    from app.services.store_registry import CANONICAL_STORES, infer_verticals_from_product, get_stores_for_verticals

    match_against = target_title.strip() or query.strip()
    search_queries = extract_smart_search_queries(match_against, brand)

    best_by_domain: Dict[str, Dict[str, Any]] = {}
    seen_urls: Set[str] = set()
    sources: List[Dict[str, Any]] = []        # what each search source returned in this run (reported to the dashboard as-is)

    inferred_verts = infer_verticals_from_product(match_against, category, brand)
    inferred_stores = get_stores_for_verticals(inferred_verts)
    
    telemetry_data: Dict[str, Any] = {
        "total_catalog_stores": len(CANONICAL_STORES),
        "verticals_targeted": [v.value.replace("_", " ").title() for v in inferred_verts],
        "stores_in_scope": len(inferred_stores),
        "stores_scanned_count": len(inferred_stores),
        "candidates_evaluated": 0,
        "scan_duration_seconds": 0.0,
    }

    swept_stores = False
    sweep_seconds = 0.0       # wall time spent inside sweeps, which have their own deadline
    all_registry_domains: List[str] = []
    for st in CANONICAL_STORES:
        dom_ = (st.get("domain") or "").lower().strip()
        if dom_ and dom_ not in all_registry_domains:
            all_registry_domains.append(dom_)
    for q in search_queries:
        if best_by_domain and time.time() - start_time - sweep_seconds > DISCOVERY_TIME_BUDGET_SECONDS:
            logger.info("Discovery time budget used: stopping with %d store(s) found", len(best_by_domain))
            break
        logger.info(f"Running multi-store discovery query: '{q}' across 850-store ecosystem...")
        meta_partial: List[Dict[str, Any]] = []
        # Every registered store is asked (Amazon sites through the Amazon searcher, the rest through their own search); the ones with a named source below are
        # asked by that source and only counted by the sweep. The first query sweeps all of them; later queries (a model number, a GTIN) sweep again only the
        # stores known to answer a cheap JSON search, so those queries are never left out of the sweep.
        sweep_partial: List[Dict[str, Any]] = []
        do_sweep = True
        full_sweep = not swept_stores
        swept_stores = True
        sweep_domains = all_registry_domains if full_sweep else [d for d in all_registry_domains if store_capability(d) in ("shopify", "woo")]
        sweep_deadline = SWEEP_DEADLINE_SECONDS if full_sweep else LITE_SWEEP_DEADLINE_SECONDS
        named: List[Tuple[str, Any, Optional[List[Dict[str, Any]]]]] = [
            ("Amazon US", search_amazon_live(q, "amazon.com"), None),
            ("Amazon India", search_amazon_live(q, "amazon.in"), None),
            ("Amazon UK", search_amazon_live(q, "amazon.co.uk"), None),
            ("Amazon Canada", search_amazon_live(q, "amazon.ca"), None),
            ("Amazon Germany", search_amazon_live(q, "amazon.de"), None),
            ("Walmart", search_walmart_live(q), None),
            ("Newegg", search_newegg_live(q), None),
            ("Flipkart", search_flipkart_live(q), None),
            ("B&H Photo", search_bhphoto_live(q), None),
            ("Nike", search_nike_live(q, "nike.com"), None),
            *([("Every registered store's own search" if full_sweep else "Shopify/Woo stores, refined query",
                search_platform_stores_live(q, sweep_domains, on_progress=on_progress if full_sweep else None, partial_out=sweep_partial, deadline=sweep_deadline,
                                            already_searched=_NAMED_SOURCE_DOMAINS), sweep_partial)] if do_sweep and sweep_domains else []),
            ("Global 850-Store Meta-Crawler", search_meta_stores_live(q, match_against, category, brand, telemetry_collector=telemetry_data, partial_out=meta_partial), meta_partial),
            # Optional, off by default (settings.ENABLE_SEARCH_DISCOVERY): candidate URLs from a robots-respecting public results page; each must still pass the identity check in cross_store_discovery.
            *([("Search-engine helper (opt-in)", _search_engine_candidates(q, match_against, gtin), None)] if _search_discovery_enabled() else []),
        ]

        def absorb(batch: List[Dict[str, Any]]) -> None:
            for item in batch:
                url = item.get("url", "")
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)

                cand_title = item.get("title", "")
                score, is_valid = calculate_advanced_title_similarity(match_against, cand_title, brand)
                item["similarity_score"] = score

                if is_valid and (score >= min_similarity or score >= 0.40):
                    dom = item.get("domain", "").lower().strip()
                    # Keep the highest similarity candidate per unique store domain
                    # An ASIN already tracked for this product (same ASIN on another Amazon site) is proof of identity: it outranks text similarity.
                    item["_known_asin"] = bool(known_asins and (_asin_of(url) in known_asins))
                    if dom not in best_by_domain or _rank(item) > _rank(best_by_domain[dom]):
                        best_by_domain[dom] = item
                        if on_progress:
                            on_progress({"type": "candidate", "store": item.get("store_name") or dom, "domain": dom, "price": item.get("price"), "currency": item.get("currency")})

        async def run_one(name: str, coro, partial: Optional[List[Dict[str, Any]]], dl: Optional[float] = None) -> None:
            nonlocal sweep_seconds
            began = time.time()
            is_sweep = name.startswith("Every registered") or name.startswith("Shopify/Woo")
            if on_progress:
                on_progress({"type": "searching", "source": name})
            try:
                batch = await _bounded(coro, partial, timeout=((dl if dl else SWEEP_DEADLINE_SECONDS) + 20) if is_sweep else None)
            except Exception as exc:        # one source failing must not stop the others
                logger.debug(f"Discovery source {name} failed: {exc}")
                batch = []
            if not isinstance(batch, list):
                batch = []
            if is_sweep:
                sweep_seconds += time.time() - began
            absorb(batch)
            sources.append({"source": name, "found": len(batch), "seconds": round(time.time() - began, 1)})
            if on_progress:
                on_progress({"type": "search_done", "source": name, "found": len(batch)})

        await asyncio.gather(*(run_one(n, c, pt, sweep_deadline) for n, c, pt in named))
        if full_sweep:
            # what was really asked: every registered store (those with a named source were asked by it)
            telemetry_data["stores_scanned_count"] = telemetry_data["stores_in_scope"] = len(all_registry_domains)

    _add_asin_probes(best_by_domain, known_asins, match_against, all_registry_domains, on_progress)

    candidates = list(best_by_domain.values())
    candidates.sort(key=_rank, reverse=True)
    for item in candidates:
        item.pop("_known_asin", None)

    # A store that answered this run's search is not "walled" any more: only the ones that gave nothing are offered as links for the user's own browser.
    answered = {name for name in (s_["source"] for s_ in sources if s_["found"] > 0)}
    telemetry_data["sources"] = sources
    telemetry_data["sources_searched"] = len(sources)
    telemetry_data["sources_with_results"] = len([s_ for s_ in sources if s_["found"] > 0])
    telemetry_data["check_in_your_browser"] = [
        {"store": name, "url": template.format(q=urllib.parse.quote_plus(search_queries[0] if search_queries else match_against))}
        for name, key, template in WALLED_STORE_SEARCHES
        if name not in answered and (key is None or is_store_relevant_for_product(key, match_against, category, brand))
    ]
    telemetry_data["scan_duration_seconds"] = round(time.time() - start_time, 2)
    telemetry_data["candidates_evaluated"] = max(telemetry_data.get("candidates_evaluated", 0), len(seen_urls))

    if return_telemetry:
        return candidates, telemetry_data
    return candidates

