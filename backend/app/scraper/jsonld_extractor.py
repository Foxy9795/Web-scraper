import json
import logging
import re
from typing import Optional, List, Dict, Any
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData, extract_domain
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.jsonld")

PRODUCT_TYPES = {
    "Product",
    "IndividualProduct",
    "ProductGroup",
    "ProductModel",
    "SomeProducts",
    "Vehicle",
    "Book",
    "SoftwareApplication"
}


def extract_schema_jsonld(html: str, url: str) -> Optional[ScrapedData]:
    """
    Universal Schema.org JSON-LD extractor.
    Extracts Product, Offer, PriceSpecification, and AggregateRating data
    from HTML <script type="application/ld+json">.
    """
    if not html:
        return None

    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", type=lambda t: t and "ld+json" in t.lower())

    for script in scripts:
        if not script.string:
            continue
        try:
            raw_text = script.string.strip()
            # Clean common syntax errors in inline scripts
            data = json.loads(raw_text)
        except Exception:
            continue

        item = _find_product_node(data)
        if item:
            scraped = _parse_product_node(item, url)
            if scraped and scraped.price and scraped.price > 0:
                return scraped

    return None


def _find_product_node(data: Any) -> Optional[Dict[str, Any]]:
    """Recursively traverses JSON-LD payload to find node with @type in PRODUCT_TYPES."""
    if isinstance(data, dict):
        obj_type = data.get("@type", "")
        if isinstance(obj_type, list):
            if any(t in PRODUCT_TYPES for t in obj_type):
                return data
        elif isinstance(obj_type, str) and obj_type in PRODUCT_TYPES:
            return data

        # Check mainEntity if page type
        if "mainEntity" in data:
            res = _find_product_node(data["mainEntity"])
            if res:
                return res

        # Check @graph array
        if "@graph" in data and isinstance(data["@graph"], list):
            for sub in data["@graph"]:
                res = _find_product_node(sub)
                if res:
                    return res

        # Check sub-properties
        for val in data.values():
            if isinstance(val, (dict, list)):
                res = _find_product_node(val)
                if res:
                    return res

    elif isinstance(data, list):
        for sub in data:
            res = _find_product_node(sub)
            if res:
                return res

    return None


def _parse_product_node(node: Dict[str, Any], url: str) -> Optional[ScrapedData]:
    """Extracts ScrapedData from a schema.org Product node."""
    title = node.get("name") or node.get("headline")
    if not title or not isinstance(title, str):
        return None

    # Offers extraction
    offers = node.get("offers")
    price: Optional[float] = None
    original_price: Optional[float] = None
    currency: str = "USD"
    in_stock: bool = True
    sku = node.get("sku") or node.get("productID")
    brand = None

    # Brand
    brand_node = node.get("brand")
    if isinstance(brand_node, dict):
        brand = brand_node.get("name")
    elif isinstance(brand_node, str):
        brand = brand_node

    domain = extract_domain(url)

    if isinstance(offers, dict):
        if offers.get("priceCurrency"):
            currency = str(offers.get("priceCurrency")).upper()

        raw_p = offers.get("price") or offers.get("lowPrice")
        price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=domain, source_type="jsonld")

        if offers.get("highPrice"):
            hp = UniversalPriceSanitizer.parse_numeric_price(offers.get("highPrice"), currency=currency, domain=domain, source_type="jsonld")
            if hp and price and hp > price:
                original_price = hp

        # Check priceSpecification for list/original price
        price_specs = offers.get("priceSpecification")
        if isinstance(price_specs, list):
            for ps in price_specs:
                if isinstance(ps, dict):
                    price_type = str(ps.get("priceType", "")).lower()
                    if any(k in price_type for k in ["list", "mrp", "original", "regular", "strike"]):
                        orig = UniversalPriceSanitizer.parse_numeric_price(ps.get("price") or ps.get("maxPrice"), currency=currency, domain=domain, source_type="jsonld")
                        if orig and price and orig > price:
                            original_price = orig
                            break
        elif isinstance(pspec := price_specs, dict):
            orig = UniversalPriceSanitizer.parse_numeric_price(pspec.get("price") or pspec.get("maxPrice"), currency=currency, domain=domain, source_type="jsonld")
            if orig and price and orig > price:
                original_price = orig

        avail = str(offers.get("availability", "")).lower()
        if any(k in avail for k in ["outofstock", "soldout", "discontinued", "backorder"]):
            in_stock = False

    elif isinstance(offers, list) and len(offers) > 0:
        first_offer = offers[0]
        if isinstance(first_offer, dict):
            if first_offer.get("priceCurrency"):
                currency = str(first_offer.get("priceCurrency")).upper()

            raw_p = first_offer.get("price") or first_offer.get("lowPrice")
            price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=currency, domain=domain, source_type="jsonld")

            if first_offer.get("highPrice"):
                hp = UniversalPriceSanitizer.parse_numeric_price(first_offer.get("highPrice"), currency=currency, domain=domain, source_type="jsonld")
                if hp and price and hp > price:
                    original_price = hp

            avail = str(first_offer.get("availability", "")).lower()
            if any(k in avail for k in ["outofstock", "soldout", "discontinued", "backorder"]):
                in_stock = False

    if not price or price <= 0:
        return None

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

    domain = extract_domain(url)

    return ScrapedData(
        title=title.strip(),
        price=price,
        original_price=original_price if (original_price and original_price > price) else None,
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
