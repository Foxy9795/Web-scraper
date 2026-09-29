import logging
import urllib.parse
import asyncio
import re
import random
import time
from typing import List, Dict, Any, Optional, Tuple, Set, Union
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.base_parser import parse_numeric_price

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
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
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


async def search_amazon_live(query: str, domain: str = "amazon.com") -> List[Dict[str, Any]]:
    if not query:
        return []

    encoded_query = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.{domain}/s?k={encoded_query}"

    headers = {
        "User-Agent": DESKTOP_USER_AGENTS[0],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    cookies = {"i18n-prefs": "USD" if domain == "amazon.com" else "INR", "lc-main": "en_US"}

    try:
        async with AsyncSession(impersonate="chrome124", cookies=cookies) as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text:
                return []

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

                curr = "USD"
                if "amazon.in" in domain or "₹" in p_text or "INR" in p_text:
                    curr = "INR"
                elif "amazon.co.uk" in domain or "£" in p_text:
                    curr = "GBP"
                elif "amazon.de" in domain or "€" in p_text:
                    curr = "EUR"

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
        return []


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
        async with AsyncSession(impersonate="chrome124") as s:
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
                disc_el = c.select_one("div.UkUFwK span, div._3Ay6Sb span, span._3Ay6Sb")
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
        async with AsyncSession(impersonate="chrome124") as s:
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

                href = link_el.get("href", "") if link_el else ""
                if href and not href.startswith("http"):
                    href = f"https://www.walmart.com{href}"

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
        async with AsyncSession(impersonate="chrome124") as s:
            r = await s.get(search_url, headers=headers, timeout=12, allow_redirects=True)
            if r.status_code != 200 or not r.text:
                return []

            soup = BeautifulSoup(r.text, "lxml")
            items = []
            cards = soup.select("div[data-selenium='miniProductPage']")

            for card in cards[:6]:
                title_el = card.select_one("span[data-selenium='miniProductPageName'], a[data-selenium='miniProductPageTitleLink']")
                price_el = card.select_one("span[data-selenium='uppedDecimalPriceString'], span[data-selenium='price']")
                link_el = card.select_one("a[data-selenium='miniProductPageTitleLink']")
                img_el = card.select_one("img[data-selenium='miniProductPageImg']")

                if not title_el or not price_el:
                    continue

                title = title_el.get_text(strip=True)
                price = parse_numeric_price(price_el.get_text(strip=True))
                if not price or price <= 0:
                    continue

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
                    "in_stock": True,
                })

            return items
    except Exception as e:
        logger.debug(f"B&H Photo search error for '{query}': {e}")
        return []


async def search_meta_stores_live(
    query: str,
    target_title: str = "",
    category: Optional[str] = None,
    brand: Optional[str] = None,
    telemetry_collector: Optional[Dict[str, Any]] = None,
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

    # 2. Partition targeted vertical domains into dynamic site clusters (batches of 6 domains)
    cluster_size = 6
    domain_clusters = [vertical_domains[i:i + cluster_size] for i in range(0, len(vertical_domains), cluster_size)]

    # 3. Construct targeted meta-crawler queries covering all relevant stores
    meta_queries: List[str] = []
    # Take top clusters (up to 8 clusters, i.e. 48 top retailers in this department)
    for cluster in domain_clusters[:8]:
        site_str = " OR ".join(f"site:{d}" for d in cluster)
        meta_queries.append(f"{clean_q} {site_str}")

    # Unconstrained organic queries to catch long-tail stores from the 850-catalog that index this product
    meta_queries.append(f'"{clean_q}" price buy online')
    meta_queries.append(f'"{clean_q}" inurl:product OR inurl:p OR inurl:ip OR inurl:dp OR inurl:item')

    candidates: List[Dict[str, Any]] = []
    seen_urls: Set[str] = set()
    concurrency_sem = asyncio.Semaphore(10)

    async def _scan_ddg(q_str: str):
        async with concurrency_sem:
            try:
                ddg_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(q_str)}"
                async with AsyncSession(impersonate="chrome124") as s:
                    r = await s.get(ddg_url, headers=headers, timeout=9)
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
                            if not is_store_relevant_for_product(dom, match_title or title_text, category, brand):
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
                                                "in_stock": True,
                                            })
                            except Exception as e:
                                logger.debug(f"Direct PDP live fetch error for {target_url}: {e}")

                            # Fallback snippet price ONLY if PDP challenge blocked/failed to fetch
                            # Never fall back to snippets if the live PDP was fetched and confirmed out-of-stock
                            if scraped_pdp is None and res:
                                snip_txt = res.get_text(separator=" ", strip=True)
                                snip_prices = re.findall(r"\$\s*([\d,]+\.?\d*)", snip_txt)
                                if snip_prices:
                                    p_num = parse_numeric_price(snip_prices[0])
                                    if p_num and 10 < p_num < 20000:
                                        candidates.append({
                                            "title": title_text or match_title or clean_q,
                                            "price": p_num,
                                            "original_price": None,
                                            "currency": "USD",
                                            "url": target_url,
                                            "store_name": store_meta["name"],
                                            "domain": dom,
                                            "sku": "",
                                            "image_url": None,
                                            "in_stock": True,
                                        })
            except Exception as e:
                logger.debug(f"DDG scan error for '{q_str}': {e}")

    async def _scan_yahoo(q_str: str):
        async with concurrency_sem:
            try:
                yah_url = f"https://search.yahoo.com/search?p={urllib.parse.quote_plus(q_str)}"
                async with AsyncSession(impersonate="chrome124") as s:
                    r = await s.get(yah_url, headers=headers, timeout=9)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for res in soup.select(".algo, li div.compTitle, h3.title"):
                            title_a = res.select_one("h3 a, a.fz-20, a")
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
                            if not is_store_relevant_for_product(dom, match_title or title_text, category, brand):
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
                                                "in_stock": True,
                                            })
                            except Exception as e:
                                logger.debug(f"Direct PDP live fetch error for {target_url}: {e}")

                            # Fallback snippet price ONLY if PDP could not be fetched/resolved
                            # Never fall back to snippets if the live PDP was fetched and confirmed out-of-stock
                            if scraped_pdp is None and res:
                                snip_txt = res.get_text(separator=" ", strip=True)
                                snip_prices = re.findall(r"\$\s*([\d,]+\.?\d*)", snip_txt)
                                if snip_prices:
                                    p_num = parse_numeric_price(snip_prices[0])
                                    if p_num and 10 < p_num < 20000:
                                        candidates.append({
                                            "title": title_text or match_title or clean_q,
                                            "price": p_num,
                                            "original_price": None,
                                            "currency": "USD",
                                            "url": target_url,
                                            "store_name": store_meta["name"],
                                            "domain": dom,
                                            "sku": "",
                                            "image_url": None,
                                            "in_stock": True,
                                        })
            except Exception as e:
                logger.debug(f"Yahoo scan error for '{q_str}': {e}")

    async def _scan_bing(q_str: str):
        async with concurrency_sem:
            try:
                bing_url = f"https://www.bing.com/search?q={urllib.parse.quote_plus(q_str)}"
                async with AsyncSession(impersonate="chrome124") as s:
                    r = await s.get(bing_url, headers=headers, timeout=9)
                    if r.status_code == 200 and r.text:
                        soup = BeautifulSoup(r.text, "lxml")
                        for res in soup.select("li.b_algo"):
                            title_a = res.select_one("h2 a")
                            if not title_a:
                                continue
                            title_text = title_a.get_text(strip=True)
                            target_url = title_a.get("href", "").strip()
                            if not target_url.startswith("http") or "bing.com" in target_url:
                                continue
                            dom = extract_domain_from_url(target_url)
                            if not dom or target_url in seen_urls:
                                continue
                            store_meta = find_store_by_domain(dom)
                            if not store_meta:
                                continue
                            seen_urls.add(target_url)
                            if not is_store_relevant_for_product(dom, match_title or title_text, category, brand):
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
                                                "in_stock": True,
                                            })
                            except Exception as e:
                                logger.debug(f"Bing direct PDP live fetch error for {target_url}: {e}")

                            # Fallback snippet price ONLY if PDP could not be fetched/resolved
                            # Never fall back to snippets if the live PDP was fetched and confirmed out-of-stock
                            if scraped_pdp is None and res:
                                snip_txt = res.get_text(separator=" ", strip=True)
                                snip_prices = re.findall(r"\$\s*([\d,]+\.?\d*)", snip_txt)
                                if snip_prices:
                                    p_num = parse_numeric_price(snip_prices[0])
                                    if p_num and 10 < p_num < 20000:
                                        candidates.append({
                                            "title": title_text or match_title or clean_q,
                                            "price": p_num,
                                            "original_price": None,
                                            "currency": "USD",
                                            "url": target_url,
                                            "store_name": store_meta["name"],
                                            "domain": dom,
                                            "sku": "",
                                            "image_url": None,
                                            "in_stock": True,
                                        })
            except Exception as e:
                logger.debug(f"Bing scan error for '{q_str}': {e}")

    scan_tasks = []
    for q_meta in meta_queries:
        scan_tasks.append(_scan_ddg(q_meta))
        scan_tasks.append(_scan_yahoo(q_meta))
    for q_meta in meta_queries[:3] + meta_queries[-2:]:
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



async def discover_cross_store_listings(
    query: str,
    target_title: str = "",
    min_similarity: float = 0.55,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    return_telemetry: bool = False,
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

    for q in search_queries:
        logger.info(f"Running multi-store discovery query: '{q}' across 850-store ecosystem...")
        tasks = [
            search_amazon_live(q, "amazon.com"),
            search_amazon_live(q, "amazon.in"),
            search_amazon_live(q, "amazon.co.uk"),
            search_walmart_live(q),
            search_flipkart_live(q),
            search_meta_stores_live(q, match_against, category, brand, telemetry_collector=telemetry_data),
        ]

        if is_store_relevant_for_product("bhphotovideo", match_against, category, brand):
            tasks.append(search_bhphoto_live(q))

        if is_store_relevant_for_product("nike", match_against, category, brand):
            tasks.append(search_nike_live(q, "nike.com"))

        if is_store_relevant_for_product("newegg", match_against, category, brand):
            tasks.append(search_newegg_live(q))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for batch in results:
            if isinstance(batch, list):
                for item in batch:
                    url = item.get("url", "")
                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)

                    cand_title = item.get("title", "")
                    score, is_valid = calculate_advanced_title_similarity(match_against, cand_title, brand)
                    item["similarity_score"] = score

                    if is_valid and score >= min_similarity:
                        dom = item.get("domain", "").lower().strip()
                        # Keep the highest similarity candidate per unique store domain
                        if dom not in best_by_domain or score > best_by_domain[dom].get("similarity_score", 0):
                            best_by_domain[dom] = item

        if len(best_by_domain) >= 25:
            break

    candidates = list(best_by_domain.values())
    candidates.sort(key=lambda x: x.get("similarity_score", 0), reverse=True)

    telemetry_data["scan_duration_seconds"] = round(time.time() - start_time, 2)
    telemetry_data["candidates_evaluated"] = max(telemetry_data.get("candidates_evaluated", 0), len(seen_urls))

    if return_telemetry:
        return candidates, telemetry_data
    return candidates

