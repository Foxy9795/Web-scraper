"""
Offer extras a product page can state beyond its single price: volume-discount tiers, a minimum order quantity, and "price shown only in the cart".

Tiers are read ONLY from places that are unambiguous: schema.org offers with `eligibleQuantity`, and tables / blocks whose own header or class says they are a
quantity-price schedule. Loose sentences elsewhere on the page ("buy 2 get ...") are never parsed into tiers. A tier schedule needs at least two tiers with
rising quantities and non-increasing unit prices, or it is discarded. Nothing is estimated.
"""
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

_PRICE_RE = re.compile(r"(?:[$€£₹¥]|USD|EUR|GBP|INR|Rs\.?)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)
_RANGE_RE = re.compile(r"(?<![\d.])(\d{1,6})\s*(?:-|–|—|to)\s*(\d{1,6})(?![\d.])")
_PLUS_RE = re.compile(r"(?<![\d.])(\d{1,6})\s*\+")
_TIER_CLASS_RE = re.compile(r"tier|bulk|volume|quantity[-_ ]?(?:discount|break|pricing)|price[-_ ]?break", re.I)
_HIDDEN_PRICE_PHRASES = (
    "see price in cart", "see price in checkout", "add to cart to see price", "add to cart for price", "add to cart to view price",
    "price too low to display", "too low to show", "click for price", "log in to see price", "login to see price", "sign in to see price",
    "log in for price", "call for price", "request a quote", "request price",
)
_MOQ_RE = re.compile(r"(?:minimum order(?: quantity)?|min\.? order(?: qty)?|moq)\s*[:\-]?\s*(\d{1,6})", re.I)


@dataclass
class VolumeTier:
    min_quantity: int
    max_quantity: Optional[int]
    unit_price: float


def _money(text: str) -> Optional[float]:
    match = _PRICE_RE.search(text)
    if not match:
        return None
    try:
        value = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    return value if value > 0 else None


def _valid(tiers: List[VolumeTier]) -> Optional[List[VolumeTier]]:
    tiers = sorted(tiers, key=lambda t: t.min_quantity)
    if len(tiers) < 2 or len({t.min_quantity for t in tiers}) != len(tiers):
        return None
    if any(b.unit_price > a.unit_price for a, b in zip(tiers, tiers[1:])):
        return None                                     # a quantity discount never raises the unit price
    return tiers


def _from_json_ld(soup: BeautifulSoup) -> List[VolumeTier]:
    tiers: List[VolumeTier] = []

    def offers_of(node):
        if isinstance(node, list):
            for item in node:
                yield from offers_of(item)
        elif isinstance(node, dict):
            if "@graph" in node:
                yield from offers_of(node["@graph"])
            if isinstance(node.get("offers"), (list, dict)):
                yield from offers_of(node["offers"])
            if "eligibleQuantity" in node and "price" in node:
                yield node

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or script.get_text() or "")
        except ValueError:
            continue
        for offer in offers_of(data):
            quantity = offer.get("eligibleQuantity")
            if not isinstance(quantity, dict):
                continue
            try:
                low = int(float(quantity.get("minValue")))
                high = int(float(quantity["maxValue"])) if quantity.get("maxValue") not in (None, "") else None
                price = float(str(offer["price"]).replace(",", ""))
            except (TypeError, ValueError):
                continue
            if low >= 1 and price > 0:
                tiers.append(VolumeTier(low, high, round(price, 2)))
    return tiers


def _quantity_of(cell_text: str):
    ranged = _RANGE_RE.search(cell_text)
    if ranged:
        return int(ranged.group(1)), int(ranged.group(2))
    plus = _PLUS_RE.search(cell_text)
    if plus:
        return int(plus.group(1)), None
    single = re.fullmatch(r"\s*(\d{1,6})\s*(?:units?|pcs?|pieces?)?\s*", cell_text, re.I)
    if single:
        return int(single.group(1)), int(single.group(1))
    return None


def _from_tables(soup: BeautifulSoup) -> List[VolumeTier]:
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 3:
            continue
        header = " ".join(c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])).lower()
        if not (re.search(r"qty|quantity|units|volume|tier", header) and "price" in header):
            continue
        tiers = []
        for row in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if len(cells) < 2:
                continue
            qty, price = _quantity_of(cells[0]), _money(cells[-1]) or _money(" ".join(cells[1:]))
            if qty and price:
                tiers.append(VolumeTier(qty[0], qty[1], round(price, 2)))
        if tiers:
            return tiers
    return []


def _from_blocks(soup: BeautifulSoup) -> List[VolumeTier]:
    for block in soup.find_all(attrs={"class": _TIER_CLASS_RE}):
        children = [c for c in block.find_all(["li", "tr", "div"], recursive=True) if c.get_text(strip=True) and not c.find(["li", "tr", "div"])]
        tiers = []
        for child in children:
            text = child.get_text(" ", strip=True)
            ranged = _RANGE_RE.search(re.sub(_PRICE_RE, "", text))      # quantities are read with the prices removed, so "$44.99" is never a range
            plus = _PLUS_RE.search(re.sub(_PRICE_RE, "", text))
            price = _money(text)
            if price and ranged:
                tiers.append(VolumeTier(int(ranged.group(1)), int(ranged.group(2)), round(price, 2)))
            elif price and plus:
                tiers.append(VolumeTier(int(plus.group(1)), None, round(price, 2)))
        if len(tiers) >= 2:
            return tiers
    return []


def extract_offer_extras(html: str) -> Dict[str, Any]:
    """{'volume_tiers': [...], 'min_order_quantity': int|None, 'price_hidden_until_cart': str|None}: only what the page states."""
    empty = {"volume_tiers": [], "min_order_quantity": None, "price_hidden_until_cart": None}
    if not html or len(html) < 100:
        return empty
    soup = BeautifulSoup(html, "lxml")
    tiers = None
    for finder in (_from_json_ld, _from_tables, _from_blocks):
        found = _valid(finder(soup))
        if found:
            tiers = found
            break

    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    for tag in soup.find_all(attrs={"hidden": True}):
        tag.decompose()
    visible = soup.get_text(" ", strip=True)
    lowered = visible.lower()
    phrase = next((p for p in _HIDDEN_PRICE_PHRASES if p in lowered), None)
    moq = _MOQ_RE.search(visible)
    return {
        "volume_tiers": [asdict(t) for t in tiers] if tiers else [],
        "min_order_quantity": int(moq.group(1)) if moq and int(moq.group(1)) > 1 else None,
        "price_hidden_until_cart": phrase,
    }
