import html as html_lib
import json
import logging
import re
from typing import Optional, List, Dict, Any
from urllib.parse import unquote, urlparse
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData, extract_domain
from app.services.image_resolver import normalize_product_image_url
from app.scraper import offer_details
from app.services.product_identity import normalize_mpn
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

    script_texts = _jsonld_script_texts(html)

    candidates: List[ScrapedData] = []
    domain = extract_domain(url)

    url_tokens = _url_identity_tokens(url)

    for raw_text in script_texts:
        data = _loads_jsonld(raw_text)
        if data is None:
            continue

        product_nodes = _collect_all_product_nodes(data)
        listing_ids = {id(n) for n in _collect_listing_nodes(data)}
        for node in product_nodes:
            parsed = _parse_product_node(node, url, domain, html)
            if parsed and ((parsed.price and parsed.price > 0) or (not parsed.in_stock)):
                parsed._from_listing = id(node) in listing_ids  # type: ignore[attr-defined]
                candidates.append(parsed)

    if not candidates:
        return None

    if len(candidates) >= 2 and all(getattr(c, "_from_listing", False) for c in candidates):
        # Two or more products, all inside an ItemList/carousel: a category or landing page. (A single-item ItemList is how some
        # stores wrap their one product, so that case stays a product page.)
        return None

    # Prefer the variant whose SKU/GTIN/URL matches the PDP, then quality.
    candidates.sort(key=lambda c: (
        0 if getattr(c, "_from_listing", False) else 1,  # a product inside an ItemList/carousel is not the page's product
        1 if _identity_matches(c, url_tokens) else 0,
        1 if (c.in_stock and c.price and c.price > 0) else 0,
        1 if (c.price and c.price > 0) else 0,
        1 if c.image_url else 0,
        1 if c.original_price and c.original_price > (c.price or 0) else 0,
        len(c.title or "")
    ), reverse=True)

    return candidates[0]


def _jsonld_script_texts(html: str) -> List[str]:
    """The text of every JSON-LD script block. frostwork reads them in one streaming pass without building a DOM (about 50x faster than parsing the page);
    BeautifulSoup is the fallback for anything it refuses."""
    try:
        import frostwork   # declared in requirements.txt
        return [t for t in frostwork.extract(html, ['script[type*="ld+json" i]::text'])[0] if t]
    except Exception:
        logger.debug("jsonld_extractor._jsonld_script_texts: frostwork unavailable, using BeautifulSoup", exc_info=True)
        soup = BeautifulSoup(html, "lxml")
        return [s.string or s.get_text() for s in soup.find_all("script", type=lambda t: t and "ld+json" in t.lower())]


def _loads_jsonld(raw_text: Optional[str]) -> Any:
    if not raw_text:
        return None
    text = raw_text.strip().replace("\r\n", "\n")
    text = re.sub(r"<!\[CDATA\[|\]\]>", "", text)
    text = html_lib.unescape(text)
    text = re.sub(r"(?m)^\s*//.*$", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    for candidate in (text, re.sub(r",\s*([}\]])", r"\1", text)):
        try:
            return json.loads(candidate, strict=False)
        except Exception:
            logger.debug("jsonld_extractor._loads_jsonld: ignored error", exc_info=True)
    m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", text)
    start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if not m and start < 0:
        return None
    if start >= 0:
        try:
            clean_sub = re.sub(r",\s*([}\]])", r"\1", text[start:])
            obj, _ = json.JSONDecoder(strict=False).raw_decode(clean_sub)
            if isinstance(obj, (dict, list)) and obj:
                return obj
        except Exception:
            pass
    blob = re.sub(r",\s*([}\]])", r"\1", m.group(1) if m else text[start:])   # no closing bracket at all: a cut-off block, left for the repair step
    try:
        return json.loads(blob, strict=False)
    except Exception:
        pass
    # Last resort: a block that is almost JSON (a missing quote or comma, a cut-off tail, stray text). json-repair completes it; the extractor
    # then judges the data like any other block, so a repaired block with no usable product node still yields nothing.
    try:
        from json_repair import repair_json   # declared in requirements.txt
        repaired = repair_json(blob, return_objects=True)
        return repaired if isinstance(repaired, (dict, list)) and repaired else None
    except Exception:
        return None


def _as_plain_text(value: Any) -> Optional[str]:
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, list) and value:
        return _as_plain_text(value[0])
    if isinstance(value, dict):
        return _as_plain_text(value.get("@value") or value.get("name") or value.get("text"))
    return None


def _url_identity_tokens(url: str) -> List[str]:
    parsed = urlparse(url or "")
    tokens: List[str] = []
    path = unquote(parsed.path or "").lower()
    asin = re.search(r"/dp/([a-z0-9]{10})", path, re.I)
    if asin:
        tokens.append(asin.group(1).lower())
    sku_q = re.search(r"(?:sku|pid|productid|itemid)=([a-z0-9\-_.]+)", (parsed.query or ""), re.I)
    if sku_q:
        tokens.append(sku_q.group(1).lower())
    slug = path.rstrip("/").split("/")[-1]
    if slug and len(slug) >= 4:
        tokens.append(re.sub(r"\.[a-z0-9]+$", "", slug))
    return tokens


def _identity_matches(data: ScrapedData, tokens: List[str]) -> bool:
    """
    True when the candidate's own SKU / GTIN is referenced by the page URL (ASIN, ?sku=, slug, ...).
    Only identity fields are compared: every candidate carries the *page* URL, so matching on that would
    make all variants "match" and defeat the purpose.
    """
    hay = " ".join(filter(None, [data.sku, data.gtin])).lower()
    return any(token and token in hay for token in tokens)


_RELATED_KEYS = {"isSimilarTo", "isRelatedTo", "isAccessoryOrSparePartFor", "isConsumableFor", "relatedLink", "isVariantOf_"}


def _collect_listing_nodes(data: Any) -> List[Dict[str, Any]]:
    """Product nodes that live inside an ItemList (category/carousel), i.e. not the page's own product."""
    found: List[Dict[str, Any]] = []
    if isinstance(data, dict):
        if "itemListElement" in data and isinstance(data["itemListElement"], list):
            for el in data["itemListElement"]:
                found.extend(_collect_all_product_nodes(el.get("item") if isinstance(el, dict) and "item" in el else el))
        for k, v in data.items():
            if k != "itemListElement" and k not in _RELATED_KEYS and isinstance(v, (dict, list)):
                found.extend(_collect_listing_nodes(v))
    elif isinstance(data, list):
        for sub in data:
            found.extend(_collect_listing_nodes(sub))
    return found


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

        # Check hasVariant / model / isVariantOf  (isSimilarTo/isRelatedTo/accessory links are *other* products: skipped)
        for variant_key in ["hasVariant", "model", "isVariantOf"]:
            if variant_key in data and isinstance(data[variant_key], list):
                for sub in data[variant_key]:
                    found.extend(_collect_all_product_nodes(sub))

        # Recurse other dict values
        for k, v in data.items():
            if k not in ("@graph", "mainEntity", "itemListElement", "hasVariant", "model", "isVariantOf") and k not in _RELATED_KEYS:
                if isinstance(v, (dict, list)):
                    found.extend(_collect_all_product_nodes(v))

    elif isinstance(data, list):
        for sub in data:
            found.extend(_collect_all_product_nodes(sub))

    return found


def _cheapest_offer(offers: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    The cheapest of several parsed offers. Offers quoted in one currency are ranked by their own prices (no rate involved). Offers in
    different currencies are ranked in USD. An offer whose currency has no known exchange rate cannot be shown to be cheaper than anything
    (an unknown code used to count as 1.0 USD, so RUB 90 beat USD 2), so it only wins when no offer can be ranked, and then the page's
    first offer is kept rather than a guess.
    """
    if len({o["currency"] for o in offers}) == 1:
        return min(offers, key=lambda o: o["price"])
    rankable = [o for o in offers if o["norm_usd"] is not None]
    if rankable:
        return min(rankable, key=lambda o: o["norm_usd"])
    return offers[0]


def _parse_product_node(node: Dict[str, Any], url: str, domain: str, html: str = "") -> Optional[ScrapedData]:
    """Extracts and sanitizes ScrapedData from a schema.org Product node."""
    title = _as_plain_text(node.get("name") or node.get("headline"))
    if not title:
        return None

    currency = infer_currency_from_domain_or_text(domain)
    in_stock = True
    sku = _as_plain_text(node.get("sku") or node.get("productID") or node.get("mpn") or node.get("model"))
    gtin = _as_plain_text(
        node.get("gtin")
        or node.get("gtin13")
        or node.get("gtin12")
        or node.get("gtin14")
        or node.get("gtin8")
        or node.get("isbn")
    )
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
            parent_currency = offers.get("priceCurrency") or offers.get("currency")
            for child in offers["offers"]:
                if isinstance(child, dict) and parent_currency and not (child.get("priceCurrency") or child.get("currency")):
                    child = {**child, "priceCurrency": parent_currency}   # a sub-offer without its own currency is priced in the parent's (an INR page was labelled USD)
                offer_list.append(child)
        else:
            offer_list.append(offers)
    elif isinstance(offers, list):
        offer_list.extend([o for o in offers if isinstance(o, dict)])

    from app.services.currency import convert_currency

    # Extract price & currency from offer candidates as self-contained tuples
    parsed_offers: List[Dict[str, Any]] = []

    def _is_new(o: Dict[str, Any]) -> bool:
        cond = str(o.get("itemCondition", "")).lower()
        return not any(k in cond for k in ("used", "refurbished", "damaged"))

    # Used / refurbished offers must never set the "price" of a new item. Only fall back to them if nothing else exists.
    if any(_is_new(o) for o in offer_list):
        offer_list = [o for o in offer_list if _is_new(o)]

    currency_explicit = any(isinstance(o, dict) and (o.get("priceCurrency") or o.get("currency")) for o in offer_list)

    for off in offer_list:
        if not isinstance(off, dict):
            continue
        off_curr = str(off.get("priceCurrency") or off.get("currency") or currency).upper()
        avail = str(off.get("availability", "")).lower()
        off_in_stock = not any(k in avail for k in ["outofstock", "soldout", "discontinued", "backorder", "preorder", "presale", "comingsoon"])
        off_stock_known = bool(avail.strip())  # no availability key => the markup says nothing about stock

        raw_p = off.get("price") or off.get("lowPrice")
        p_parsed = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=off_curr, domain=domain, source_type="jsonld")

        # NOTE: AggregateOffer.highPrice is the most expensive *seller/variant*, not a list price / MRP, so it is
        # deliberately NOT used as original_price (that fabricated discounts). Only an explicit list-price spec is.
        op_parsed = None

        # Inspect priceSpecification
        pspec = off.get("priceSpecification")
        if not p_parsed and pspec:
            # Some offers state the selling price only inside priceSpecification (Sam's Club: UnitPriceSpecification without a priceType);
            # list / MRP / strikethrough entries are never the selling price.
            for ps in (pspec if isinstance(pspec, list) else [pspec]):
                if isinstance(ps, dict) and not any(k in str(ps.get("priceType", "")).lower() for k in ["list", "mrp", "original", "regular", "strike", "msrp", "srp", "minimum", "maximum"]):
                    ps_cur = str(ps.get("priceCurrency") or off_curr).upper()
                    candidate = UniversalPriceSanitizer.parse_numeric_price(ps.get("price"), currency=ps_cur, domain=domain, source_type="jsonld")
                    if candidate and candidate > 0:
                        p_parsed, off_curr = candidate, ps_cur
                        break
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

# VAT Resolution: Check if price excludes VAT (valueAddedTaxIncluded=false)
        vat_inc = off.get("valueAddedTaxIncluded")
        if vat_inc is None and isinstance(pspec, dict):
            vat_inc = pspec.get("valueAddedTaxIncluded")
        elif vat_inc is None and isinstance(pspec, list):
            for ps in pspec:
                if isinstance(ps, dict) and "valueAddedTaxIncluded" in ps:
                    vat_inc = ps.get("valueAddedTaxIncluded")
                    break

        if (vat_inc is False or str(vat_inc).lower() == "false") and p_parsed and p_parsed > 0:
            from app.scraper.vat_resolver import resolve_gross_price
            gross_p = resolve_gross_price(p_parsed, html, domain, off_curr)
            if gross_p and gross_p > p_parsed:
                p_parsed = gross_p
            if op_parsed and op_parsed > 0:
                gross_op = resolve_gross_price(op_parsed, html, domain, off_curr)
                if gross_op and gross_op > op_parsed:
                    op_parsed = gross_op

        if p_parsed and p_parsed > 0:
            norm_usd = convert_currency(p_parsed, off_curr, "USD")
            parsed_offers.append({
                "details": offer_details.details_from_jsonld_offer(off, off_curr, domain),
                "price": p_parsed,
                "original_price": op_parsed,
                "currency": off_curr,
                "in_stock": off_in_stock,
                "stock_known": off_stock_known,
                "norm_usd": norm_usd
            })

    if not parsed_offers:
        return None

    # Filter in-stock offers first
    in_stock_offers = [o for o in parsed_offers if o["in_stock"]]
    winning_offer = _cheapest_offer(in_stock_offers or parsed_offers)

    price = winning_offer["price"]
    original_price = winning_offer["original_price"]
    currency = winning_offer["currency"]
    in_stock = winning_offer["in_stock"]
    stock_known = winning_offer["stock_known"]
    winning_details = winning_offer["details"]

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

    image_entries = img_data if isinstance(img_data, list) else [img_data]
    for entry in image_entries:
        if isinstance(entry, dict):
            entry = entry.get("url") or entry.get("contentUrl") or entry.get("@id")
        # Resolves relative / protocol-relative URLs against the product page, then upgrades the CDN size.
        candidate = normalize_product_image_url(entry, url)
        if candidate and candidate not in image_candidates:
            image_candidates.append(candidate)
    if image_candidates:
        image_url = image_candidates[0]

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
            logger.debug("jsonld_extractor._parse_product_node: ignored error", exc_info=True)

    data = ScrapedData(
        title=title.strip(),
        price=price,
        original_price=original_price,
        currency=currency,
        in_stock=in_stock,
        in_stock_known=stock_known or in_stock is False,
        image_url=image_url,
        image_candidates=image_candidates,
        rating=rating,
        review_count=review_count,
        brand=brand,
        sku=str(sku) if sku else None,
        mpn=normalize_mpn(_as_plain_text(node.get("mpn"))) or normalize_mpn(_as_plain_text(node.get("model"))),
        gtin=str(gtin) if gtin else None,
        store_domain=domain,
        url=url,
        resolution_layer="L2_SCHEMA_JSONLD",
        winning_selector="schema.org:JSON-LD",
        # priceCurrency present in the markup -> currency is stated by the page; otherwise it was inferred from the domain
        price_source="PAGE_STRUCTURED" if currency_explicit else "PAGE_DOM",
    )
    offer_details.apply_to_scraped(data, winning_details)
    if data.condition is None:
        data.condition = offer_details.condition_from_text(title) if offer_details.condition_from_text(title) not in (None, "new") else None
    return data
