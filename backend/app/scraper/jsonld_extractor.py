import json
import logging
import re
from typing import Optional, List, Dict, Any
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData, extract_domain
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text

logger = logging.getLogger("pricehound.jsonld")

PRODUCT_TYPES = {
    "product",
    "individualproduct",
    "productgroup",
    "productmodel",
    "someproducts",
    "vehicle",
    "book",
    "softwareapplication"
}


def extract_schema_jsonld(html: str, url: str) -> Optional[ScrapedData]:
    """
    Exhaustive, resilient Schema.org JSON-LD extractor.
    Extracts Product, Offer, PriceSpecification, and AggregateRating data
    across multiple script blocks, @graph structures, ItemList wrappers, and variant arrays.
    """
    if not html:
        return None

    soup = BeautifulSoup(html, "lxml")
    scripts = soup.find_all("script", type=lambda t: t and "ld+json" in t.lower())

    candidates: List[ScrapedData] = []
    domain = extract_domain(url)

    for script in scripts:
        raw_text = script.string or script.get_text()
        if not raw_text:
            continue

        raw_text = raw_text.strip().replace("\r\n", "\n")
        # Strip line-start comments only (preserving https:// schema URLs)
        raw_text = re.sub(r'(?m)^\s*//.*$', '', raw_text)

        try:
            data = json.loads(raw_text, strict=False)
        except Exception:
            # Try extracting JSON object/array substring
            m = re.search(r'(\{[\s\S]*\}|\[[\s\S]*\])', raw_text)
            if m:
                try:
                    data = json.loads(m.group(1), strict=False)
                except Exception:
                    continue
            else:
                continue

        product_nodes = _collect_all_product_nodes(data)
        for node in product_nodes:
            parsed = _parse_product_node(node, url, domain)
            if parsed and ((parsed.price and parsed.price > 0) or (not parsed.in_stock)):
                candidates.append(parsed)

    if not candidates:
        return None

    # Pick the highest quality candidate (has valid price, in stock, image, and title)
    candidates.sort(key=lambda c: (
        1 if (c.in_stock and c.price and c.price > 0) else 0,
        1 if (c.price and c.price > 0) else 0,
        1 if c.image_url else 0,
        1 if c.original_price and c.original_price > (c.price or 0) else 0,
        len(c.title or "")
    ), reverse=True)

    return candidates[0]


def _collect_all_product_nodes(data: Any) -> List[Dict[str, Any]]:
    """Recursively traverses payload to find all nodes with @type matching Product."""
    found: List[Dict[str, Any]] = []

    if isinstance(data, dict):
        obj_type = data.get("@type", "")
        types_list = [obj_type.lower()] if isinstance(obj_type, str) else [t.lower() for t in obj_type if isinstance(t, str)]

        if any(t in PRODUCT_TYPES for t in types_list):
            found.append(data)

        # Check @graph
        if "@graph" in data and isinstance(data["@graph"], list):
            for sub in data["@graph"]:
                found.extend(_collect_all_product_nodes(sub))

        # Check mainEntity
        if "mainEntity" in data:
            found.extend(_collect_all_product_nodes(data["mainEntity"]))

        # Check ItemList / itemListElement
        if "itemListElement" in data and isinstance(data["itemListElement"], list):
            for el in data["itemListElement"]:
                if isinstance(el, dict) and "item" in el:
                    found.extend(_collect_all_product_nodes(el["item"]))
                else:
                    found.extend(_collect_all_product_nodes(el))

        # Check hasVariant / model / isVariantOf
        for variant_key in ["hasVariant", "model", "isVariantOf", "isSimilarTo"]:
            if variant_key in data and isinstance(data[variant_key], list):
                for sub in data[variant_key]:
                    found.extend(_collect_all_product_nodes(sub))

        # Recurse other dict values
        for k, v in data.items():
            if k not in ("@graph", "mainEntity", "itemListElement", "hasVariant", "model", "isVariantOf"):
                if isinstance(v, (dict, list)):
                    found.extend(_collect_all_product_nodes(v))

    elif isinstance(data, list):
        for sub in data:
            found.extend(_collect_all_product_nodes(sub))

    return found


def _parse_product_node(node: Dict[str, Any], url: str, domain: str) -> Optional[ScrapedData]:
    """Extracts and sanitizes ScrapedData from a schema.org Product node."""
    title = node.get("name") or node.get("headline")
    if not title or not isinstance(title, str):
        return None

    currency = infer_currency_from_domain_or_text(domain)
    in_stock = True
    sku = node.get("sku") or node.get("productID") or node.get("mpn")
    brand = None

    # Brand
    brand_node = node.get("brand")
    if isinstance(brand_node, dict):
        brand = brand_node.get("name")
    elif isinstance(brand_node, str):
        brand = brand_node

    offers = node.get("offers")
    price: Optional[float] = None
    original_price: Optional[float] = None

    # Flatten offers into list of offer dicts
    offer_list: List[Dict[str, Any]] = []
    if isinstance(offers, dict):
        if "offers" in offers and isinstance(offers["offers"], list):
            offer_list.extend(offers["offers"])
        else:
            offer_list.append(offers)
    elif isinstance(offers, list):
        offer_list.extend([o for o in offers if isinstance(o, dict)])

    from app.services.currency import convert_currency

    # Extract price & currency from offer candidates as self-contained tuples
    parsed_offers: List[Dict[str, Any]] = []

    for off in offer_list:
        off_curr = str(off.get("priceCurrency") or currency).upper()
        avail = str(off.get("availability", "")).lower()
        off_in_stock = not any(k in avail for k in ["outofstock", "soldout", "discontinued", "backorder"])

        raw_p = off.get("price") or off.get("lowPrice")
        p_parsed = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=off_curr, domain=domain, source_type="jsonld")

        op_parsed = None
        if off.get("highPrice"):
            hp = UniversalPriceSanitizer.parse_numeric_price(off.get("highPrice"), currency=off_curr, domain=domain, source_type="jsonld")
            if hp and hp > (p_parsed or 0):
                op_parsed = hp

        # Inspect priceSpecification
        pspec = off.get("priceSpecification")
        if isinstance(pspec, list):
            for ps in pspec:
                if isinstance(ps, dict):
                    pt = str(ps.get("priceType", "")).lower()
                    if any(k in pt for k in ["list", "mrp", "original", "regular", "strike"]):
                        op = UniversalPriceSanitizer.parse_numeric_price(ps.get("price") or ps.get("maxPrice"), currency=off_curr, domain=domain, source_type="jsonld")
                        if op and op > (p_parsed or 0):
                            op_parsed = op
        elif isinstance(pspec, dict):
            pt = str(pspec.get("priceType", "")).lower()
            if any(k in pt for k in ["list", "mrp", "original", "regular", "strike"]):
                op = UniversalPriceSanitizer.parse_numeric_price(pspec.get("price") or pspec.get("maxPrice"), currency=off_curr, domain=domain, source_type="jsonld")
                if op and op > (p_parsed or 0):
                    op_parsed = op

        if p_parsed and p_parsed > 0:
            norm_usd = convert_currency(p_parsed, off_curr, "USD")
            parsed_offers.append({
                "price": p_parsed,
                "original_price": op_parsed,
                "currency": off_curr,
                "in_stock": off_in_stock,
                "norm_usd": norm_usd
            })

    if not parsed_offers:
        return None

    # Filter in-stock offers first
    in_stock_offers = [o for o in parsed_offers if o["in_stock"]]
    if in_stock_offers:
        winning_offer = min(in_stock_offers, key=lambda o: o["norm_usd"])
    else:
        winning_offer = min(parsed_offers, key=lambda o: o["norm_usd"])

    price = winning_offer["price"]
    original_price = winning_offer["original_price"]
    currency = winning_offer["currency"]
    in_stock = winning_offer["in_stock"]

    if not in_stock:
        if price and price > 0:
            price, original_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, original_price)
    elif not price or price <= 0:
        return None
    else:
        # Validate price / MSRP invariant
        price, original_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, original_price)

    # Image extraction
    img_data = node.get("image")
    image_url: Optional[str] = None
    image_candidates: List[str] = []

    if isinstance(img_data, str):
        image_url = upgrade_cdn_image_url(img_data)
        image_candidates.append(image_url)
    elif isinstance(img_data, list):
        for im in img_data:
            if isinstance(im, str):
                up = upgrade_cdn_image_url(im)
                image_candidates.append(up)
            elif isinstance(im, dict):
                src = im.get("url") or im.get("contentUrl")
                if src:
                    up = upgrade_cdn_image_url(str(src))
                    image_candidates.append(up)
        if image_candidates:
            image_url = image_candidates[0]
    elif isinstance(img_data, dict):
        src = img_data.get("url") or img_data.get("contentUrl")
        if src:
            image_url = upgrade_cdn_image_url(str(src))
            image_candidates.append(image_url)

    # Rating & Reviews
    rating: Optional[float] = None
    review_count: Optional[int] = None
    agg_rating = node.get("aggregateRating")
    if isinstance(agg_rating, dict):
        try:
            r_val = agg_rating.get("ratingValue")
            if r_val is not None:
                rating = float(r_val)
            c_val = agg_rating.get("reviewCount") or agg_rating.get("ratingCount")
            if c_val is not None:
                review_count = int(c_val)
        except Exception:
            pass

    return ScrapedData(
        title=title.strip(),
        price=price,
        original_price=original_price,
        currency=currency,
        in_stock=in_stock,
        image_url=image_url,
        image_candidates=image_candidates,
        rating=rating,
        review_count=review_count,
        brand=brand,
        sku=str(sku) if sku else None,
        store_domain=domain,
        url=url,
        resolution_layer="L2_SCHEMA_JSONLD",
        winning_selector="schema.org:JSON-LD"
    )
