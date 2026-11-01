"""Who a product is: category / brand from its title, and the manufacturer part number (MPN) that lets two stores' pages be recognised as one product.

Keywords match WHOLE words. Substring matching put the Acer Aspire laptop and a 3-pack of socks into "Appliances" (the keyword "ac" is inside "Acer" and
"3-Pack"), so the same laptop got a different category on each store and was never compared with the product already tracked.
"""
import re
from typing import Optional, Tuple

from app.services.gtin import valid_gtin

_CATEGORY_KEYWORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Footwear", ("shoe", "shoes", "sneaker", "sneakers", "vomero", "air max", "runner", "running", "slides", "cleats", "boots")),
    ("Apparel", ("shirt", "t-shirt", "hoodie", "jacket", "pants", "shorts", "dress", "trousers", "jeans", "apparel", "bra", "leggings", "sock", "socks", "sweater", "coat", "skirt", "underwear", "tee", "hat", "cap")),
    ("Accessories", ("cable", "charger", "adapter", "strap", "case", "cover", "tripod", "screen protector", "power bank")),
    ("Audio", ("headphone", "headphones", "earbuds", "earphone", "soundbar", "speaker", "audio", "microphone")),
    ("Computers", ("laptop", "macbook", "desktop", "gpu", "cpu", "processor", "ram", "ssd", "motherboard", "keyboard", "mouse", "monitor", "notebook", "ryzen", "geforce", "radeon", "rtx", "graphics card", "aspire", "thinkpad", "chromebook")),
    ("Electronics", ("phone", "smartphone", "iphone", "galaxy", "tv", "television", "camera", "smartwatch", "watch", "tablet", "ipad", "console", "xbox", "playstation", "ps5", "smartphones")),
    ("Appliances", ("refrigerator", "microwave", "oven", "vacuum", "air conditioner", "ac", "purifier", "blender", "washer", "air fryer", "fryer", "kettle", "toaster", "cooker", "fridge", "freezer", "fan")),
)
KNOWN_BRANDS: Tuple[str, ...] = (
    "Nike", "Adidas", "Puma", "Apple", "Samsung", "Sony", "Dell", "HP", "Lenovo", "Asus", "Acer", "boAt", "Noise", "Logitech", "Razer", "Bose",
    "Sennheiser", "JBL", "OnePlus", "Xiaomi", "Realme", "Canon", "Nikon", "Microsoft", "LG", "V-Color",
)


def _has_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text) is not None


def infer_category_and_brand(title: str, domain: str = "") -> Tuple[str, Optional[str]]:
    t_lower = (title or "").lower()
    d_lower = (domain or "").lower()
    category = "General"
    for name, words in _CATEGORY_KEYWORDS:
        if any(_has_word(t_lower, w) for w in words):
            category = name
            break
    brand = next((b for b in KNOWN_BRANDS if _has_word(t_lower, b.lower())), None)
    if brand is None:
        # the store's own domain names the brand only as a WHOLE label ("hp.com", "shop.dell.com"): "hp" is inside "bhphotovideo" and "dell" inside "modells"
        labels = {x for x in re.split(r"[.\-]", d_lower) if x}
        brand = next((b for b in KNOWN_BRANDS if b.lower() in labels), None)
    return category, brand


def normalize_mpn(value: Optional[str]) -> Optional[str]:
    """A manufacturer part number as comparable text: upper-case letters and digits only, 6+ characters, at least one of each. A store's own numeric
    id, a barcode or a short model name ("X1") is not an MPN and returns None."""
    if not value:
        return None
    text = re.sub(r"[^A-Z0-9]", "", str(value).upper())
    if len(text) < 6 or len(text) > 40:
        return None
    if not re.search(r"[A-Z]", text) or not re.search(r"[0-9]", text):
        return None
    if valid_gtin(text):
        return None
    return text


def mpn_in_title(mpn: Optional[str], title: Optional[str]) -> bool:
    """True when the (normalised) part number is spelled in the title. Compared on letters and digits only, so 'DUAL-RTX5060TI-16G' matches 'DUAL RTX5060TI 16G'."""
    if not mpn or not title:
        return False
    return mpn in re.sub(r"[^A-Z0-9]", "", title.upper())
