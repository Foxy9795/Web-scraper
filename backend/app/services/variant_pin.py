"""Keeps a tracked listing on the SAME variant (colour / storage / size / variant id / ASIN) it was tracked with.

A store page for a product with options shows its default (or the last remembered) option, so a re-read can silently show another colour or capacity and the price
of that one. At the first reading the identity of the page's variant is pinned inside the listing's `variants_json` (key "pin", no schema change). Every later reading
is compared with it:

  confirmed   -> the page shows the pinned variant (or no pin was possible: nothing to compare)
  mismatch    -> the page states a DIFFERENT variant: the reading is held (not stored as this listing's price)
  unconfirmed -> the pin has an attribute the page no longer states: the reading is kept but labelled "variant unconfirmed"

Only what the page / URL states is compared; nothing is guessed.
"""
import json
import re
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qsl, urlparse

COLOURS = (
    "black", "white", "silver", "gold", "gray", "grey", "blue", "red", "green", "pink", "purple", "yellow", "orange", "titanium", "graphite", "midnight",
    "starlight", "natural", "desert", "beige", "brown", "navy", "teal", "lavender", "cream", "rose", "bronze", "copper", "ultramarine", "coral", "mint", "sage",
)
_COLOUR_RE = re.compile(r"\b(" + "|".join(COLOURS) + r")\b", re.I)
_STORAGE_RE = re.compile(r"\b(\d{2,4})\s?(GB|TB)\b", re.I)
_ASIN_RE = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})", re.I)
# URL query parameters that select an option on the store (tracking parameters are removed earlier, these are kept on purpose).
VARIANT_PARAMS = ("variant", "variantid", "variant_id", "sku", "skuid", "sku_id", "color", "colour", "size", "storage", "capacity", "vid", "option")


def _norm_storage(num: str, unit: str) -> str:
    return f"{int(num)}{unit.upper()}"


def norm_size(size: Optional[str]) -> Optional[str]:
    """A selected size as comparable text ('US 9.5' / '9.5' / ' 9.5 ' are one size); None when empty."""
    if size is None:
        return None
    t = re.sub(r"\s+", " ", str(size)).strip().lower()
    t = re.sub(r"^(us|uk|eu|men'?s|women'?s)\s+", "", t)
    return t[:16] or None


def identity(title: Optional[str], url: Optional[str], selected_size: Optional[str] = None) -> Dict[str, Any]:
    """What the title, URL and the page's selected size state about the variant. Empty lists / dicts / None mean "not stated"."""
    text = title or ""
    colours = sorted({m.group(1).lower().replace("grey", "gray") for m in _COLOUR_RE.finditer(text)})
    storage = sorted({_norm_storage(m.group(1), m.group(2)) for m in _STORAGE_RE.finditer(text)})
    params: Dict[str, str] = {}
    asin = None
    if url:
        try:
            parsed = urlparse(url)
            params = {k.lower(): v for k, v in parse_qsl(parsed.query) if k.lower() in VARIANT_PARAMS and v}
            m = _ASIN_RE.search(parsed.path)
            asin = m.group(1).upper() if m else None
        except ValueError:
            pass
    return {"colours": colours, "storage": storage, "params": params, "asin": asin, "size": norm_size(selected_size)}


def _has_any(ident: Dict[str, Any]) -> bool:
    return bool(ident["colours"] or ident["storage"] or ident["params"] or ident["asin"] or ident.get("size"))


def read_pin(variants_json: Optional[str]) -> Optional[Dict[str, Any]]:
    if not variants_json:
        return None
    try:
        data = json.loads(variants_json)
    except (TypeError, ValueError):
        return None
    pin = data.get("pin") if isinstance(data, dict) else None
    return pin if isinstance(pin, dict) else None


def read_status(variants_json: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """(variant_status, human label of the pinned variant) for the API; (None, None) when no pin exists."""
    if not variants_json:
        return None, None
    try:
        data = json.loads(variants_json)
    except (TypeError, ValueError):
        return None, None
    if not isinstance(data, dict) or not isinstance(data.get("pin"), dict):
        return None, None
    return data.get("variant_status"), label(data["pin"])


def label(pin: Dict[str, Any]) -> str:
    bits = [c.title() for c in pin.get("colours", [])] + list(pin.get("storage", [])) + [f"{k}={v}" for k, v in (pin.get("params") or {}).items()]
    if pin.get("size"):
        bits.append(f"size {pin['size']}")
    if pin.get("asin") and not bits:
        bits.append(pin["asin"])
    return " / ".join(bits)


def verdict(pin: Optional[Dict[str, Any]], title: Optional[str], page_url: Optional[str], selected_size: Optional[str] = None) -> Tuple[str, str]:
    """('confirmed' | 'mismatch' | 'unconfirmed', explanation). `page_url` is the address the page says it is (resolved / canonical), else the one that was read."""
    if not pin or not _has_any({"colours": pin.get("colours", []), "storage": pin.get("storage", []), "params": pin.get("params", {}), "asin": pin.get("asin"), "size": pin.get("size")}):
        return "confirmed", ""
    shown_size = norm_size(selected_size)
    if pin.get("size") and shown_size and shown_size != pin["size"]:
        # the price of a sized product depends on the size selected on the page: another size is another price (a sneaker at US 4.5 vs US 9.5)
        return "mismatch", f"the page now shows size {shown_size}, this listing was tracked as size {pin['size']}"
    now = identity(title, page_url)
    if pin.get("asin") and now["asin"] and now["asin"] != pin["asin"]:
        return "mismatch", f"the page is now a different listing variant ({now['asin']}, tracked as {pin['asin']})"
    for key, value in (pin.get("params") or {}).items():
        shown = now["params"].get(key)
        if shown is not None and shown.lower() != str(value).lower():
            return "mismatch", f"the page now shows {key}={shown}, this listing was tracked as {key}={value}"
    for dim, name in (("colours", "colour"), ("storage", "capacity")):
        pinned = set(pin.get(dim) or [])
        if not pinned:
            continue
        shown = set(now[dim])
        if shown and not (pinned & shown):
            return "mismatch", f"the page now shows {name} {', '.join(sorted(shown))}, this listing was tracked as {', '.join(sorted(pinned))}"
    missing = [name for dim, name in (("colours", "colour"), ("storage", "capacity")) if pin.get(dim) and not now[dim]]
    if missing:
        return "unconfirmed", f"the page does not state its {' or '.join(missing)} any more, so the tracked variant cannot be confirmed"
    return "confirmed", ""


def _load(variants_json: Optional[str]) -> Dict[str, Any]:
    if variants_json:
        try:
            data = json.loads(variants_json)
            if isinstance(data, dict):
                return data
        except (TypeError, ValueError):
            pass
    return {}


def with_pin(variants_json: Optional[str], title: Optional[str], url: Optional[str], selected_size: Optional[str] = None) -> Optional[str]:
    """The snapshot with the variant pin of this first reading added. Returns the snapshot unchanged when the title / URL / selected size state no variant."""
    ident = identity(title, url, selected_size)
    if not _has_any(ident):
        return variants_json
    data = _load(variants_json)
    data["pin"] = ident
    data["variant_status"] = "confirmed"
    return json.dumps(data)


def carry_pin(new_json: Optional[str], old_json: Optional[str], status: Optional[str] = None) -> Optional[str]:
    """A fresh variants snapshot must not drop the pin that is stored: copy it (and the latest status) across. Returns what to store."""
    old = _load(old_json)
    pin = old.get("pin")
    if not isinstance(pin, dict):
        return new_json or old_json
    data = _load(new_json) if new_json else {k: v for k, v in old.items() if k not in ("pin", "variant_status", "variant_note")}
    data["pin"] = pin
    data["variant_status"] = status or old.get("variant_status") or "confirmed"
    if old.get("size_options") and not data.get("size_options"):
        data["size_options"] = old["size_options"]
    return json.dumps(data)


def set_status(variants_json: Optional[str], status: str, note: str = "") -> Optional[str]:
    data = _load(variants_json)
    if not isinstance(data.get("pin"), dict):
        return variants_json
    data["variant_status"] = status
    if note:
        data["variant_note"] = note
    else:
        data.pop("variant_note", None)
    return json.dumps(data)


def read_note(variants_json: Optional[str]) -> Optional[str]:
    return _load(variants_json).get("variant_note")


def _plausible_sizes(options: list) -> bool:
    """A run of bare numbers is a size run only when it climbs steadily (7 8 9 10 / 36 37 38): 1 2 3 4 5 21 is a quantity or servings selector."""
    nums = []
    for o in options:
        try:
            nums.append(float(re.sub(r"\s?(?:uk|us|eu|y|c|w|m)$", "", str(o).strip().lower())))      # "9 uk", "10.5 us" are numbers with a unit
        except ValueError:
            continue
    if len(nums) < len(options):
        if {1.0, 2.0, 3.0}.issubset(nums):
            return False      # a hidden 1-2-3 run among other labels ("1 2 3 ... More")
    nums.sort()
    if {1.0, 2.0, 3.0}.issubset(nums):
        return False         # 1 2 3 ... is a quantity / count run, not shoe or clothing sizes
    return all(b - a <= 6 for a, b in zip(nums, nums[1:]))


def read_sizes(variants_json: Optional[str]) -> Tuple[list, Optional[str]]:
    """(the sizes the store page offers, the size this listing is pinned to): both empty / None when the page stated none."""
    data = _load(variants_json)
    options = [str(o)[:16] for o in (data.get("size_options") or []) if o][:60]
    if not _plausible_sizes(options):
        options = []
    pin =data.get("pin") if isinstance(data.get("pin"), dict) else {}
    return options, pin.get("size")


def set_size_options(variants_json: Optional[str], options: list) -> Optional[str]:
    """Remembers the sizes the page offers (text only, at most 60 of at most 16 characters); an empty list changes nothing."""
    clean = []
    for o in options or []:
        t = re.sub(r"[\x00-\x1f\x7f]", "", str(o.get("label") if isinstance(o, dict) else o)).strip()[:16]
        if t and t not in clean:
            clean.append(t)
    if not clean or not _plausible_sizes(clean):
        return variants_json
    data = _load(variants_json)
    data["size_options"] = clean[:60]
    return json.dumps(data)


def set_pinned_size(variants_json: Optional[str], size: Optional[str]) -> Optional[str]:
    """The owner's choice of size: sets (or, with None, clears) the pinned size. The status goes back to 'confirmed'; the next reading is judged against it."""
    data = _load(variants_json)
    pin = data.get("pin") if isinstance(data.get("pin"), dict) else {"colours": [], "storage": [], "params": {}, "asin": None, "size": None}
    pin["size"] = norm_size(size)
    data["pin"] = pin
    data["variant_status"] = "confirmed"
    data.pop("variant_note", None)
    return json.dumps(data)
