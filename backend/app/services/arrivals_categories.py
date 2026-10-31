"""Interest categories for New arrivals, from what a store itself published (its product type, tags, vendor-free title words).

A product gets a category only when its own product type / tags / title name one; otherwise it has none and is simply not boosted (never guessed)."""
import re
from functools import lru_cache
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
    "electronics": "phone phones smartphone smartphones iphone ipad ipod macbook airpods smartwatch android oneplus redmi realme xiaomi ssd hdd rtx motherboard gamepad joystick powerbank earphones laptop laptops tablet headphones earbuds speaker camera monitor gpu cpu processor console xbox playstation nintendo keyboard mouse charger cable router tv television soundbar drone gaming",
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


# Musical instruments and pro audio (a mixing console, an XLR cable, a keyboard stand, studio headphones) are NOT consumer electronics: a person who likes phones and gaming does not want them.
_MUSIC_TITLE = re.compile(r"(?<![a-z0-9])(?:mixing console|xlr|mic stand|microphone stand|condenser microphone|dynamic microphone|stage microphone|guitar|bass guitar|guitar amp|guitar amplifier|digital piano|grand piano|keyboard stand|keyboard stands|synthesi[sz]er|drum kit|electronic drum|ukulele|violin|audio interface|midi keyboard|midi controller|studio monitor|studio monitors|dj controller|saxophone|harmonica|tabla|sitar|cajon|pedalboard|effects pedal)(?![a-z0-9])")
# stores that sell instruments and pro audio, by exact domain (a substring test would catch musicmagpie.co.uk, which sells phones and games)
_MUSIC_STORES = {"sterlingmusic.in", "chennaimusicals.com", "acemusic.in", "finechordmusic.com", "guitarworld.co.in", "musicbazaar.com", "musiccircle.co.in", "musicdistributionco.com", "themusicpulsestore.com", "guitarcenter.com", "sweetwater.com", "thomann.de", "gear4music.com", "andertons.co.uk", "musiciansfriend.com"}


def classify(title: str = "", product_type: str = "", tags: Iterable[str] = (), domain: str = "") -> Optional[str]:
    """The category the product's own product type or tags name, else the title's words; None when nothing names one.
    A store that sells musical instruments, or a title naming instrument / pro-audio gear, puts the product in "Art, crafts and music"."""
    blob = f"{title} {product_type} {' '.join(tags)}".lower()
    if _MUSIC_TITLE.search(blob) or (domain and domain.lower().removeprefix("www.") in _MUSIC_STORES):
        return "art"
    return _first(product_type) or _first(" ".join(tags)) or _first(title)


@lru_cache(maxsize=60000)
def _classify_cached(title: str, product_type: str, tags_key: str, domain: str) -> Optional[str]:
    return classify(title, product_type, tags_key.split("\x1f") if tags_key else [], domain)


def classify_item(item: dict) -> Optional[str]:
    """The category of a saved arrival, judged again from its own words and its store when the feed is read (old saved items keep the category they were saved with otherwise).
    Cached by the item's own words: the feed classifies thousands of saved items per request and the answer for the same words never changes."""
    tags = item.get("tags") or []
    return _classify_cached(item.get("title") or "", item.get("product_type") or "", "\x1f".join(str(t) for t in tags), item.get("store_domain") or "") or item.get("category")


def valid(ids: Iterable[str]) -> List[str]:
    return [i for i in ids if i in LABELS]
