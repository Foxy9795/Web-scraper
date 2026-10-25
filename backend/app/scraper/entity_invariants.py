"""
entity_invariants.py — general "these are different products" rules for the entity matcher.

`entity_matcher` has many category-specific invariants (GPU, CPU, consoles, storage ...) but on a hand-labelled corpus
(tests/fixtures/entity_pairs.py) it still accepted 18 of 44 wrong-product pairs: another phone generation, ThinkPad Gen 10 vs 11,
Men's vs Women's, a replacement filter for the product, 20000 mAh vs 10000 mAh, "wired" vs "wireless". Token overlap cannot see
those, so these rules look at WHAT differs between the two titles, not how much is shared.

`conflict(target, candidate, brand)` returns a short reason when the titles describe different products, else None.
Every rule only fires on positive evidence on BOTH sides (or an accessory word present on one side only), so a candidate that is
merely less descriptive than the target is not rejected.
"""
from __future__ import annotations

import re
from typing import Optional, Set

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_WORD_RE = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")

# Words that mark a part/accessory/refurbished listing. A conflict only when exactly one side has them.
ACCESSORY_WORDS = frozenset({
    "replacement", "replacements", "spare", "spares", "refill", "refills", "cover", "covers", "skin", "skins", "sleeve", "pouch",
    "protector", "protectors", "pads", "cushions", "filter", "filters", "skates", "stand", "holder", "mount", "adapter", "dock",
    "decal", "sticker", "stickers", "keycap", "keycaps", "battery", "refurbished", "renewed", "used", "preowned", "pre-owned",
})
CONDITION_WORDS = frozenset({"refurbished", "renewed", "used", "preowned", "pre-owned", "openbox", "open-box"})

# Variant words: "iPhone 15" != "iPhone 15 Pro", "Kindle Paperwhite" != "Kindle Paperwhite Signature Edition".
VARIANT_WORDS = frozenset({
    "pro", "max", "ultra", "plus", "lite", "mini", "se", "fe", "ti", "super", "xt", "slim", "signature", "crisp",
    "basic",   # "air" is deliberately NOT here: Nike Air Zoom / Air Force are product lines, not a tier
})
AUDIENCE_GROUPS = {
    "men": {"men", "mens", "man", "male", "boys-men"},
    "women": {"women", "womens", "woman", "female", "ladies"},
    "kids": {"kids", "kid", "boys", "boy", "girls", "girl", "youth", "junior", "toddler", "infant", "baby"},
}
ANTONYMS = (({"wired"}, {"wireless", "bluetooth"}),)
# Formats of the same title are different products with different prices.
FORMAT_GROUPS = {
    "hardcover": {"hardcover", "hardback"}, "paperback": {"paperback", "softcover"}, "ebook": {"ebook", "kindle", "epub"},
    "audio": {"audiobook", "audible"}, "dvd": {"dvd"}, "bluray": {"blu-ray", "bluray"}, "vinyl": {"vinyl", "lp"}, "cd": {"cd"},
}
# Mutually exclusive attribute values: a title naming one and a candidate naming a different one are different products.
EXCLUSIVE_GROUPS = (
    frozenset({"parfum", "toilette", "cologne", "fraiche"}),               # fragrance concentration
    frozenset({"business", "student", "professional", "enterprise", "personal", "family", "education"}),   # software editions
    frozenset({"tumbler", "bottle", "mug", "cup", "jug", "flask", "pitcher"}),                       # container type
    frozenset({"maple", "rosewood", "ferro", "ebony", "laurel"}),                                    # guitar fingerboard wood
    frozenset({"ssd", "hdd"}),                                                                       # storage technology
    frozenset({"720p", "1080p", "1440p", "4k", "8k"}),                                               # resolution
)
_ROMAN = {"ii": 2, "iii": 3, "iv": 4}
_ORDINAL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_SIZE_RE = re.compile(r"\bsize\s+([a-z0-9]{1,3})\b")

# Words that describe the category / marketing, never the model identity. Skipped when choosing the "name core".
GENERIC = frozenset({
    "gaming", "laptop", "notebook", "wireless", "wired", "bluetooth", "new", "premium", "official", "authentic", "genuine", "brand",
    "smart", "portable", "electric", "men", "mens", "women", "womens", "kids", "unisex", "the", "and", "for", "with", "in", "of",
    "a", "an", "by", "from", "2023", "2024", "2025", "edition", "model", "version", "original", "classic", "digital", "cordless",
    "pro", "fitness", "headphones", "mouse", "shoes", "jeans", "camera", "phone", "smartphone", "unlocked", "console",
    "geforce", "radeon", "series", "gps", "generation", "gen", "kit", "set", "bundle", "road", "running", "training", "outdoor",
    "black", "white", "gray", "grey", "silver", "gold", "blue", "red", "green", "pink", "purple", "orange", "yellow", "brown", "navy",
    "beige", "graphite", "midnight", "starlight", "titanium", "obsidian", "onyx", "carbon", "core",
})
_GPU_RE = re.compile(r"\b(?:rtx|gtx|rx|arc)\s?[a-z]?\d{3,4}")
SPEC_WORDS = frozenset({"ssd", "hdd", "nvme", "quart", "qt", "oz", "inch", "pack", "count", "gb", "tb", "ram", "oled", "qled", "led", "lcd", "4k", "8k", "hd"})
# Spec tokens such as 128gb, 20000mah, 4k, 5g, 6.8in, 120fps: units, not model codes.
_UNIT_RE = re.compile(
    r"^(?:\d+(?:\.\d+)?(?:gb|tb|mb|g|mah|k|hz|w|mm|cm|in|inch|oz|ml|l|v|ft|lb|lbs|kg|pack|pk|ct|qt|quart|mp|fps|dpi|nm|ghz|mhz|wh|st|nd|rd|th|db|dba)?"
    r"|f\d(?:\.\d)?|g?ddr\d+x?|usb\d?|pcie?\d*|wifi\d*|hdmi\d*|h\d{3}|av\d|c(?:l)?\d{2}|\d{1,2}d"
    r"|\d+\.\d+[a-z]?)$"      # spec versions: HDMI/DisplayPort "2.1b", PCIe "5.0", Bluetooth "5.3" are not edition codes
)


_APERTURE_RE = re.compile(r"\bf\s*/\s*(\d)")
_GLUE_RE = re.compile(r"(\d)\s+(xtx|xt|x3d|ti|gt|gre|kf|k|f)\b")


def _norm(text: str) -> str:
    t = (text or "").lower().replace("’", "").replace("'", "").replace("`", "")
    t = _APERTURE_RE.sub(r"f\1", t)      # "f/2.8" == "f2.8"
    return _GLUE_RE.sub(r"\1\2", t)      # "5800 XT" == "5800XT", "3060 Ti" == "3060Ti"


def _words(text: str) -> list:
    return _WORD_RE.findall(_norm(text))


def _numbers(text: str) -> Set[float]:
    t = _norm(text)
    nums = {float(n) for n in _NUM_RE.findall(t)}
    words = _WORD_RE.findall(t)
    nums |= {float(_ROMAN[w]) for w in words if w in _ROMAN}                       # "Mark II", "GM II"
    nums |= {float(_ORDINAL_WORDS[w]) for w in words if w in _ORDINAL_WORDS and "generation" in t}   # "first generation"
    return nums


def _short_codes(words: list) -> Set[str]:
    """Short letter+digit tokens that are not units (lv8, s24, an515 ...): an edition/model marker."""
    out = set()
    for w in words:
        digits = re.findall(r"\d+", w)
        # <= 3 digits: "lv8", "s24", "265s", "an515" are edition markers; "5800x" / "1000xm5" are model numbers handled elsewhere
        if len(w) <= 6 and digits and max(len(d) for d in digits) <= 3 and re.search(r"[a-z]", w) and not _UNIT_RE.match(w.replace("-", "")):
            out.add(w)
    return out


def _audience(words: list) -> Set[str]:
    found = set()
    for group, vocab in AUDIENCE_GROUPS.items():
        if any(w in vocab for w in words):
            found.add(group)
    return found


def _core(words: list, brand_words: Set[str], n: int = 2) -> list:
    # Only the first few words identify the product line; later words are specs and marketing ("1TB SSD", "Carbon Black").
    head = [w for w in words if w not in brand_words][:3]
    core = []
    for w in head:
        if w in GENERIC or w in SPEC_WORDS or len(w) < 2 or _UNIT_RE.match(w.replace("-", "")):
            continue
        core.append(w)
        if len(core) == n:
            break
    return core


_FEATURE_PHRASE_RE = re.compile(
    r"\bbattery\s+(?:life|backup|capacity|health|performance|saver|saving)\b|\b(?:all[\s-]?day|long|big|bigger|best|breakthrough|powerful|massive|improved|extended|great)\s+battery\b",
    re.I)


def _has_token(token: str, cand_words: set, cand_text: str) -> bool:
    lead = re.match(r"^(\d+(?:\.\d+)?)[a-z]+$", token)
    if lead:  # "20000mah" in the target vs "20000" in the candidate: compare the number
        return float(lead.group(1)) in _numbers(cand_text)
    if re.search(r"\d", token) and len(token) >= 4 and token.replace("-", "") in re.sub(r"[\s\-]", "", cand_text):
        return True  # compact model codes: "5800x3d" == "5800X 3D", "wh-1000xm5" == "WH 1000XM5"
    return token in cand_words or token.rstrip("s") in cand_words or token + "s" in cand_words or token.replace("-", "") in cand_text.replace("-", "")


def conflict(target: str, candidate: str, brand: Optional[str] = None) -> Optional[str]:
    t_words, c_words = _words(target), _words(candidate)
    if not t_words or not c_words:
        return None
    t_set, c_set = set(t_words), set(c_words)
    c_norm = _norm(candidate)

    # 1. accessory / part / condition words on exactly one side
    # "Breakthrough Battery Life" on a phone's title describes the phone: a battery is only a part when the title is about the battery itself.
    t_acc = set(_words(_FEATURE_PHRASE_RE.sub(" ", target))) & ACCESSORY_WORDS
    c_acc = set(_words(_FEATURE_PHRASE_RE.sub(" ", candidate))) & ACCESSORY_WORDS
    if c_acc - t_acc or (t_acc - c_acc and not (c_set & ACCESSORY_WORDS)):
        extra = sorted((c_acc - t_acc) or (t_acc - c_acc))
        return f"accessory/condition word only on one side: {extra}"

    # 2. numbers that swap: both titles carry numbers the other lacks (S23 vs S24, Gen 10 vs 11, 20000 vs 10000, 3 vs 6 quart)
    t_nums, c_nums = _numbers(target), _numbers(candidate)
    if (t_nums - c_nums) and (c_nums - t_nums):
        return f"different numbers: {sorted(t_nums - c_nums)} vs {sorted(c_nums - t_nums)}"

    # 3. audience (men / women / kids)
    t_aud, c_aud = _audience(t_words), _audience(c_words)
    if t_aud and c_aud and not (t_aud & c_aud):
        return f"different audience: {sorted(t_aud)} vs {sorted(c_aud)}"

    # 4. variant words that exist on one side only (15 vs 15 Pro, Paperwhite vs Paperwhite Signature)
    t_var, c_var = t_set & VARIANT_WORDS, c_set & VARIANT_WORDS
    if t_var != c_var:
        return f"different variant: {sorted(t_var ^ c_var)}"

    # 4a. graphics cards: a "White" board is its own SKU (own price), unlike a phone/shoe colourway
    if _GPU_RE.search(_norm(target)) and _GPU_RE.search(c_norm) and ("white" in t_set) != ("white" in c_set):
        return "different board edition: white on one side only"

    # 4b. book/media format and explicit "Size X" (Aeron Size B != Size C)
    t_fmt = {g for g, vocab in FORMAT_GROUPS.items() if t_set & vocab}
    c_fmt = {g for g, vocab in FORMAT_GROUPS.items() if c_set & vocab}
    if t_fmt and c_fmt and not (t_fmt & c_fmt):
        return f"different format: {sorted(t_fmt)} vs {sorted(c_fmt)}"
    t_size, c_size = set(_SIZE_RE.findall(_norm(target))), set(_SIZE_RE.findall(c_norm))
    if t_size and c_size and not (t_size & c_size):
        return f"different size: {sorted(t_size)} vs {sorted(c_size)}"

    # 4c. exclusive attribute groups (parfum vs toilette, Business vs Student, tumbler vs bottle, maple vs pau ferro, ...)
    for group in EXCLUSIVE_GROUPS:
        t_hit, c_hit = t_set & group, c_set & group
        if t_hit and c_hit and not (t_hit & c_hit):
            return f"different attribute: {sorted(t_hit)} vs {sorted(c_hit)}"

    # 5. antonyms (wired vs wireless)
    for left, right in ANTONYMS:
        if (t_set & left and c_set & right and not (c_set & left)) or (c_set & left and t_set & right and not (t_set & left)):
            return "wired vs wireless"

    # 6. short model/edition codes only on the candidate (LV8) when the target has none of that kind
    # A long marketing title names its chip, display and features after the model ("... Display, A19 Pro Chip"): those later words are not an edition code.
    t_codes, c_codes = _short_codes(t_words), _short_codes(c_words[:9] if len(c_words) > 14 else c_words)
    if c_codes - t_codes and (t_codes - c_codes or not t_codes):
        return f"extra edition code on candidate: {sorted(c_codes - t_codes)}"

    # 7. name core SUBSTITUTION: the target's first identifying word is missing from the candidate AND the candidate's own head
    #    carries a different identifying word instead ("MX Master 3S" vs "MX Anywhere 3S"). A candidate that merely omits a word
    #    ("GPS", "Generation") is a shorter description of the same product, not a different one.
    brand_words = set(_words(brand or "")) | ({t_words[0]} if brand is None else set())
    c_head = [w for w in c_words if w not in brand_words][:4]
    substitutes = [
        w for w in c_head
        if w.isalpha() and w not in GENERIC and w not in SPEC_WORDS and w not in ACCESSORY_WORDS and not _has_token(w, t_set, _norm(target))
    ]
    # a number in the candidate's head that the target never mentions also counts as a substitute ("Ultraboost Light" vs "Ultraboost 5")
    num_subs = [w for w in c_head if re.fullmatch(r"\d+(?:\.\d+)?", w) and float(w) not in t_nums]
    for token in _core(t_words, brand_words):
        if not _has_token(token, c_set, c_norm) and (substitutes or num_subs):
            return f"name core word {token!r} replaced by {(substitutes or num_subs)[0]!r}"
    return None


def explain_conflict(reason: Optional[str]) -> Optional[str]:
    """The matcher's reason as a sentence a shopper can read. The reason itself is unchanged (tests and logs keep using it)."""
    if not reason:
        return None
    head, _, tail = reason.partition(": ")
    tail = tail.replace("[", "").replace("]", "").replace("'", "").replace(".0", "")
    sentences = {
        "different numbers": "The titles carry different model numbers or sizes, so this looks like another model.",
        "accessory/condition word only on one side": f"Only one title mentions {tail}: an accessory, a part, or a different condition.",
        "different audience": f"They are made for different people ({tail}).",
        "different variant": f"One title has a variant the other lacks ({tail}).",
        "different board edition": "One is a different board edition (for example the white version), which is its own product.",
        "different format": f"Different formats ({tail}).",
        "different size": f"Different sizes ({tail}).",
        "different attribute": f"Different attribute ({tail}).",
        "extra edition code on candidate": f"This one carries an extra edition code ({tail}).",
    }
    if reason == "wired vs wireless":
        return "One is wired and the other is wireless."
    return sentences.get(head, f"Looks like a different product ({reason}).")
