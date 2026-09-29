import json
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from bs4 import BeautifulSoup

from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.price_sanitizer import UniversalPriceSanitizer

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
    description: Optional[str] = None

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

        soup = BeautifulSoup(html, "lxml")
        data = ScrapedData()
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

        # Universal DOM Stock Status Verification
        # Scope out-of-stock verification strictly to primary buybox elements or unambiguous full-page messages
        buybox_oos = soup.select_one(
            "#availability .a-color-state, #outOfStock, #outOfStock_feature_div, [id*='outOfStock'], "
            ".pdp-main .out-of-stock, .pdp-hero .sold-out, [data-testid='buybox'] .out-of-stock, "
            ".product-info-main .sold-out, [data-testid='oos-badge']"
        )
        if buybox_oos:
            data.in_stock = False
        else:
            full_dom_text = soup.get_text(separator=" ").lower()
            if any(k in full_dom_text for k in [
                "sorry, this item is out of stock",
                "this product is currently unavailable",
                "we don't know when or if this item will be back in stock",
                "cannot be shipped to your selected delivery location",
                "no featured offers available",
                "currently out of stock online",
            ]):
                data.in_stock = False

        # Out-of-stock listings must NEVER carry active selling prices into the system
        if not data.in_stock:
            data.price = None
            data.original_price = None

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

                        p = parse_numeric_price(raw_p, currency=data.currency, domain=self.domain, source_type="jsonld")
                        if p and not data.price:
                            data.price = p
                            data.winning_selector = "jsonld:schema.org/Product.offers.price"
                            try:
                                data.html_snapshot = json.dumps(off, default=str)[:1500]
                            except Exception:
                                pass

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
                data.title = og_title["content"].strip()

        # Image
        if not data.image_url:
            og_img = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
            if og_img and og_img.get("content"):
                data.image_url = og_img["content"].strip()
                data.image_candidates.append(data.image_url)

        # Price
        if not data.price:
            price_meta = (
                soup.find("meta", property="product:price:amount") or
                soup.find("meta", property="og:price:amount") or
                soup.find("meta", attrs={"name": "twitter:data1"})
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
        for pat in patterns:
            m = re.search(pat, html)
            if m:
                p = parse_numeric_price(m.group(1), currency=data.currency, domain=self.domain, source_type="embedded_js")
                if p and not data.price:
                    data.price = p
                    data.winning_selector = f"embedded_js:{pat[:25]}"
                    data.html_snapshot = html[max(0, m.start()-50):min(len(html), m.end()+150)]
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
                data.title = title_el.get_text(strip=True)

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

            p, orig = UniversalPriceSanitizer.extract_buybox_prices(
                soup=soup,
                custom_price_selectors=price_selectors,
                custom_strike_selectors=strike_selectors,
                currency=data.currency,
                domain=self.domain
            )
            if p:
                data.price = p
                data.winning_selector = "buybox:UniversalPriceSanitizer"
            if orig and (not data.original_price or orig > data.price):
                data.original_price = orig

        # Final invariant verification: MSRP > Selling Price
        data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)


StoreParser = BaseStoreParser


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

