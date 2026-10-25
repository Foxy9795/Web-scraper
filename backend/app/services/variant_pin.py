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


def identity(title: Optional[str], url: Optional[str]) -> Dict[str, Any]:
    """What the title and URL state about the variant. Empty lists / dicts mean "not stated"."""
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
    return {"colours": colours, "storage": storage, "params": params, "asin": asin}


def _has_any(ident: Dict[str, Any]) -> bool:
    return bool(ident["colours"] or ident["storage"] or ident["params"] or ident["asin"])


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
    if pin.get("asin") and not bits:
        bits.append(pin["asin"])
    return " / ".join(bits)


def verdict(pin: Optional[Dict[str, Any]], title: Optional[str], page_url: Optional[str]) -> Tuple[str, str]:
    """('confirmed' | 'mismatch' | 'unconfirmed', explanation). `page_url` is the address the page says it is (resolved / canonical), else the one that was read."""
    if not pin or not _has_any({"colours": pin.get("colours", []), "storage": pin.get("storage", []), "params": pin.get("params", {}), "asin": pin.get("asin")}):
        return "confirmed", ""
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


def with_pin(variants_json: Optional[str], title: Optional[str], url: Optional[str]) -> Optional[str]:
    """The snapshot with the variant pin of this first reading added. Returns the snapshot unchanged when the title / URL state no variant."""
    ident = identity(title, url)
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
