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
from app.scraper.stock_signals import structured_stock
from app.services.currency import explicit_currency, infer_currency_from_domain_or_text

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

    documents = [_loads_jsonld(raw) for raw in _jsonld_script_texts(html)]
    references = _structured_references(documents)

    candidates: List[ScrapedData] = []
    domain = extract_domain(url)

    url_tokens = _url_identity_tokens(url)

    for data in documents:
        if data is None:
            continue

        product_nodes = _collect_all_product_nodes(data)
        listing_ids = {id(n) for n in _collect_listing_nodes(data)}
        for node in product_nodes:
            parsed = _parse_product_node(node, url, domain, html, references=references)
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
        1 if _identity_matches(c, url_tokens, url) else 0,
        1 if (c.in_stock_known and c.in_stock and c.price and c.price > 0) else 0,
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


def _identity_matches(data: ScrapedData, tokens: List[str], page_url: str = "") -> bool:
    """
    True when the candidate's own SKU / GTIN / node URL is referenced by the page URL (ASIN, ?sku=, ?variant=, slug, ...).
    Only node-specific identity fields are compared: every candidate carries the *page* URL on `data.url`.
    """
    hay = " ".join(filter(None, [data.sku, data.gtin])).lower()
    if any(token and token in hay for token in tokens):
        return True
    node_url = getattr(data, "_node_url", None)
    if node_url and page_url:
        np, pp = urlparse(node_url), urlparse(page_url)
        if np.path.rstrip("/").lower() == pp.path.rstrip("/").lower() and np.query and np.query == pp.query:
            return True
    return False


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
        types = obj_type if isinstance(obj_type, list) else [obj_type]
        types_list = [t.rsplit("/", 1)[-1].rsplit(":", 1)[-1].lower() for t in types if isinstance(t, str)]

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


def _structured_references(documents: list) -> dict:
    """Index definitions embedded in this page. Conflicting definitions are ambiguous."""
    definitions = {}
    pending = list(documents)
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, dict):
            identifier = item.get("@id")
            if isinstance(identifier, str) and len(item) > 1:
                if identifier in definitions and definitions[identifier] != item:
                    definitions[identifier] = None
                else:
                    definitions[identifier] = item
            pending.extend(item.values())
    return definitions


def _resolve_reference(value, references):
    if isinstance(value, dict) and isinstance(value.get("@id"), str):
        target = references.get(value["@id"])
        if target:
            return {**target, **value}
    return value


def _offer_price(value, declared, fallback, domain):
    stated = explicit_currency(value) if isinstance(value, str) else None
    if isinstance(declared, str):
        declared = declared.strip().upper()
    else:
        declared = None
    if stated and declared and stated != declared:
        return None, declared
    currency = stated or declared or fallback
    amount = UniversalPriceSanitizer.parse_numeric_price(value, currency=currency, domain=domain, source_type="jsonld")
    return amount, currency


def _selected_price_offers(html: str, offers: list[dict]) -> list[dict]:
    """Use a checked SKU's monetary label to identify its matching offer."""
    if 'sku-selector' not in html or len(offers) < 2:
        return offers
    soup = BeautifulSoup(html, "lxml")
    selected = soup.select('input[type="radio"][name="sku-selector"][checked]:not([disabled])')
    if len(selected) != 1 or not selected[0].get("id"):
        return offers
    label = soup.find("label", attrs={"for": selected[0]["id"]})
    if label is None:
        return offers
    text = label.get_text(" ", strip=True)
    code = explicit_currency(text)
    if not code:
        return offers
    amount = UniversalPriceSanitizer.parse_numeric_price(text, currency=code)
    matching = [offer for offer in offers if offer["currency"] == code and offer["price"] == amount]
    return matching or offers


def _parse_product_node(node: Dict[str, Any], url: str, domain: str, html: str = "", *, references: Optional[dict] = None) -> Optional[ScrapedData]:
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

    # Brand (fall back to parent isVariantOf when child variant omits it)
    brand_node = node.get("brand")
    if not brand_node and isinstance(node.get("isVariantOf"), dict):
        brand_node = node["isVariantOf"].get("brand")
    if isinstance(brand_node, dict):
        brand = brand_node.get("name")
    elif isinstance(brand_node, str):
        brand = brand_node

    references = references or {}
    offers = _resolve_reference(node.get("offers"), references)
    price: Optional[float] = None
    original_price: Optional[float] = None

    # Flatten offers into list of offer dicts
    offer_list: List[Dict[str, Any]] = []
    if isinstance(offers, dict):
        if "offers" in offers and isinstance(offers["offers"], list):
            parent_currency = offers.get("priceCurrency") or offers.get("currency")
            for child in offers["offers"]:
                child = _resolve_reference(child, references)
                if isinstance(child, dict) and parent_currency and not (child.get("priceCurrency") or child.get("currency")):
                    child = {**child, "priceCurrency": parent_currency}   # a sub-offer without its own currency is priced in the parent's (an INR page was labelled USD)
                offer_list.append(child)
        else:
            offer_list.append(offers)
    elif isinstance(offers, list):
        offer_list.extend(_resolve_reference(o, references) for o in offers if isinstance(o, dict))

    from app.services.currency import convert_currency

    # Extract price & currency from offer candidates as self-contained tuples
    parsed_offers: List[Dict[str, Any]] = []

    def _is_new(o: Dict[str, Any]) -> bool:
        cond = str(o.get("itemCondition", "")).lower()
        return not any(k in cond for k in ("used", "refurbished", "damaged"))

    # Used / refurbished offers must never set the "price" of a new item. Only fall back to them if nothing else exists.
    if any(_is_new(o) for o in offer_list):
        offer_list = [o for o in offer_list if _is_new(o)]

    for off in offer_list:
        if not isinstance(off, dict):
            continue
        declared = off.get("priceCurrency") or off.get("currency")
        stock = structured_stock(off.get("availability"))
        raw_p = off.get("price") or off.get("lowPrice")
        p_parsed, off_curr = _offer_price(raw_p, declared, currency, domain)
        currency_explicit = bool(declared or (isinstance(raw_p, str) and explicit_currency(raw_p)))

        # AggregateOffer.highPrice belongs to another offer, not to a list-price comparison.
        op_parsed = None
        pspec = off.get("priceSpecification")
        specs = pspec if isinstance(pspec, list) else [pspec]
        specs = [_resolve_reference(spec, references) for spec in specs]
        sale_prices = set()
        list_specs = []
        for spec in specs:
            if not isinstance(spec, dict):
                continue
            price_type = str(spec.get("priceType", "")).lower()
            if any(word in price_type for word in ("list", "mrp", "original", "regular", "strike", "msrp", "srp")):
                list_specs.append(spec)
                continue
            if (any(word in price_type for word in ("minimum", "maximum", "shipping", "installment", "subscription"))
                    or any(spec.get(key) is not None for key in ("billingDuration", "billingIncrement", "billingStart",
                                                                "referenceQuantity", "validForMemberTier"))
                    or "deliverycharge" in str(spec.get("@type", "")).lower()
                    or "paymentcharge" in str(spec.get("@type", "")).lower()):
                continue
            amount, code = _offer_price(spec.get("price"), spec.get("priceCurrency") or declared, currency, domain)
            if amount:
                stamped = bool(spec.get("priceCurrency") or declared or (isinstance(spec.get("price"), str) and explicit_currency(spec["price"])))
                sale_prices.add((amount, code, stamped))
        if not p_parsed and not raw_p and len({(amount, code) for amount, code, _ in sale_prices}) == 1:
            p_parsed, off_curr, _ = next(iter(sale_prices))
            currency_explicit = any(stamped for _, _, stamped in sale_prices)
        if p_parsed:
            list_prices = set()
            for spec in list_specs:
                amount, code = _offer_price(spec.get("price") or spec.get("maxPrice"), spec.get("priceCurrency"), off_curr, domain)
                if amount and code == off_curr and amount > p_parsed:
                    list_prices.add(amount)
            if len(list_prices) == 1:
                op_parsed = next(iter(list_prices))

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
                "currency_explicit": currency_explicit,
                "in_stock": stock is not False,
                "stock_known": stock is not None,
                "norm_usd": norm_usd
            })

    if not parsed_offers:
        return None

    parsed_offers = _selected_price_offers(html, parsed_offers)

    # Filter in-stock sellers after resolving the selected SKU.
    in_stock_offers = [o for o in parsed_offers if o["stock_known"] and o["in_stock"]]
    unknown_offers = [o for o in parsed_offers if not o["stock_known"]]
    winning_offer = _cheapest_offer(in_stock_offers or unknown_offers or parsed_offers)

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

    # Image extraction (fall back to parent isVariantOf when child variant omits it)
    img_data = node.get("image")
    if not img_data and isinstance(node.get("isVariantOf"), dict):
        img_data = node["isVariantOf"].get("image")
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
        price_source="PAGE_STRUCTURED" if winning_offer["currency_explicit"] else "PAGE_DOM",
    )
    offer_details.apply_to_scraped(data, winning_details)
    data._node_url = _as_plain_text(node.get("url"))  # type: ignore[attr-defined]
    if data.condition is None:
        data.condition = offer_details.condition_from_text(title) if offer_details.condition_from_text(title) not in (None, "new") else None
    return data
