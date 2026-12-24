"""
Two small rules for the Search page's results, both applied before a product is saved:

* `accessory_kind(title, query)`: a store's search for "iphone" also returns cases, screen films, cables and books. They are LABELLED (`kind = "accessory"`, with the
  word that gave it away) and hidden on the page until the person asks for them; a word the person typed themselves ("iphone case") never marks anything.
* `duplicate_key(...)`: the same product listed twice (the same address with other tracking parameters, or an identical title and price at the same store) is one result.
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Optional

# Whole words (or short phrases) that name something sold FOR a product, not the product itself.
_ACCESSORY_WORDS = (
    "case", "cases", "cover", "covers", "protector", "protectors", "screen guard", "tempered glass", "glass film", "camera film", "lens film",
    "charger", "charging cable", "cable", "cables", "adapter", "adaptor", "holder", "mount", "strap", "wristband", "watch band", "skins",
    "pouch", "sticker", "stickers", "decal", "magsafe", "lanyard", "tripod", "docking station",
    "guide", "ebook", "e-book", "paperback", "hardcover", "stylus", "pen tip", "replacement", "refill", "cleaning kit", "sim tray", "sim ejector",
    "compatible with", "suitable for", "iphone earphones", "mfi certified", "power bank", "sim card only", "welcome package", "digitizer", "for iphone", "for samsung", "for ipad", "for galaxy", "for pixel", "for macbook", "for airpods",
)
_ACCESSORY_RE = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(w) for w in sorted(_ACCESSORY_WORDS, key=len, reverse=True)) + r")(?![a-z0-9])", re.I)


def _stem(word: str) -> str:
    w = word.lower().strip()
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def accessory_kind(title: str, query: str) -> Optional[str]:
    """The word that makes `title` an accessory, or None when it is (or may be) the product itself. Words the person searched for never count."""
    if not title:
        return None
    asked = {_stem(t) for t in re.findall(r"\w+", (query or "").casefold())}
    for m in _ACCESSORY_RE.finditer(title):
        phrase = m.group(1).lower()
        words = [_stem(w) for w in re.split(r"[^a-z0-9]+", phrase) if w]
        if words and all(w in asked for w in words):
            continue
        if phrase in ("fits", "film") and len(title) > 80 and not re.search(r"\b(for|compatible)\b", title, re.I):
            continue
        if phrase in ("cable", "cables") and re.search(r"cable[- ]knit|knit", title, re.I):
            continue                           # a cable-knit jumper is not a cable
        return phrase
    return None


_AMAZON_ASIN = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})", re.I)


def canonical_url(url: str) -> str:
    """The address without tracking parameters or a fragment (Amazon: the ASIN only), lower-cased host: two spellings of one page are one."""
    try:
        p = urllib.parse.urlparse(url or "")
    except ValueError:
        return url or ""
    host = (p.netloc or "").lower().removeprefix("www.")
    m = _AMAZON_ASIN.search(p.path)
    if host.startswith("amazon.") and m:
        return f"{host}/dp/{m.group(1).upper()}"
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if k.lower() in ("variant", "sku", "id", "pid", "product_id", "productid", "v")]
    from app.services.store_registry import ikea_reshop_offer_fragment
    fragment = ikea_reshop_offer_fragment(p)
    return f"{host}{p.path.rstrip('/')}" + ("?" + urllib.parse.urlencode(sorted(keep)) if keep else "") + (f"#{fragment}" if fragment else "")


def title_key(domain: str, title: str, price, currency) -> str:
    """Same store, same words, same price: one product (colour or size variants usually carry their own words in the title)."""
    words = " ".join(re.findall(r"\w+", (title or "").casefold()))
    return f"{(domain or '').lower()}|{words}|{price}|{(currency or '').upper()}"
