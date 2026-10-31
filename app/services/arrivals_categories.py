"""Interest categories for New arrivals, from what a store itself published (its product type, tags, vendor-free title words).

A product gets a category only when its own product type / tags / title name one; otherwise it has none and is simply not boosted (never guessed)."""
import re
from typing import Iterable, List, Optional

CATEGORIES = [
    ("fashion", "Fashion and shoes"),
    ("electronics", "Electronics and gaming"),
    ("home", "Home and kitchen"),
    ("beauty", "Beauty and personal care"),
    ("grocery", "Grocery and gourmet"),
    ("toys", "Toys and hobbies"),
    ("sports", "Sports and outdoors"),
    ("books", "Books and stationery"),
    ("pets", "Pets"),
    ("baby", "Baby and kids"),
    ("jewellery", "Jewellery and watches"),
    ("auto", "Cars, bikes and tools"),
    ("garden", "Garden and DIY"),
    ("health", "Health and wellness"),
    ("art", "Art, crafts and music"),
    ("office", "Office and school"),
]
LABELS = dict(CATEGORIES)

# Whole words only, matched against the product type and tags first, then the title.
_WORDS = {
    "jewellery": "jewellery jewelry ring rings necklace bracelet earring earrings watch watches pendant",
    "fashion": "shirt shirts tee t-shirt dress dresses jeans pants trousers shorts skirt jacket coat hoodie sweater sneaker sneakers shoe shoes boots sandals heels bag bags handbag backpack apparel clothing bra leggings socks hat cap scarf",
    "electronics": "phone smartphone laptop notebook tablet headphones earbuds speaker camera monitor gpu cpu processor console xbox playstation nintendo keyboard mouse charger cable router tv television soundbar drone gaming",
    "home": "sofa chair table lamp rug curtain bedding pillow mattress cookware kitchen cutlery blender vacuum furniture decor candle storage towel",
    "beauty": "skincare serum moisturizer moisturiser cleanser shampoo conditioner perfume fragrance cologne makeup lipstick mascara foundation eau toilette deodorant lotion cream",
    "grocery": "coffee tea snack snacks chocolate sauce spice spices honey olive pasta cereal gourmet organic candy wine",
    "toys": "lego toy toys puzzle doll plush figure figurine collectible collectibles board game games model hobby trading cards",
    "sports": "yoga fitness gym running cycling bike camping tent hiking golf tennis football soccer basketball swim swimwear surf ski outdoor",
    "books": "book books novel journal notebook stationery pen pencil planner",
    "pets": "dog cat pet pets puppy kitten leash collar aquarium",
    "baby": "baby infant toddler kids nursery stroller diaper onesie",
    "auto": "car tyre tire motorcycle helmet wrench drill toolbox tools automotive",
    "garden": "garden plant plants seed seeds planter outdoor furniture fertilizer grill barbecue hose lawn",
    "health": "vitamin vitamins supplement protein wellness massage mask thermometer",
    "art": "paint brush canvas craft crafts guitar piano ukulele vinyl",
    "office": "desk office folder printer backpack school lunchbox",
}
_PATTERNS = {k: re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(w) for w in v.split()) + r")(?![a-z0-9])") for k, v in _WORDS.items()}
_ORDER = ["jewellery", "electronics", "toys", "beauty", "pets", "baby", "sports", "garden", "home", "books", "grocery", "health", "art", "auto", "office", "fashion"]


def _first(text: str) -> Optional[str]:
    t = (text or "").lower()
    if not t.strip():
        return None
    for key in _ORDER:
        if _PATTERNS[key].search(t):
            return key
    return None


def classify(title: str = "", product_type: str = "", tags: Iterable[str] = ()) -> Optional[str]:
    """The category the product's own product type or tags name, else the title's words; None when nothing names one."""
    return _first(product_type) or _first(" ".join(tags)) or _first(title)


def valid(ids: Iterable[str]) -> List[str]:
    return [i for i in ids if i in LABELS]
