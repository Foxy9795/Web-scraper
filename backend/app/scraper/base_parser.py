import json

import logging

import re

from dataclasses import dataclass, field

from typing import List, Optional, Dict, Any

from bs4 import BeautifulSoup



from app.services.currency import infer_currency_from_domain_or_text

from app.services.image_resolver import (
    extract_product_image_candidates,
    is_valid_product_image_url,
    normalize_product_image_url,
    upgrade_cdn_image_url,
)

from app.scraper.price_sanitizer import UniversalPriceSanitizer

from app.scraper.stock_signals import page_says_unavailable



logger = logging.getLogger("pricehound.base_parser")





@dataclass

class ScrapedData:

    title: Optional[str] = None

    price: Optional[float] = None

    original_price: Optional[float] = None

    currency: str = "USD"

    in_stock: bool = True

    is_member_only: bool = False

    gated_notice: Optional[str] = None

    image_url: Optional[str] = None

    image_candidates: List[str] = field(default_factory=list)

    rating: Optional[float] = None

    review_count: Optional[int] = None

    raw_html: Optional[str] = None

    resolved_url: Optional[str] = None

    url: Optional[str] = None

    store_domain: Optional[str] = None

    resolution_layer: Optional[str] = None

    winning_selector: Optional[str] = None

    html_snapshot: Optional[str] = None

    scrape_error: Optional[str] = None

    brand: Optional[str] = None

    gtin: Optional[str] = None

    sku: Optional[str] = None

    mpn: Optional[str] = None   # manufacturer part number, normalised (services/product_identity.normalize_mpn); only from the page's own mpn/model field

    description: Optional[str] = None

    # Provenance (see scraper/trust.py): where the price came from, and whether the product identity

    # (ASIN/SKU/item id) was matched against the requested URL. Defaults to "read from the product page".

    price_source: Optional[str] = None

    identity_verified: bool = False

    # "agree" | "single" | "conflict": do independent on-page signals (OpenGraph, microdata) confirm the price? (scraper/corroboration.py)

    price_corroboration: Optional[str] = None

    # Where in the fetched HTML the price is spelled out (scraper/provenance.py); None = not locatable (e.g. read from a store API).

    price_witness: Optional[dict] = None

    # Did anything on the page actually say whether the item is in stock? `in_stock` stays a plain bool (legacy consumers

    # compare it with `is True/False`) but its default True is NOT evidence. Assigning `in_stock` after construction, or

    # constructing with in_stock=False, marks it known; a constructor True needs in_stock_known=True to count.

    in_stock_known: bool = False

    # stable | drifted | conflict — did the selector that read this listing's price last time still agree? (scraper/selector_memory.py)

    selector_status: Optional[str] = None

    # Offer details (scraper/offer_details.py): None = the page did not say. Never defaulted.

    condition: Optional[str] = None

    seller_name: Optional[str] = None

    seller_type: Optional[str] = None

    shipping_cost: Optional[float] = None

    shipping_note: Optional[str] = None

    free_shipping_threshold: Optional[float] = None

    price_valid_until: Optional[str] = None

    coupon_text: Optional[str] = None

    coupon_code: Optional[str] = None

    coupon_discount_pct: Optional[float] = None

    coupon_discount_amount: Optional[float] = None

    unit_price_text: Optional[str] = None

    subscription_price: Optional[float] = None

    availability_detail: Optional[str] = None

    variants_json: Optional[str] = None   # snapshot of the variants the page declared (services/variants_store.py), set by the cascade while the HTML is in hand

    condition_grade: Optional[str] = None

    return_days: Optional[int] = None

    return_policy_text: Optional[str] = None

    delivery_min_days: Optional[int] = None

    delivery_max_days: Optional[int] = None

    other_offer_price: Optional[float] = None   # a third-party seller's offer when the store itself has no buy box; never the listing's price
    # Where the page was rendered for (scraper/ship_signals.py). `ships_to_location`: False = the page says it cannot be delivered to `location_used`; None = unknown
    # (never defaulted to True). It is NOT a stock fact: a can't-ship notice leaves stock unknown instead of marking the item out of stock.
    ships_to_location: Optional[bool] = None
    location_used: Optional[str] = None

    # Keepa & Institutional Intelligence Fields
    ships_from: Optional[str] = None
    fulfillment_model: Optional[str] = None   # FIRST_PARTY | FULFILLED_BY_RETAILER | THIRD_PARTY_DIRECT
    seller_rating: Optional[float] = None
    seller_rating_count: Optional[int] = None
    is_buybox_winner: Optional[bool] = None
    used_price: Optional[float] = None
    refurbished_price: Optional[float] = None
    sales_rank: Optional[int] = None
    sales_category: Optional[str] = None



    def __post_init__(self):

        if self.in_stock is False:

            self.in_stock_known = True

        object.__setattr__(self, "_ready", True)



    def __setattr__(self, name, value):

        object.__setattr__(self, name, value)

        if name == "in_stock" and getattr(self, "_ready", False):

            object.__setattr__(self, "in_stock_known", True)



    @property

    def stock_status(self) -> str:

        if not self.in_stock_known:

            return "unknown"

        return "in_stock" if self.in_stock else "out_of_stock"



    def to_dict(self) -> Dict[str, Any]:

        return {

            "title": self.title,

            "price": self.price,

            "original_price": self.original_price,

            "currency": self.currency,

            "in_stock": self.in_stock,

            "is_member_only": self.is_member_only,

            "gated_notice": self.gated_notice,

            "image_url": self.image_url,

            "image_candidates": self.image_candidates,

            "rating": self.rating,

            "review_count": self.review_count,

            "resolved_url": self.resolved_url or self.url,

            "url": self.url or self.resolved_url,

            "store_domain": self.store_domain,

            "resolution_layer": self.resolution_layer,

            "winning_selector": self.winning_selector,

            "html_snapshot": self.html_snapshot,

            "scrape_error": self.scrape_error,

            "brand": self.brand,

            "gtin": self.gtin,

            "sku": self.sku,

            "description": self.description,

            "price_source": self.price_source,

            "identity_verified": self.identity_verified,

            "price_corroboration": self.price_corroboration,

            "price_witness": self.price_witness,

            "in_stock_known": self.in_stock_known,

            "stock_status": self.stock_status,
            "ships_to_location": self.ships_to_location,
            "location_used": self.location_used,

            "selector_status": self.selector_status,

            "condition": self.condition,

            "seller_name": self.seller_name,

            "seller_type": self.seller_type,

            "shipping_cost": self.shipping_cost,

            "shipping_note": self.shipping_note,

            "free_shipping_threshold": self.free_shipping_threshold,

            "price_valid_until": self.price_valid_until,

            "coupon_text": self.coupon_text,

            "coupon_code": self.coupon_code,

            "coupon_discount_pct": self.coupon_discount_pct,

            "coupon_discount_amount": self.coupon_discount_amount,

            "unit_price_text": self.unit_price_text,

            "subscription_price": self.subscription_price,

            "availability_detail": self.availability_detail,
            "ships_from": self.ships_from,
            "fulfillment_model": self.fulfillment_model,
            "seller_rating": self.seller_rating,
            "seller_rating_count": self.seller_rating_count,
            "is_buybox_winner": self.is_buybox_winner,
            "used_price": self.used_price,
            "refurbished_price": self.refurbished_price,
            "sales_rank": self.sales_rank,
            "sales_category": self.sales_category,
        }









def parse_numeric_price(

    raw_val: Any,

    currency: str = "USD",

    domain: str = "",

    source_type: str = "generic"

) -> Optional[float]:

    """

    Safely parses numeric prices from strings, numbers, or localized currency formatted values

    using the UniversalPriceSanitizer engine.

    """

    return UniversalPriceSanitizer.parse_numeric_price(

        raw_val=raw_val,

        currency=currency,

        domain=domain,

        source_type=source_type

    )


def extract_image_url(img, page_url: str = "") -> Optional[str]:
    """Return the best URL from a product image, including lazy-loaded variants."""
    if not img:
        return None
    candidates: List[str] = []
    for attr in ("data-zoom-image", "data-full-size-image-url", "data-large_image", "data-large-img", "data-original", "data-lazy-src", "data-src"):
        value = img.get(attr)
        if value:
            candidates.append(str(value).strip())
    for attr in ("data-srcset", "srcset"):
        raw = img.get(attr)
        if raw:
            ranked = []
            for part in str(raw).split(","):
                fields = part.strip().split()
                if not fields or fields[0].startswith("data:"):
                    continue
                match = re.fullmatch(r"([\d.]+)(w|x)", fields[1]) if len(fields) > 1 else None
                ranked.append((float(match.group(1)) if match else 1.0, fields[0]))
            candidates.extend(url for _, url in sorted(ranked, reverse=True))
    if img.get("src"):
        candidates.append(str(img.get("src")).strip())
    for raw in candidates:
        normalized = normalize_product_image_url(raw, page_url)
        if normalized and is_valid_product_image_url(normalized):
            return normalized
    return None





class BaseStoreParser:

    """

    Multi-Strategy Base Parser for e-commerce store listings:

    1. JSON-LD Schema.org Product Extraction

    2. OpenGraph / Microdata Meta Tag Extraction

    3. Embedded JavaScript State Regex Extraction

    4. Custom CSS Selector Cascade

    """



    def __init__(self, domain: str = ""):

        self.domain = (domain or "").lower().removeprefix("www.").strip()



    def parse(self, html: str, url: str = "") -> Optional[ScrapedData]:

        if not html:

            return None



        self._html = html
        soup = BeautifulSoup(html, "lxml")

        data = ScrapedData()
        data.url = url

        # Only pass the first 500 chars of HTML for currency detection to avoid

        # false positives from i18n/locale scripts deep in large SPA pages

        data.currency = infer_currency_from_domain_or_text(self.domain or url, html[:500])



        # Strategy 1: JSON-LD

        self._parse_json_ld(soup, data)



        # Strategy 2: OpenGraph & Meta Tags

        if not data.title or not data.price or not data.image_url:

            self._parse_meta_tags(soup, data)



        # Strategy 3: Embedded JS State

        if not data.title or not data.price:

            self._parse_embedded_js(html, data)



        # Strategy 4: CSS Selectors (Subclasses can override / extend)

        if not data.title or not data.price:

            self._parse_css_fallback(soup, data)



        # Strategy 5: a page with no heading, <title> or OpenGraph name at all (a Shopify checkout-domain copy, a client-rendered theme) still names its

        # product in Shopify's analytics block; used only for the product that block ties to this URL, and only when it states this very price.

        if not data.title and data.price:

            from app.scraper.shopify_analytics import analytics_title_for_price

            data.title = analytics_title_for_price(html, url, data.price) or data.title



        # Universal DOM Stock Status Verification

        # Scope out-of-stock verification strictly to primary buybox elements or unambiguous full-page messages

        buybox_oos = soup.select_one(

            "#availability .a-color-state, #outOfStock, #outOfStock_feature_div, [id*='outOfStock'], "

            ".pdp-main .out-of-stock, .pdp-hero .sold-out, [data-testid='buybox'] .out-of-stock, "

            ".product-info-main .sold-out, [data-testid='oos-badge'], .action.alert[title*='Notify me'], "

            "button[title*='Notify me'], a[title*='Notify me'], a.action.alert, button.action.alert"

        )

        # An Amazon "cannot be shipped to your selected delivery location" / "no featured offers" notice is about the place the request came from,

        # not about stock: record it as ships_to_location and leave stock unknown unless the same block also says the item is unavailable.

        from app.scraper.ship_signals import location_notice_state, location_used_from_soup

        _ships, _no_offer = location_notice_state(soup)

        if _ships is False:

            data.ships_to_location = False

        if (_ships is False or _no_offer) and not data.location_used:

            data.location_used = location_used_from_soup(soup)

        if buybox_oos and (_ships is False or _no_offer) and not re.search(

                r"currently unavailable|out of stock|back in stock|sold out|nicht verf", buybox_oos.get_text(" ", strip=True), re.I):

            buybox_oos = None

        from app.scraper.ship_signals import buying_options_only, mark_unknown_stock
        if buybox_oos is not None and buying_options_only(buybox_oos):
            buybox_oos = None
            data.price = None
            data.availability_detail = data.availability_detail or "no_featured_offer"
            mark_unknown_stock(data)
        if buybox_oos:

            data.in_stock = False

        else:

            from app.scraper.stock_signals import page_says_unavailable, NOT_YET_PHRASES

            # Store-specific wording is unambiguous; the generic "out of stock / sold out / notify me" wording also appears for other variants and in related-product
            # blocks, so it is only believed when the markup (JSON-LD / microdata) did not already state that this product is in stock.
            explicit_in_stock = data.in_stock_known and data.in_stock
            if data.availability_detail == "no_featured_offer":
                explicit_in_stock = True      # the page offers other sellers ("See All Buying Options"): its generic out-of-stock wording is not a statement about this item
            if data.availability_detail != "no_featured_offer" and page_says_unavailable(soup, (
                "sorry, this item is out of stock",
                "this product is currently unavailable",
                "we don't know when or if this item will be back in stock",
                "currently out of stock online",
            )) or (not explicit_in_stock and page_says_unavailable(soup, NOT_YET_PHRASES)):

                data.in_stock = False

        # When out of stock, preserve the displayed catalog price so users know what the retailer charges

        # Clean title & Reject 404 / Error Page titles

        if data.title:

            data.title = re.sub(r"\s+", " ", data.title).strip()

            if re.search(r"\b(?:404|not found|page not found|access denied|access forbidden)\b", data.title, re.I):

                data.title = None

                data.price = None

                return data



        # Upgrade image URL

        if data.image_url:

            data.image_url = upgrade_cdn_image_url(data.image_url)

            if data.image_url not in data.image_candidates:

                data.image_candidates.insert(0, data.image_url)



        # Capture container-scoped HTML snapshot for precise selector diagnostics

        if not data.html_snapshot:

            for sel in [

                "#corePriceDisplay_desktop_feature_div",

                "#corePrice_feature_div",

                "[data-testid='buybox']",

                "[data-testid='product-price']",

                ".pdp-main",

                ".price-box",

                ".product-info-main",

                ".product-single__meta",

                "main",

                "body"

            ]:

                target_container = soup.select_one(sel)

                if target_container:

                    data.html_snapshot = str(target_container)[:4000]

                    break

            if not data.html_snapshot:

                data.html_snapshot = html[:4000]




        return data if (data.title and (data.price and data.price > 0 or data.is_member_only)) else data







    def _parse_json_ld(self, soup: BeautifulSoup, data: ScrapedData):

        scripts = soup.find_all("script", type="application/ld+json")

        for s in scripts:

            if not s.string:

                continue

            try:

                content = json.loads(s.string.strip())

                items = content if isinstance(content, list) else [content]

                for item in items:

                    if isinstance(item, dict):

                        # Handle @graph wrapper

                        if "@graph" in item and isinstance(item["@graph"], list):

                            for g_item in item["@graph"]:

                                self._extract_product_from_json(g_item, data)

                        else:

                            self._extract_product_from_json(item, data)

            except Exception:

                continue



    def _extract_product_from_json(self, node: Dict[str, Any], data: ScrapedData):

        if not isinstance(node, dict):

            return

        ntype = node.get("@type", "")

        if ntype == "Product" or "Product" in str(ntype):

            if not data.title and "name" in node:

                data.title = str(node["name"])



            if not data.image_url and "image" in node:

                img = node["image"]

                if isinstance(img, list) and img:

                    first = img[0]

                    if isinstance(first, dict):

                        first_url = first.get("url") or first.get("contentUrl")

                        if first_url:

                            data.image_url = str(first_url)

                            data.image_candidates.append(str(first_url))

                    elif isinstance(first, str):

                        data.image_url = first

                        data.image_candidates.append(first)

                    for i in img[1:]:

                        if isinstance(i, str):

                            data.image_candidates.append(i)

                        elif isinstance(i, dict):

                            u = i.get("url") or i.get("contentUrl")

                            if u:

                                data.image_candidates.append(str(u))

                elif isinstance(img, dict):

                    src = img.get("url") or img.get("contentUrl")

                    if src:

                        data.image_url = str(src)

                        data.image_candidates.append(str(src))

                elif isinstance(img, str):

                    data.image_url = img

                    data.image_candidates.append(img)



            # Offers

            offers = node.get("offers")

            if offers:

                offer_list = offers if isinstance(offers, list) else [offers]

                for off in offer_list:

                    if isinstance(off, dict):

                        raw_p = off.get("price") or off.get("lowPrice")

                        if "priceCurrency" in off and off["priceCurrency"]:

                            data.currency = str(off["priceCurrency"]).upper()



                        pspec = off.get("priceSpecification")
                        if not raw_p and pspec:
                            if isinstance(pspec, dict):
                                raw_p = pspec.get("price")
                            elif isinstance(pspec, list):
                                for ps in pspec:
                                    if isinstance(ps, dict) and ps.get("price"):
                                        raw_p = ps.get("price")
                                        break

                        p = parse_numeric_price(raw_p, currency=data.currency, domain=self.domain, source_type="jsonld")

                        vat_inc = off.get("valueAddedTaxIncluded")
                        if vat_inc is None and isinstance(pspec, dict):
                            vat_inc = pspec.get("valueAddedTaxIncluded")
                        elif vat_inc is None and isinstance(pspec, list):
                            for ps in pspec:
                                if isinstance(ps, dict) and "valueAddedTaxIncluded" in ps:
                                    vat_inc = ps.get("valueAddedTaxIncluded")
                                    break
                        if (vat_inc is False or str(vat_inc).lower() == "false") and p and p > 0:
                            from app.scraper.vat_resolver import resolve_gross_price
                            gross_p = resolve_gross_price(p, getattr(self, "_html", "") or "", self.domain, data.currency)
                            if gross_p and gross_p > p:
                                p = gross_p

                        if p and not data.price:

                            data.price = p

                            data.winning_selector = "jsonld:schema.org/Product.offers.price"

                            try:

                                data.html_snapshot = json.dumps(off, default=str)[:1500]

                            except Exception:

                                logger.debug("base_parser._extract_product_from_json: ignored error", exc_info=True)



                        if "availability" in off:

                            avail = str(off["availability"]).lower()

                            if "outofstock" in avail or "soldout" in avail:

                                data.in_stock = False

                            elif "instock" in avail or "in_stock" in avail:

                                data.in_stock = True



                        # Extract original / list price from priceSpecification or highPrice if present

                        if off.get("highPrice"):

                            hp = parse_numeric_price(off.get("highPrice"), currency=data.currency, domain=self.domain, source_type="jsonld")

                            if hp and data.price and hp > data.price:

                                data.original_price = hp



                        pspec = off.get("priceSpecification")

                        if isinstance(pspec, dict):

                            orig = parse_numeric_price(pspec.get("maxPrice") or pspec.get("originalPrice") or pspec.get("price"), currency=data.currency, domain=self.domain, source_type="jsonld")

                            if orig and data.price and orig > data.price:

                                data.original_price = orig

                        elif isinstance(pspec, list):

                            for ps in pspec:

                                if isinstance(ps, dict):

                                    orig = parse_numeric_price(ps.get("price") or ps.get("maxPrice"), currency=data.currency, domain=self.domain, source_type="jsonld")

                                    if orig and data.price and orig > data.price:

                                        data.original_price = orig

                                        break



            # Fallback MRP from description if not yet found

            if not data.original_price and "description" in node and data.price:

                m_desc = re.search(r'(?:Rs\.?|MSRP:?\s*[\$₹€£]?|List Price:?\s*[\$₹€£]?)\s*([\d.,]+)', str(node["description"]), re.I)

                if m_desc:

                    orig = parse_numeric_price(m_desc.group(1))

                    if orig and orig > data.price:

                        data.original_price = orig



            # AggregateRating

            agg = node.get("aggregateRating")

            if isinstance(agg, dict):

                r_val = agg.get("ratingValue")

                r_count = agg.get("reviewCount") or agg.get("ratingCount")

                if r_val is not None:

                    try:

                        data.rating = float(r_val)

                    except ValueError:

                        pass

                if r_count is not None:

                    try:

                        data.review_count = int(r_count)

                    except ValueError:

                        pass



    def _parse_meta_tags(self, soup: BeautifulSoup, data: ScrapedData):

        # Title

        if not data.title:

            og_title = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "twitter:title"})

            if og_title and og_title.get("content"):

                site = soup.find("meta", property="og:site_name")

                data.title = _without_site_name(og_title["content"].strip(), (site.get("content") if site else "") or "")



        # Image

        if not data.image_url:

            for sel in [

                ".product-gallery img", ".product-media img", ".product-image img",

                ".xzoom1", "img[xoriginal]", "img[data-zoom-image]",

                ".hero img", ".product-hero img", ".main-image img",

                "img[src*='products-orphaned']", "img[src*='product_images/400x500']"

            ]:

                el = soup.select_one(sel)

                if el:

                    data.image_url = extract_image_url(el, data.resolved_url or data.url or "")

                    if data.image_url:
                        data.image_candidates.append(data.image_url)

                    if data.image_url:

                        break



            if not data.image_url:

                candidates = extract_product_image_candidates(soup, data.resolved_url or data.url or "")

                if candidates:
                    data.image_candidates.extend(candidates)
                    data.image_url = candidates[0]



        # Price. OpenGraph product tags are written `property="product:price:amount"` by most platforms, but the Next.js metadata API (Mercari)

        # and several CMS plugins write `name="product:price:amount"`: both spellings state the same thing.

        if not data.price:

            price_meta = (

                _meta_tag(soup, "product:price:amount")

                or _meta_tag(soup, "og:price:amount")

                or soup.find("meta", attrs={"name": "twitter:data1"})

            )

            if price_meta and price_meta.get("content"):

                p = parse_numeric_price(price_meta["content"])

                if p:

                    data.price = p

                    data.winning_selector = f"meta[{price_meta.get('property') or price_meta.get('name')}]"

                    data.html_snapshot = str(price_meta)[:1000]



    def _parse_embedded_js(self, html: str, data: ScrapedData):

        # Selling price patterns

        patterns = [

            r'"finalPrice"\s*:\s*"?([\d.,]+)"?',

            r'"currentPrice"\s*:\s*"?([\d.,]+)"?',

            r'"offerPrice"\s*:\s*"?([\d.,]+)"?',

            r'"salePrice"\s*:\s*"?([\d.,]+)"?',

            r'"price"\s*:\s*"?([\d.,]+)"?',

            r'"sellingPrice"\s*:\s*"?([\d.,]+)"?',

            r'"discountedPrice"\s*:\s*"?([\d.,]+)"?',

        ]

        page_title = data.title or _page_title(html)

        for pat in patterns:

            for m in re.finditer(pat, html):

                if not _embedded_hit_is_this_product(html, m, page_title):

                    continue  # e.g. {"name": "Cheap Socks", "price": 4.99} inside a recommendations blob

                src_type = "shopify_variant" if _is_shopify_minor_unit_hit(html, m) else "embedded_js"

                p = parse_numeric_price(m.group(1), currency=data.currency, domain=self.domain, source_type=src_type)

                if p and not data.price:

                    data.price = p

                    data.winning_selector = f"embedded_js:{pat[:25]}"

                    data.html_snapshot = html[max(0, m.start()-50):min(len(html), m.end()+150)]

                    break

            if data.price:

                break





        # Original / List Price patterns (MRP)

        orig_patterns = [

            r'"mrp"\s*:\s*"?([\d.,]+)"?',

            r'"originalPrice"\s*:\s*"?([\d.,]+)"?',

            r'"listPrice"\s*:\s*"?([\d.,]+)"?',

            r'"strikePrice"\s*:\s*"?([\d.,]+)"?',

            r'"highPrice"\s*:\s*"?([\d.,]+)"?',

            r'"regularPrice"\s*:\s*"?([\d.,]+)"?',

        ]

        if not data.original_price:

            for pat in orig_patterns:

                m = re.search(pat, html)

                if m:

                    orig = parse_numeric_price(m.group(1), currency=data.currency, domain=self.domain, source_type="embedded_js")

                    if orig and data.price and orig > data.price:

                        data.original_price = orig

                        break



        # Stock availability patterns

        stock_patterns = [

            r'"availability"\s*:\s*"(?:https?://schema.org/)?(OutOfStock|InStock)"',

            r'"inStock"\s*:\s*(true|false)',

            r'"outOfStock"\s*:\s*(true|false)',

            r'"listingStatus"\s*:\s*"([^"]+)"',

        ]

        for pat in stock_patterns:

            m = re.search(pat, html, re.I)

            if m:

                val = m.group(1).lower()

                if val in ["outofstock", "false"] or "out_of_stock" in val or "sold_out" in val:

                    data.in_stock = False

                    break

                elif val in ["instock", "true"]:

                    data.in_stock = True

                    break



    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):

        # Default generic CSS selectors

        if not data.title:

            title_el = soup.select_one("h1#title, h1.product-title, h1[itemprop='name'], h1, #productTitle, .pdp-title")

            if title_el:

                data.title = " ".join(title_el.get_text(" ", strip=True).split())   # the words of a heading may sit in separate elements

        if not data.title:

            # Last resort for pages that render the heading client-side: the <title> tag minus its " | Brand" / " - Brand" suffix.

            # Whatever is left still has to pass the trust gate (a bare brand or generic title is rejected there).

            tag = soup.find("title")

            if tag:

                head = re.split(r"\s+[|–—−-]\s+|\s+&ndash;\s+", tag.get_text(" ", strip=True))[0].strip()

                if len(head) >= 4:

                    data.title = head



        if not data.price:

            price_selectors = [

                ".apexPriceToPay .a-offscreen",

                "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",

                "#priceblock_ourprice",

                "#priceblock_dealprice",

                ".priceView-hero-price span",

                ".priceView-customer-price span",

                "div[data-testid='customer-price'] span",

                "div[data-automation-id='product-price'] span",

                "span[itemprop='price']",

                ".product__price",

                ".price--withoutTax",

                ".current-price",

                "span.price",

                "div.product-price",

                ".price",

                ".product-price",

                "li.price-current",

                "span.your-price span.value",

                "div[data-selenium='pricingPrice']"

            ]

            strike_selectors = [

                ".a-price.a-text-price .a-offscreen",

                ".priceView-regular-price",

                ".pricing-price__regular-price",

                ".strike-price",

                ".original-price",

                ".list-price",

                ".was-price",

                "strike",

                "del",

                ".price-was"

            ]



            trace: Dict[str, Any] = {}

            p, orig = UniversalPriceSanitizer.extract_buybox_prices(

                soup=soup,

                custom_price_selectors=price_selectors,

                custom_strike_selectors=strike_selectors,

                currency=data.currency,

                domain=self.domain,

                trace=trace,

            )

            if p:

                data.price = p

                data.winning_selector = f"css:{trace['selector']}" if trace.get("selector") else "buybox:UniversalPriceSanitizer"

                printed = str(trace.get("text") or "")

                if re.search(r"[£€₹]", printed):

                    # "£12.00" on a .com store: the symbol printed beside the price outranks the USD default (a country-code domain still wins)

                    data.currency = infer_currency_from_domain_or_text(self.domain, printed)

            if orig and (not data.original_price or orig > data.price):

                data.original_price = orig



        # Final invariant verification: MSRP > Selling Price

        data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)





StoreParser = BaseStoreParser





def _without_site_name(title: str, site_name: str) -> str:

    """`Item name by Mercari` -> `Item name`: only a trailing " by <the page's own og:site_name>" is removed, and never the whole title.

    (A " | Store" / " - Store" suffix is left alone: it is on a fifth of the stores and is not a price question.)"""

    site = re.sub(r"\s+", " ", site_name or "").strip()

    if not site:

        return title

    m = re.match(r"^(.{3,}?)\s+by\s+" + re.escape(site) + r"\s*$", title, re.I | re.S)

    return m.group(1).strip() if m else title





def _meta_tag(soup: BeautifulSoup, key: str):

    """A <meta> declared as property="<key>" or name="<key>" (both spellings are in use for OpenGraph product tags), or None."""

    return soup.find("meta", property=key) or soup.find("meta", attrs={"name": key})





_NAME_KEY_RE = re.compile(r'"(?:name|title|productName|product_name|displayName)"\s*:\s*"([^"\\]{3,160})"', re.I)





def _page_title(html: str) -> str:

    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I) or re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)

    return re.sub(r"<[^>]+>|\s+", " ", m.group(1)).strip() if m else ""





_SHOPIFY_VARIANT_MARKERS = ('"public_title"', '"compare_at_price"', '"inventory_management"', '"featured_image"')





def _is_shopify_minor_unit_hit(html: str, match: "re.Match") -> bool:

    """True for Shopify's own variant JSON, where an UNQUOTED integer price is in minor units (`"price":2940` = 29.40).

    Needs both the integer shape and Shopify variant-object markers next to it; a quoted or decimal price is already a normal amount."""

    raw = match.group(1).rstrip(".,")

    if not raw.isdigit():

        return False

    value_start = match.start(1)

    if value_start > 0 and html[value_start - 1] == '"':

        return False

    window = html[max(0, match.start() - 400): match.end() + 600]

    return any(marker in window for marker in _SHOPIFY_VARIANT_MARKERS)





def _embedded_hit_is_this_product(html: str, match: "re.Match", page_title: str) -> bool:

    """

    A `"price": 4.99` in embedded JSON only counts if the product object it belongs to is this page's product.

    Looks at the nearest "name"/"title" strings around the hit: when there are any and none resembles the page title,

    the price belongs to another product. With no neighbouring name (or no page title) the hit is accepted as before.

    """

    if not page_title:

        return True

    from app.scraper.dedup import calculate_token_similarity

    window = html[max(0, match.start() - 400): match.end() + 400]

    names = _NAME_KEY_RE.findall(window)

    if not names:

        # No product name next to the number: only Shopify's own variant JSON (minor units, no name per variant) is accepted that way.

        # A bare "salePrice" in some other script is as likely an accessory carousel's as this product's (OnePlus: a ₹2,499 adapter).

        return _is_shopify_minor_unit_hit(html, match)

    from app.scraper.entity_invariants import conflict



    def same(n: str) -> bool:

        if n.lower() in page_title.lower() or page_title.lower() in n.lower():

            return True

        return calculate_token_similarity(page_title, n) >= 0.5 and not conflict(page_title, n, None)

    nearest = min(names, key=lambda n: abs(window.find(n) - (match.start() - max(0, match.start() - 400))))

    return same(nearest)





def extract_domain(url: str) -> str:

    """Extract clean base domain from a URL."""

    from urllib.parse import urlparse

    try:

        parsed = urlparse(url)

        domain = parsed.netloc or parsed.path

        domain = domain.lower().split(":")[0]

        if domain.startswith("www."):

            domain = domain[4:]

        return domain

    except Exception:

        return ""



