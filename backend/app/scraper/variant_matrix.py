"""
Variant matrix: the per-variant (size / colour / storage ...) prices, stock and SKUs a product page states about itself.

Reads only what the page (or the platform's own JSON embedded in it) declares: Shopify product JSON, WooCommerce variation data, schema.org
`hasVariant` / multiple offers, and Amazon's "twister" (options and ASINs only: Amazon does not put per-variant prices on the page).

Rules (same as the rest of the scraper): a value the page does not state stays None. Stock is a bool only when the source says so; option names
are never invented (Shopify's `meta` block has no option names, so those variants carry only their title). Prices that are whole numbers in
Shopify's embedded JSON are minor units (2940 = 29.40); decimals and strings are already major units.
"""
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.services.currency import infer_currency_from_domain_or_text

_AVAILABLE = ("instock", "limitedavailability", "onlineonly", "instoreonly", "preorder", "backorder")
_UNAVAILABLE = ("outofstock", "soldout", "discontinued")


@dataclass
class Variant:
    variant_id: Optional[str]
    title: str
    options: Dict[str, str] = field(default_factory=dict)
    sku: Optional[str] = None
    price: Optional[float] = None
    original_price: Optional[float] = None
    currency: Optional[str] = None
    in_stock: Optional[bool] = None
    image_url: Optional[str] = None


@dataclass
class VariantMatrix:
    source: str                       # shopify_product_json | shopify_meta | woocommerce | json_ld | amazon_twister
    currency: Optional[str]
    variants: List[Variant]
    option_names: List[str] = field(default_factory=list)

    @property
    def priced(self) -> List[Variant]:
        return [v for v in self.variants if v.price is not None]

    def summary(self) -> Dict[str, Any]:
        prices = [v.price for v in self.priced]
        known_stock = [v for v in self.variants if v.in_stock is not None]
        options: Dict[str, List[str]] = {}
        for v in self.variants:
            for name, value in v.options.items():
                options.setdefault(name, [])
                if value not in options[name]:
                    options[name].append(value)
        return {
            "source": self.source,
            "currency": self.currency,
            "total_variants": len(self.variants),
            "priced_variants": len(prices),
            "min_price": min(prices) if prices else None,
            "max_price": max(prices) if prices else None,
            "in_stock_variants": sum(1 for v in known_stock if v.in_stock) if known_stock else None,
            "stock_known_for": len(known_stock),
            "options": options,
            "variants": [asdict(v) for v in self.variants],
        }


def _major(raw: Any, minor_if_int: bool) -> Optional[float]:
    """A price as a major-unit float, or None. Whole numbers are minor units only when `minor_if_int` (Shopify's embedded JSON)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        value = raw / 100.0 if minor_if_int else float(raw)
    elif isinstance(raw, float):
        value = raw
    else:
        cleaned = re.sub(r"[^0-9.,]", "", str(raw))
        if not cleaned:
            return None
        if "," in cleaned and "." in cleaned:
            cleaned = cleaned.replace(",", "")
        elif "," in cleaned:
            head, _, tail = cleaned.rpartition(",")
            cleaned = f"{head.replace(',', '')}.{tail}" if len(tail) == 2 else cleaned.replace(",", "")
        try:
            value = float(cleaned)
        except ValueError:
            return None
    return round(value, 2) if value > 0 else None


def _availability(raw: Any) -> Optional[bool]:
    text = str(raw or "").lower().rsplit("/", 1)[-1].replace("_", "").replace(" ", "")
    if any(text.startswith(k) for k in _UNAVAILABLE):
        return False
    if any(text.startswith(k) for k in _AVAILABLE):
        return True
    return None


def _currency(html: str, domain: str) -> Optional[str]:
    match = re.search(r'Shopify\.currency\s*=\s*\{[^}]*"active"\s*:\s*"([A-Z]{3})"', html) or re.search(r'"currencyCode"\s*:\s*"([A-Z]{3})"', html)
    if match:
        return match.group(1)
    guessed = infer_currency_from_domain_or_text(domain)
    return guessed or None


def _json_blocks(soup: BeautifulSoup) -> List[Any]:
    blocks = []
    for script in soup.find_all("script"):
        kind = (script.get("type") or "").lower()
        if kind not in ("application/json", "application/ld+json", ""):
            continue
        text = (script.string or script.get_text() or "").strip()
        if not text or text[0] not in "{[":
            continue
        try:
            blocks.append(json.loads(text))
        except ValueError:
            continue
    return blocks


def _shopify_product_json(soup: BeautifulSoup, html: str, domain: str) -> Optional[VariantMatrix]:
    """Shopify theme product JSON: {"title", "options": [...], "variants": [{id, price(minor units int), compare_at_price, available, sku, option1..3}]}."""
    for block in _json_blocks(soup):
        candidates = [block] + ([block["product"]] if isinstance(block, dict) and isinstance(block.get("product"), dict) else [])
        for product in candidates:
            variants = product.get("variants") if isinstance(product, dict) else None
            if not (isinstance(variants, list) and variants and isinstance(variants[0], dict) and "price" in variants[0] and "id" in variants[0]):
                continue
            names = [o.get("name") if isinstance(o, dict) else o for o in (product.get("options") or [])]
            out = []
            for raw in variants:
                options = {}
                for i, name in enumerate(names, start=1):
                    value = raw.get(f"option{i}")
                    if name and value and value != "Default Title":
                        options[str(name)] = str(value)
                image = raw.get("featured_image")
                out.append(Variant(
                    variant_id=str(raw.get("id")),
                    title=str(raw.get("public_title") or raw.get("title") or raw.get("name") or ""),
                    options=options,
                    sku=str(raw["sku"]) if raw.get("sku") else None,
                    price=_major(raw.get("price"), True),
                    original_price=_major(raw.get("compare_at_price"), True),
                    in_stock=raw["available"] if isinstance(raw.get("available"), bool) else None,
                    image_url=(image.get("src") if isinstance(image, dict) else image) or None,
                ))
            if out:
                return VariantMatrix("shopify_product_json", _currency(html, domain), out, [str(n) for n in names if n])
    return None


def _shopify_meta(html: str, domain: str) -> Optional[VariantMatrix]:
    """The `var meta = {"product": {"variants": [...]}}` analytics block: prices (minor units) and titles only; no stock, no option names."""
    match = re.search(r'var\s+meta\s*=\s*(\{.*?\});\s*(?:for|var|</script>|\n)', html, re.S)
    if not match:
        return None
    try:
        product = json.loads(match.group(1)).get("product") or {}
    except ValueError:
        return None
    raw_variants = product.get("variants")
    if not (isinstance(raw_variants, list) and raw_variants):
        return None
    out = [Variant(variant_id=str(v.get("id")), title=str(v.get("public_title") or v.get("name") or ""), sku=str(v["sku"]) if v.get("sku") else None,
                   price=_major(v.get("price"), True)) for v in raw_variants if isinstance(v, dict) and v.get("id")]
    return VariantMatrix("shopify_meta", _currency(html, domain), out) if out else None


def _woocommerce(soup: BeautifulSoup, html: str, domain: str) -> Optional[VariantMatrix]:
    form = soup.select_one("form.variations_form")
    raw = form.get("data-product_variations") if form else None
    if not raw:
        return None
    try:
        rows = json.loads(raw)
    except ValueError:
        return None
    if not (isinstance(rows, list) and rows):
        return None
    out, names = [], []
    for row in rows:
        if not isinstance(row, dict):
            continue
        options = {}
        for key, value in (row.get("attributes") or {}).items():
            name = key.replace("attribute_pa_", "").replace("attribute_", "").replace("-", " ").title()
            if value:
                options[name] = str(value)
                if name not in names:
                    names.append(name)
        image = row.get("image") if isinstance(row.get("image"), dict) else {}
        in_stock = row.get("is_in_stock")
        out.append(Variant(
            variant_id=str(row.get("variation_id")) if row.get("variation_id") else None,
            title=", ".join(options.values()),
            options=options,
            sku=str(row["sku"]) if row.get("sku") else None,
            price=_major(row.get("display_price"), False),
            original_price=_major(row.get("display_regular_price"), False),
            in_stock=in_stock if isinstance(in_stock, bool) else None,
            image_url=image.get("full_src") or image.get("src") or image.get("url"),
        ))
    return VariantMatrix("woocommerce", _currency(html, domain), out, names) if out else None


def _json_ld(soup: BeautifulSoup, html: str, domain: str) -> Optional[VariantMatrix]:
    """schema.org: a Product with `hasVariant`, or one Product whose `offers` is a list of several offers."""
    def products(node):
        if isinstance(node, list):
            for item in node:
                yield from products(item)
        elif isinstance(node, dict):
            if "@graph" in node:
                yield from products(node["@graph"])
            if str(node.get("@type", "")).lower().endswith("product") or "Product" in (node.get("@type") if isinstance(node.get("@type"), list) else []):
                yield node

    for block in _json_blocks(soup):
        for product in products(block):
            entries = []
            for variant in product.get("hasVariant") or []:
                if isinstance(variant, dict):
                    offers = variant.get("offers")
                    offer = offers[0] if isinstance(offers, list) and offers else offers
                    entries.append((variant, offer if isinstance(offer, dict) else {}))
            offers = product.get("offers")
            if not entries and isinstance(offers, list) and len(offers) > 1:
                entries = [(product, o) for o in offers if isinstance(o, dict)]
            if len(entries) < 2:
                continue
            out = []
            for source, offer in entries:
                price = _major(offer.get("price"), False)
                if price is None and isinstance(offer.get("priceSpecification"), dict):
                    price = _major(offer["priceSpecification"].get("price"), False)
                out.append(Variant(
                    variant_id=str(offer.get("sku") or source.get("sku") or "") or None,
                    title=str(offer.get("name") or source.get("name") or ""),
                    sku=str(offer.get("sku") or source.get("sku")) if (offer.get("sku") or source.get("sku")) else None,
                    price=price,
                    currency=offer.get("priceCurrency"),
                    in_stock=_availability(offer.get("availability")),
                ))
            currency = next((v.currency for v in out if v.currency), None) or _currency(html, domain)
            return VariantMatrix("json_ld", currency, out)
    return None


def _amazon_twister(html: str, domain: str) -> Optional[VariantMatrix]:
    """Amazon's variation picker: option names and each combination's ASIN. The page does not state per-variant prices or stock, so both stay None."""
    names_match = re.search(r'"dimensionToAsinMap"\s*:\s*(\{.*?\})\s*,\s*"', html, re.S)
    display = re.search(r'"dimensionValuesDisplayData"\s*:\s*(\{.*?\})\s*,\s*"', html, re.S)
    if not (names_match and display):
        return None
    try:
        asin_for = json.loads(names_match.group(1))
        shown = json.loads(display.group(1))
    except ValueError:
        return None
    labels = {asin: values for asin, values in shown.items() if isinstance(values, list)}
    out = [Variant(variant_id=asin, title=" / ".join(map(str, values)), sku=asin, price=None, in_stock=None) for asin, values in labels.items()]
    return VariantMatrix("amazon_twister", infer_currency_from_domain_or_text(domain) or None, out) if len(out) >= 2 and asin_for else None


def extract_variant_matrix(html: str, url: str) -> Optional[VariantMatrix]:
    """The first source on the page that declares at least two variants, else None (a single-variant product has no matrix)."""
    if not html or len(html) < 200:
        return None
    domain = urlparse(url).netloc.lower().removeprefix("www.")
    soup = BeautifulSoup(html, "lxml")
    for finder in (lambda: _shopify_product_json(soup, html, domain), lambda: _woocommerce(soup, html, domain), lambda: _json_ld(soup, html, domain),
                   lambda: _shopify_meta(html, domain), lambda: _amazon_twister(html, domain) if "amazon." in domain else None):
        try:
            matrix = finder()
        except Exception:
            matrix = None
        if matrix and len(matrix.variants) >= 2:
            return matrix
    return None
