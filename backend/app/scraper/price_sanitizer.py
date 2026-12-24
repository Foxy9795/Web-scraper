"""
PriceHound Gen 6 — Universal Price Sanitizer & Bulletproof Extraction Engine.

Permanently eliminates:
1. Unwarranted Cents Division (e.g. $1,249 MacBook -> $12.49)
2. Carousel & Cross-Sell Add-on Contamination ($9.99 HDMI cable instead of $899 TV)
3. Monthly Financing / EMI False Positives ($29.00/mo instead of $348.00 total)
4. Unit Pricing / Price-Per-Ounce False Positives ($0.45/oz instead of $18.99)
5. Discount Snippet First-Match Bugs ("Save $50 on $369.99" -> $50.00)
6. Strikethrough / Was-Price vs Selling Price Inversions
7. Localized International Decimal/Thousand Separator Confusion
"""

import re
import logging
from typing import Optional, Tuple, List, Dict, Any
from bs4 import BeautifulSoup, Tag

logger = logging.getLogger("pricehound.price_sanitizer")


_EXPLICIT_CURRENCY_RE = re.compile(r"[$₹€£¥]|\b(?:USD|EUR|GBP|CAD|AUD|INR|CHF|SEK|NOK|DKK|AED|SAR|BRL|MXN|JPY|CNY|SGD|NZD|PLN|TRY|ZAR|Rs\.?|kr|R\$|US\$)(?![A-Za-z])", re.I)
_REJECT_CONTEXT_RE = re.compile(
    r"(?:/|\bper\s+)\s*(?:mo|month|pm|week|bi-weekly|oz|fl\.?\s*oz|lb|count|ct|ea)\b|\b(?:from|as\s+low\s+as)\b|^\s*(?:save|coupon|up\s+to|discount|cashback|off)\b|%\s*off|\bx\s*\d",
    re.I,
)
_INSTALLMENT_RE = re.compile(r"\b\d{1,2}\s*(?:x|×)\s*[$₹€£¥]?\s*\d", re.I)
_RANGE_RE = re.compile(r"[\d.,]\s*(?:-|–|—|\bto\b)\s*[$₹€£¥]?\s*\d", re.I)

# Zero-decimal currencies where 1 unit = 1 minor unit (never divide by 100)
ZERO_DECIMAL_CURRENCIES = {
    "JPY", "KRW", "VND", "CLP", "HUF", "IDR", "PYG", "RWF", "UGX", "BIF", "DJF", "GNF", "KMF"
}

# Verified Shopify / Platform domains or patterns that internally represent prices in raw integer cents
KNOWN_SHOPIFY_CENTS_INDICATORS = [
    "myshopify.com", "cdn.shopify.com", "shopify", "allbirds.com", "gymshark.com",
    "alphaleteathletics.com", "kyliecosmetics.com"
]

MINOR_UNIT_SOURCES = frozenset({"shopify_variant", "shopify_analytics", "shopify_window"})
_PLAIN_DECIMAL_SOURCES = frozenset({"jsonld", "microdata", "meta", "opengraph"})
_DOT_THOUSANDS_CURRENCIES = frozenset({"IDR", "VND", "CLP", "COP", "ISK", "PYG", "UGX", "KRW", "JPY"})   # no minor unit: "299.000" is two hundred ninety-nine thousand, never 299

# Strikethrough / Outdated regular price HTML tags
STRIKETHROUGH_TAGS = {"del", "strike", "s"}

# Strikethrough / Outdated regular price class identifiers (case-insensitive)
STRIKETHROUGH_CLASS_KEYWORDS = [
    "was-price", "was_price", "strike", "strikethrough",
    "original-price", "original_price", "regular-price", "regular_price",
    "list-price", "list_price", "basisprice", "strike-price",
    "price-was", "priceview-regular-price", "pricing-price__regular-price",
    "a-text-price",
]
# Class names that mark a crossed-out price only as WHOLE tokens ("gold-price" and "household-price" must not match "old-price").
_STRIKE_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:old-price|old_price|oldprice|price-old|price--old|compare-at|compare_at|price__was)(?![a-z0-9])")

# Primary Buy-Box Containers in order of priority
BUYBOX_CONTAINER_SELECTORS = [
    "#corePriceDisplay_desktop_feature_div",
    "#corePrice_feature_div",
    "#apex_desktop",
    "#centerCol",
    "#priceblock_ourprice_row",
    "[data-testid='buybox']",
    "[data-testid='product-price']",
    ".pdp-main",
    ".pdp-hero",
    ".product-info-main",
    ".product-single__meta",
    ".product-details",
    ".product-hero",
    "#main-content",
    "main",
    "[itemtype*='Product']",
    "body"
]



# Class/id/data-testid fragments of containers that show OTHER products' prices (or non-price money text).
RELATED_CONTAINER_KEYWORDS = (
                    "carousel", "fbt", "frequently-bought", "recommended", "recommendation",
                    "recommendations", "upsell", "related", "sponsored", "accessory",
                    "accessories", "bundle-component", "warranty", "protection-plan",
                    "similar-items", "similarities", "sims", "dp-ads", "feed-carousel",
                    "financing", "installment", "unit-price", "reviews", "rhf",
                    # other products' prices that sit earlier in the DOM than the main buybox
                    "also-viewed", "alsoviewed", "also-bought", "also-like", "alsolike", "you-may", "youmay", "you-might",
                    "product-recs", "product-rec", "-recs", "_recs", "cross-sell", "crosssell", "recently-viewed", "recentlyviewed",
                    "customers-also", "people-also", "more-like", "more-from", "complete-the-look", "shop-the-look",
                    "similar-product", "similar-item", "similaritems", "other-products", "swiper-slide", "product-slider",
)


# An amount that is the threshold or the worth of a shipping/spend promotion, not the selling price: "FREE SHIPPING (UP TO $249 VALUE)",
# "Free delivery on orders over £39.99", "$99 min. spend", "Gift worth $50". Read from the words right around the amount (not the whole
# block), so a real price that merely sits near a delivery note stays eligible. Used by the text-scanning extractors (schemer, adaptive locator).
# The promo words must sit RIGHT before the amount ("orders over $50", "UP TO $249", "worth $50"): "Over-Ear Headphones $399.99" and "Up to 40 hours ... $199.99" are prices.
_PROMO_BEFORE_RE = re.compile(
    r"(?:\bup\s+to|\b(?:orders?|purchases?)\s+(?:of|over|above|from)|\b(?:over|above)|\bspend(?:\s+(?:of|over|above|at\s+least))?"
    r"|\bmin(?:imum|\.)?\s+(?:spend|purchase|order)(?:\s+of)?|\bworth|\bfree\s+(?:\w+\s+){0,2}(?:shipping|delivery)(?:\s+(?:on|for))?"
    r"|\b(?:rate|fee|charge|deposit|premium)\s+of|\bmember(?:ship)?\s+(?:rate|price|pricing))[\s:(\-–]*$"   # "A Member rate of $155 will be applied"
    # "Standard Delivery available for £3.99", "Shipping: $5.99", "Express delivery is available for most areas at $11.95"; a price label in between ("Fast shipping, our price: $49.99") ends it
    r"|\b(?:shipping|delivery)\b(?:\s+(?!(?:our|your|sale|now|price|total|deal|offer|special|regular|current|item|product)\b)\w+){0,6}\s*(?:for|from|costs?|is|at|:)\s*$",
    re.I,
)
_PROMO_AFTER_RE = re.compile(
    r"^\s*\)?\s*(?:value\b|worth\b|min\b|min\.|minimum\b|spend\b|and\s+up\b|off\b|shipping\b|will\s+be\s+(?:applied|charged|added)\b"
    r"|for\s+(?:all\s+)?orders\b|(?:express|standard)\s+(?:shipping|delivery)\b|(?:return|restocking|handling)\s+(?:fee|charge)\b)", re.I)
_ALTERNATE_PROMO_VALUE_RE = re.compile(r"[$£€₹¥]\s*\d[\d.,]*\s*/\s*$")


def is_promo_amount(text: str, start: int, end: int) -> bool:
    """True when the amount at text[start:end] is the threshold/worth of a shipping or spend promotion (see the note above)."""
    prefix = text[max(0, start - 64):start]
    # In "worth £450/€500" both currency amounts describe the contents.
    paired = _ALTERNATE_PROMO_VALUE_RE.search(prefix)
    if paired:
        prefix = prefix[:paired.start()]
    return bool(_PROMO_BEFORE_RE.search(prefix) or _PROMO_AFTER_RE.match(text[end:end + 16]))


_PRODUCT_ITEMTYPE_RE = re.compile(r"schema\.org/(?:Product|ProductGroup|IndividualProduct)\b", re.I)


_TITLE_SPLIT_RE = re.compile(r"\s+[|\u2013\u2014:\-]\s+|\s+by\s+", re.I)
_INVISIBLE_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")


def _fold(text: str) -> str:
    return re.sub(r"\s+", " ", _INVISIBLE_RE.sub("", text or "")).strip().lower()


def _scope_names_page_product(scope: Tag, root: Tag) -> bool:
    """
    True when the Product scope is where the page's own product is named: it contains the page's <h1>, or the product-name part of the page's
    og:title / <title> ("Go 2 Backpack" of "Go 2 Backpack | Converse") appears in its text. Only the FIRST part of a title counts and never the page's
    og:site_name: the store's name is on every tile of a brand store, so it names nothing. A lone microdata Product tile in a "you may also like"
    strip names some other product, so it never passes.
    """
    if scope.find("h1") is not None:
        return True
    site = root.find("meta", attrs={"property": "og:site_name"})
    site_name = _fold(str(site.get("content") or "")) if site is not None else ""
    names = [str(m.get("content") or "") for m in root.find_all("meta", attrs={"property": "og:title"})]
    title = root.find("title")
    if title is not None:
        names.append(title.get_text(" "))
    scope_text = _fold(scope.get_text(" "))
    for name in names:
        product_name = _TITLE_SPLIT_RE.split(_fold(name))[0].strip()
        if len(product_name) >= 4 and product_name != site_name and product_name in scope_text:
            return True
    return False


def sole_product_scope(root: Tag) -> Optional[Tag]:
    """
    The page's own microdata Product element: the ONLY top-level `itemscope itemtype=schema.org/Product` (one not nested in another itemscope), and
    the one that names the page's product (`_scope_names_page_product`). Its class list may carry a feature flag that merely contains a related-products
    keyword (Converse: `pdp-main__recommendations-with-scrollbars-enabled` on the element that wraps the whole product), so it is never treated as a
    related-products container. Two or more top-level Products mean tiles of a listing, which have no such claim.
    """
    top = [t for t in root.find_all(attrs={"itemscope": True})
           if _PRODUCT_ITEMTYPE_RE.search(str(t.get("itemtype") or "")) and not any(p.has_attr("itemscope") for p in t.parents if isinstance(p, Tag))]
    return top[0] if len(top) == 1 and _scope_names_page_product(top[0], root) else None


def strip_related_containers(soup: BeautifulSoup) -> BeautifulSoup:
    """Returns a copy of `soup` with header/footer/nav and every related-products / carousel / financing container removed."""
    clean = BeautifulSoup(str(soup), "lxml")
    for tag in clean.find_all(["header", "footer", "nav"]):
        tag.decompose()
    product_scope = sole_product_scope(clean)
    for tag in list(clean.find_all(True)):
        if tag.name in ("html", "body", "main", "head") or (hasattr(tag, "decomposed") and tag.decomposed):
            continue  # never strip a page-level wrapper because of a body/theme class
        if tag is product_scope:
            continue  # the product's own microdata scope (its descendants are still checked one by one)
        attrs = " ".join([" ".join(tag.get("class", []) if isinstance(tag.get("class"), list) else [str(tag.get("class", ""))]), str(tag.get("id", "")), str(tag.get("data-testid", ""))]).lower()
        if attrs.strip() and any(kw in attrs for kw in RELATED_CONTAINER_KEYWORDS):
            tag.decompose()
    return clean

_HIDDEN_STYLE_RE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:px|pt|em|rem)?(?![.\d])|(?:left|top|text-indent)\s*:\s*-\d{4,}", re.I)
# Visually hidden on purpose, for screen readers: real content (Amazon's `a-offscreen` holds the actual price), so these are never removed.
_SCREEN_READER_CLASSES = frozenset({"a-offscreen", "sr-only", "visually-hidden", "visuallyhidden", "screen-reader-text", "screenreader-only", "screen-reader-only", "hidden-accessibly", "u-hidden-visually"})


def strip_hidden_nodes(soup: BeautifulSoup) -> BeautifulSoup:
    """
    Returns a copy of `soup` without elements the visitor cannot see: the `hidden` attribute, inline display:none / visibility:hidden / font-size:0 /
    far off-screen positions, and <template> / <noscript>. Hidden elements carry other variants' prices, decoys and stale values.
    Deliberately NOT removed: aria-hidden (sites mark the visible price that way), opacity (used for fade-ins), and screen-reader classes.
    """
    clean = BeautifulSoup(str(soup), "lxml")
    for tag in clean.find_all(["template", "noscript"]):
        tag.decompose()
    for tag in list(clean.find_all(True)):
        if tag.name in ("html", "body", "head", "script", "style") or (hasattr(tag, "decomposed") and tag.decomposed):
            continue
        classes = {str(c).lower() for c in (tag.get("class") or [])}
        if classes & _SCREEN_READER_CLASSES:
            continue
        style = str(tag.get("style") or "")
        if tag.has_attr("hidden") or _HIDDEN_STYLE_RE.search(style):
            tag.decompose()
        elif _BIDI_OVERRIDE_RE.search(style) and _RTL_RE.search(style):
            _unscramble_bidi_price_text(tag)
    return clean


def _document_root(tag: Tag) -> Tag:
    node = tag
    while node.parent is not None:
        node = node.parent
    return node


_AD_LABEL_RE = re.compile(r"^(?:sponsored(?: ad| product)?|promoted|advertisement|ad)$", re.I)
_AD_TILE_MAX_NODES = 150     # a product tile is small; anything bigger than this around a price is the page, not a tile
_AD_TILE_MAX_TEXT = 200


def _in_ad_tile(element: Tag) -> bool:
    """
    True when `element` sits inside a small container (a product tile) that carries a "Sponsored" / "Promoted" / "Ad" label: a paid placement for
    ANOTHER product (Wayfair puts one above the buy box, with its own price and "was" price). Only containers of tile size are examined, so a page
    that merely shows an ad label somewhere is not disqualified.
    """
    from itertools import islice
    from bs4 import NavigableString
    for level, ancestor in enumerate(element.parents):
        if level >= 6 or ancestor.name in ("body", "html", "main", "[document]"):
            return False
        nodes = list(islice(ancestor.descendants, _AD_TILE_MAX_NODES))
        if len(nodes) >= _AD_TILE_MAX_NODES:
            return False
        if len(ancestor.get_text(" ", strip=True)) > _AD_TILE_MAX_TEXT:
            return False
        if any(isinstance(n, NavigableString) and _AD_LABEL_RE.match(str(n).strip()) for n in nodes):
            return True
    return False
# Anti-scraper trick: the markup spells a price backwards ("99.94$") and CSS direction:rtl + unicode-bidi:bidi-override paints it the right way round.
_BIDI_OVERRIDE_RE = re.compile(r"unicode-bidi\s*:\s*bidi-override", re.I)
_RTL_RE = re.compile(r"direction\s*:\s*rtl", re.I)
_PRICE_CHARS_RE = re.compile(r"^[\s\d.,' $€£¥₹]+$")


def _unscramble_bidi_price_text(tag: Tag) -> None:
    """Reverse the element's own text nodes back to what the visitor sees, but only when the text is nothing but price characters
    (digits, separators, a currency symbol): words and anything else are left exactly as written."""
    for node in list(tag.find_all(string=True, recursive=False)):
        text = str(node)
        if text.strip() and _PRICE_CHARS_RE.match(text) and any(ch.isdigit() for ch in text):
            node.replace_with(text[::-1])


class UniversalPriceSanitizer:
    """
    State-of-the-art price extraction and sanitization engine with multi-layer verification.
    """

    @staticmethod
    def is_disqualified_node(element: Tag) -> bool:
        """
        Determines if a DOM element is inside a carousel, accessory list, financing badge,
        unit-price container, or unrelated section.
        """
        if not element or not isinstance(element, Tag):
            return False

        # 1. Check direct tag attributes & class
        class_list = element.get("class", [])
        classes = " ".join(class_list).lower() if isinstance(class_list, list) else str(class_list).lower()
        el_id = str(element.get("id", "")).lower()
        data_testid = str(element.get("data-testid", "")).lower()

        # Check for financing / installment / unit-price / trade-in keywords
        for k in ["financing", "monthly", "installment", "affirm", "klarna", "afterpay", "emi", "unit-price", "price-per-unit", "trade-in", "trade_in", "tradein", "footnote", "subheading", "disclaimer",
                  "ribbon", "promo-banner", "bank-offer", "cashback"]:
            if k in classes or k in el_id or k in data_testid:
                return True

        # 2. Check text content for installment / unit pricing / trade-in indicators
        text = element.get_text(strip=True).lower()
        if re.search(r"(?:/|\bper\s+)\s*(?:mo|month|pm|week|bi-weekly|oz|fl\.?\s*oz|lb|count|ct|ea)\b", text, re.I):
            return True

        if re.search(r"\b(?:trade-in|trade\s+in|with\s+trade|after\s+trade|footnote|est\.?\s*payment)\b", text, re.I):
            return True

        if re.search(r"\b(?:save\s+[\$₹€£]|coupon|up\s+to\s+[\$₹€£]|cashback)\b", text, re.I) and not re.search(r"\b(?:now|price|pay)\b", text, re.I):
            return True
        # bank / card promotions name an amount that is never the selling price ("Get ₹4000 instant cashback on ... with eligible cards")
        if re.search(r"\b(?:cash\s*back|instant\s+(?:savings|discount)|bank\s+offer|with\s+eligible\s+(?:cards?|banks?))\b", text, re.I):
            return True

        # 2b. A product tile labelled "Sponsored" is another product's paid placement
        if _in_ad_tile(element):
            return True

        # 3. Check ancestor hierarchy for disqualified containers
        parent = element.parent
        depth = 0
        while parent and parent.name != "[document]" and depth < 18:
            if isinstance(parent, Tag):
                p_classes = " ".join(parent.get("class", [])).lower() if isinstance(parent.get("class"), list) else str(parent.get("class", "")).lower()
                p_id = str(parent.get("id", "")).lower()
                p_testid = str(parent.get("data-testid", "")).lower()
                p_tag = parent.name.lower() if parent.name else ""

                if p_tag in ["header", "footer", "nav"]:
                    return True

                if any(kw in p_classes or kw in p_id or kw in p_testid for kw in RELATED_CONTAINER_KEYWORDS):
                    if parent.has_attr("itemscope") and sole_product_scope(_document_root(parent)) is parent:
                        pass   # the page's own Product scope: see sole_product_scope
                    else:
                        return True

            parent = parent.parent
            depth += 1

        return False

    @staticmethod
    def is_strikethrough_node(element: Tag) -> bool:
        """Determines if a DOM element represents a crossed-out regular/list/was price (MSRP)."""
        if not element or not isinstance(element, Tag):
            return False

        if element.name and element.name.lower() in STRIKETHROUGH_TAGS:
            return True

        class_list = element.get("class", [])
        classes = " ".join(class_list).lower() if isinstance(class_list, list) else str(class_list).lower()
        el_id = str(element.get("id", "")).lower()

        for kw in STRIKETHROUGH_CLASS_KEYWORDS:
            if kw in classes or kw in el_id:
                return True
        if _STRIKE_TOKEN_RE.search(classes) or _STRIKE_TOKEN_RE.search(el_id):
            return True
        if str(element.get("data-price-type", "")).lower() in ("oldprice", "old_price"):
            return True   # Magento 2 marks the crossed-out price on the element itself

        # Check immediate parent
        parent = element.parent
        if parent and isinstance(parent, Tag):
            if parent.name and parent.name.lower() in STRIKETHROUGH_TAGS:
                return True
            p_classes = " ".join(parent.get("class", [])).lower() if isinstance(parent.get("class"), list) else str(parent.get("class", "")).lower()
            for kw in STRIKETHROUGH_CLASS_KEYWORDS:
                if kw in p_classes:
                    return True
            if _STRIKE_TOKEN_RE.search(p_classes):
                return True
            if str(parent.get("data-price-type", "")).lower() in ("oldprice", "old_price"):
                return True

        return False

    @staticmethod
    def parse_numeric_price(raw_val: Any, currency: str = "USD", domain: str = "", source_type: str = "generic") -> Optional[float]:
        """
        Parses a price. The hand-written rules below (`_parse_numeric_price_rules`) understand context words, ranges and
        installment text; the `price-parser` library understands locale number formats. The two are combined:

        * rules say "no price"  -> only accepted from price-parser when the text has an explicit currency marker;
        * the two disagree      -> price-parser wins for pure number formatting (e.g. "R$ 1.299,90" was read as 1.29 and
                                   "1.299" as 1.299 by the rules, a 1000x error).
        Non-string inputs (already numeric) keep the cents-normalisation path unchanged.
        """
        if isinstance(raw_val, (dict, list, tuple, set)):
            return None  # a container is never a price: str({"number": "65.00", ...}) used to be read as 6500
        if isinstance(raw_val, str) and _INSTALLMENT_RE.search(raw_val):
            return None  # "12 x $9.99" is a payment plan, not the price
        if (isinstance(raw_val, str) and source_type in _PLAIN_DECIMAL_SOURCES and (currency or "").upper() not in _DOT_THOUSANDS_CURRENCIES
                and re.fullmatch(r"\d+(?:\.\d+)?", raw_val.strip())):
            # machine-written markup (JSON-LD, microdata, meta tags) always uses "." for the decimal point; a 3-decimal string is not a thousands separator
            value = float(raw_val.strip())
            return value if value > 0 else None
        rules = UniversalPriceSanitizer._parse_numeric_price_rules(raw_val, currency, domain, source_type)
        if raw_val is None or isinstance(raw_val, (int, float)):
            return rules
        if source_type in MINOR_UNIT_SOURCES:
            return rules  # the source is declared to be in minor units; a number-format arbiter must not undo the /100
        text = str(raw_val).strip()
        if not text or len(text) > 80:
            return rules
        # Text that the rules deliberately reject (installments, "save $X", unit prices, fused model numbers) must stay rejected.
        if rules is None and not _EXPLICIT_CURRENCY_RE.search(text):
            return None
        if rules is None and _REJECT_CONTEXT_RE.search(text):
            return None
        try:
            from price_parser import Price
            lib = Price.fromstring(text, decimal_separator=None).amount_float
        except Exception:
            return rules
        if lib is None or lib <= 0:
            return rules
        if rules is None:
            return float(lib)
        if abs(lib - rules) > 0.005 and not _REJECT_CONTEXT_RE.search(text) and not _RANGE_RE.search(text):
            logger.debug(f"[PriceSanitizer] {text!r}: rules={rules} price-parser={lib}; using price-parser")
            return float(lib)
        return rules

    @staticmethod
    def _parse_numeric_price_rules(raw_val: Any, currency: str = "USD", domain: str = "", source_type: str = "generic") -> Optional[float]:
        """
        Parses numeric prices with strict protection against unwarranted cents division.
        """
        if raw_val is None:
            return None

        if isinstance(raw_val, (int, float)):
            val = float(raw_val)
            if val <= 0:
                return None
            return UniversalPriceSanitizer.safe_cents_normalization(val, str(raw_val), currency, domain, source_type)

        s = str(raw_val).strip()
        if not s:
            return None

        s_lower = s.lower()

        # Disqualify strings containing installment / unit price terms
        if re.search(r"(?:/|\bper\s+)\s*(?:mo|month|pm|week|bi-weekly|oz|fl\.?\s*oz|lb|count|ct|ea)\b", s_lower, re.I):
            # Extract all numeric candidate tokens (preserve currency symbol if attached)
            price_matches = list(re.finditer(r"((?:[\$₹€£]|USD|EUR|GBP|CAD|AUD|INR)?\s*[\d,]+(?:\.\d{2})?)", s, re.I))
            valid_candidates = []
            for m in price_matches:
                cand_str = m.group(1).strip()
                end_pos = m.end()
                trailing_text = s[end_pos:end_pos+20].lower()
                if not re.match(r"^\s*(?:/|\bper\s+)\s*(?:mo|month|pm|week|bi-weekly|oz|fl\.?\s*oz|lb|count|ct|ea)\b", trailing_text):
                    valid_candidates.append(cand_str)

            if valid_candidates:
                s = valid_candidates[0]
                s_lower = s.lower()
            else:
                return None

        if re.search(r"\b(?:from|as\s+low\s+as)\s+[\$₹€£]?\d+\.?\d*\s*/", s_lower, re.I):
            return None

        # 1. If price range (e.g. "$49.99 - $89.99" or "₹1,499 to ₹2,999"), extract first (low) number
        m_range = re.search(r'([\$₹€£]?\s*[\d,]+(?:\.\d{2})?)\s*(?:-|–|—|\bto\b)\s*[\$₹€£]?\s*([\d,]+(?:\.\d{2})?)', s, re.I)
        if m_range and not re.search(r'\b(?:model|part|sku|a\d|b\d)\b', s, re.I):
            s = m_range.group(1).strip()
            s_lower = s.lower()

        # 2. Strict guard against non-price strings with words, footnotes, or fused alphanumeric tokens
        has_currency_sym = bool(re.search(r'[\$₹€£¥]|(?:USD|EUR|GBP|CAD|AUD|INR|Rs\.?)\b', s, re.I))
        has_price_keyword = bool(re.search(r'\b(?:price|sale|now|pay|deal|our\s+price|your\s+price|mrp)\b', s_lower))

        # Check for numbers fused to words (e.g. 9iPhone, 16GB, 4K, 1080p, 512GB, 3D, iPhone16)
        if not has_currency_sym and re.search(r'(?:[a-zA-Z]+\d+|\d+[a-zA-Z]+)', s):
            tokens = re.split(r'\s+', s)
            standalone = [t for t in tokens if re.match(r'^[\$₹€£¥]?\d+(?:[.,]\d+)?$', t)]
            if not standalone:
                return None

        # Reject strings with descriptive words unless an explicit currency symbol or price keyword is present
        if not has_currency_sym and not has_price_keyword:
            alpha_words = [w for w in re.findall(r'[a-zA-Z]{2,}', s_lower) if w not in {"mrp", "vat"}]
            if len(alpha_words) >= 1:
                return None

        # If pure discount/coupon/cashback with no actual selling price, reject
        if re.search(r'^\s*(?:save|coupon|up\s+to|discount|cashback|off)\b', s_lower):
            if not re.search(r'\b(?:now|price|pay|sale)\b', s_lower):
                return None

        # 3. Prefer explicit selling price token ('now $45', 'sale $45', 'pay $45') over discount tokens ('save $15')
        now_token = re.search(r'(?:now|sale|current|deal|pay|our\s+price)\s*(?:is|:)?\s*[\$₹€£]\s*([\d,]+(?:\.\d{2})?)', s, re.I)
        if now_token:
            s = now_token.group(1)
        else:
            curr_token = re.search(r'(?:[\$₹€£]|(?:USD|EUR|GBP|CAD|AUD|INR))\s*([\d,]+(?:\.\d{2})?)', s, re.I)
            if curr_token and not re.search(r'^\s*[\$₹€£]?[\d,]+(?:\.\d{2})?\s*$', s):
                s = curr_token.group(1)

        # Clean non-numeric characters except period, comma, space
        s_clean = re.sub(r"[^\d., ]", " ", s)
        parts = s_clean.strip().split()
        if not parts:
            return None

        # Space thousands separator ONLY if parts strictly form a valid space-separated number (e.g. "1 299.99")
        if len(parts) > 1:
            raw_joined = "".join(parts)
            if re.match(r'^\d{1,3}(?:\s\d{3})+(?:[\.,]\d{2})?$', s_clean.strip()):
                s_clean = raw_joined
            else:
                # Disambiguate multiple numeric tokens: pick first token with decimal or first valid number
                dec_parts = [p for p in parts if "." in p or "," in p]
                s_clean = dec_parts[0] if dec_parts else parts[0]
        else:
            s_clean = parts[0]

        # International format resolution
        if "," in s_clean and "." in s_clean:
            if s_clean.rfind(",") > s_clean.rfind("."):
                # European format: 1.299,99 -> 1299.99
                s_clean = s_clean.replace(".", "").replace(",", ".")
            else:
                # US/UK/Indian format: 1,299.99 -> 1299.99
                s_clean = s_clean.replace(",", "")
        elif "," in s_clean and "." not in s_clean:
            subparts = s_clean.split(",")
            if len(subparts) == 2 and len(subparts[1]) == 2:
                # Decimal comma: 1299,99 -> 1299.99
                s_clean = s_clean.replace(",", ".")
            else:
                # Thousands comma: 12,999 -> 12999
                s_clean = s_clean.replace(",", "")

        try:
            val = float(s_clean)
            if val <= 0:
                return None
            return UniversalPriceSanitizer.safe_cents_normalization(val, s, currency, domain, source_type)
        except ValueError:
            return None

    @staticmethod
    def parse_price_range(raw_val: Any, currency: str = "USD", domain: str = "") -> Tuple[Optional[float], Optional[float]]:
        """
        Parses price ranges such as '$49.99 - $89.99' or '₹1,499 to ₹2,999',
        returning (low_price, high_price).
        """
        if not raw_val:
            return None, None

        s = str(raw_val).strip()
        parts = re.split(r'\s*(?:-|–|—|\bto\b)\s*', s, flags=re.I)
        if len(parts) >= 2:
            low = UniversalPriceSanitizer.parse_numeric_price(parts[0], currency=currency, domain=domain)
            high = UniversalPriceSanitizer.parse_numeric_price(parts[1], currency=currency, domain=domain)
            if low and high and high > low:
                return low, high
            if low:
                return low, None

        single = UniversalPriceSanitizer.parse_numeric_price(s, currency=currency, domain=domain)
        return single, None

    @staticmethod
    def safe_cents_normalization(
        val: float,
        raw_str: str,
        currency: str = "USD",
        domain: str = "",
        source_type: str = "generic"
    ) -> float:
        """
        Safely determines whether an integer price represents raw cents or a whole-unit price.
        
        STRICT INVARIANT:
        - Never divide by 100 for high-end electronics, TVs, laptops, or standard retailers.
        - Only divide by 100 if source is verified Shopify variant/analytics with integer cents,
          or explicitly declared in Schema.org priceSpecification.
        """
        curr = (currency or "USD").upper()
        if curr in ZERO_DECIMAL_CURRENCIES:
            return val

        # Explicit Shopify API or Analytics source with integer cents
        if source_type in ["shopify_variant", "shopify_analytics", "shopify_window"]:
            if val > 0 and (isinstance(val, int) or "." not in str(raw_str) or str(raw_str).endswith(".0")):
                return round(val / 100.0, 2)

        # Domain is a known Shopify DTC store (for internal JS states that use cents)
        if any(dom_kw in (domain or "").lower() for dom_kw in KNOWN_SHOPIFY_CENTS_INDICATORS):
            if source_type in ["embedded_state", "embedded_js"] and val >= 1000 and ("." not in str(raw_str) or str(raw_str).endswith(".0")):
                return round(val / 100.0, 2)

        # In all other cases (Amazon, Best Buy, Walmart, Newegg, B&H, Apple, Target, eBay, Croma, Flipkart, Schema.org),
        # $1249 is $1,249.00, NOT $12.49!
        return val

    @staticmethod
    def extract_element_price_text(element: Tag) -> str:
        """
        Extracts price text from a DOM element without fusing split integer/cents spans
        (e.g. `<span>$</span><span>199</span><span>00</span>` -> `"$ 199.00"` instead of `"$19900"`).
        """
        spaced = element.get_text(" ", strip=True)
        spaced = re.sub(r"\s+([.,]\d{2})\b", r"\1", spaced)
        m = re.fullmatch(r"([$£€₹¥]?\s*\d[\d,.]*)\s+(\d{2})(?:\s*([$£€₹¥]))?", spaced)
        if m:
            int_part, cents, trailing_sym = m.group(1), m.group(2), m.group(3) or ""
            sep = "," if ("." in int_part and len(int_part.rsplit(".", 1)[1]) == 3 and "," not in int_part) else "."
            spaced = f"{int_part}{sep}{cents}{(' ' + trailing_sym) if trailing_sym else ''}"
        return spaced

    @staticmethod
    def extract_buybox_prices(
        soup: BeautifulSoup,
        custom_price_selectors: Optional[List[str]] = None,
        custom_strike_selectors: Optional[List[str]] = None,
        currency: str = "USD",
        domain: str = "",
        trace: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Extracts (selling_price, original_price) scoped strictly to the primary buybox container,
        skipping all disqualified and carousel nodes.
        """
        if not soup:
            return None, None

        # 1. Locate primary container
        container = None
        for sel in BUYBOX_CONTAINER_SELECTORS:
            el = soup.select_one(sel)
            if el and len(el.get_text(strip=True)) > 5:
                container = el
                break

        search_root = container if container else soup

        # Decompose carousel, upsell, and recommendation containers from search root
        for bad_el in search_root.select(
            "#sims-consolidated-1_feature_div, #sims-consolidated-2_feature_div, "
            "#dp-ads-center-promo_feature_div, #dp-ads-middle-promo_feature_div, "
            "#desktop-dp-sims_feature_div, [id*='carousel'], [class*='carousel'], "
            "[data-carousel-container], [id*='similarities'], [id*='sponsored'], "
            "[id*='recommendations'], #rhf, #session-replenishment-container, "
            "#bundle-builder_feature_div, div[data-component-type='s-feed-carousel']"
        ):
            bad_el.decompose()

        # 2. Extract Selling Price
        selling_price = None
        selectors = (custom_price_selectors or []) + [
            ".apexPriceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
            "#corePrice_feature_div .a-price .a-offscreen",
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
            ".price"
        ]

        for sel in selectors:
            elements = search_root.select(sel)
            for el in elements:
                if UniversalPriceSanitizer.is_disqualified_node(el):
                    continue
                if UniversalPriceSanitizer.is_strikethrough_node(el):
                    continue

                raw_text = UniversalPriceSanitizer.extract_element_price_text(el)
                p = UniversalPriceSanitizer.parse_numeric_price(raw_text, currency=currency, domain=domain)
                if p and p > 0:
                    selling_price = p
                    if trace is not None:
                        trace["selector"] = sel  # replayable later (scraper/selector_memory.py)
                        trace["text"] = raw_text  # as printed on the page: its currency symbol is the page's own statement of the currency
                    break
            if selling_price:
                break

        # 3. Extract Strikethrough / List Price (MSRP)
        original_price = None
        strike_selectors = (custom_strike_selectors or []) + [
            "[data-selenium='regularPrice']",
            "[data-selenium='strikeThroughPrice']",
            "[data-test='product-price-strikethrough']",
            ".a-price.a-text-price .a-offscreen",
            ".basisPrice .a-offscreen",
            ".basisprice .a-offscreen",
            ".a-text-price .a-offscreen",
            ".pricing-price__regular-price",
            ".priceView-regular-price",
            ".strike-price",
            ".original-price",
            ".list-price",
            ".was-price",
            ".strike",
            ".strikethrough",
            "strike",
            "del",
            "s",
            ".price-was"
        ]

        for sel in strike_selectors:
            elements = search_root.select(sel)
            for el in elements:
                if UniversalPriceSanitizer.is_disqualified_node(el):
                    continue

                raw_text = UniversalPriceSanitizer.extract_element_price_text(el)
                orig = UniversalPriceSanitizer.parse_numeric_price(raw_text, currency=currency, domain=domain)
                if orig and selling_price and orig > selling_price:
                    original_price = orig
                    break
            if original_price:
                break

        return UniversalPriceSanitizer.validate_price_mrp_pair(selling_price, original_price)

    @staticmethod
    def extract_best_price_from_snippet(snippet: str, title: str = "", currency: str = "USD") -> Optional[float]:
        """
        Extracts the dominant selling price from a search snippet or product summary,
        prioritizing 'now $X' or '$X' over 'Save $50' or '$5.99 shipping'.
        """
        if not snippet:
            return None

        # Look for explicit price indicators: 'now $X', 'price: $X', 'buy for $X', 'special price: $X'
        explicit_match = re.search(r'(?:now|sale|buy\s+for|special\s+price|deal\s+price)\s*(?:is|:)?\s*[\$₹€£]?\s*([\d,]+(?:\.\d{2})?)', snippet, re.I)
        if explicit_match:
            p = UniversalPriceSanitizer.parse_numeric_price(explicit_match.group(1), currency=currency)
            if p and p > 0:
                return p

        # Find all price candidates in snippet + title
        combined = f"{snippet} {title}"
        candidates = re.findall(r'(?:₹|Rs\.?|INR|\$|£|€)\s*([\d,]+(?:\.\d{2})?)', combined)
        if not candidates:
            return None

        # Score candidates
        scored_prices = []
        for cand in candidates:
            p = UniversalPriceSanitizer.parse_numeric_price(cand, currency=currency)
            if not p or p <= 0:
                continue

            cand_escaped = re.escape(cand)
            is_discount = bool(re.search(rf'(?:save|off|discount|up\s+to|coupon)\s*[\$₹€£]?\s*{cand_escaped}', combined, re.I))
            is_shipping = bool(re.search(rf'{cand_escaped}\s*(?:shipping|delivery|handling)', combined, re.I))

            if is_discount or is_shipping:
                continue

            scored_prices.append(p)

        if scored_prices:
            return min(scored_prices)

        return None

    @staticmethod
    def validate_price_mrp_pair(price: Optional[float], original_price: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
        """
        Enforces invariant: original_price (MSRP) MUST be >= selling price.
        If the pair is inverted the *selling price is kept as read* and the implausible list price is discarded
        (never swapped: swapping silently turns an unrelated lower number into the selling price). A list price more
        than 10x the selling price is a scale/parse error and is discarded too. Missing/equal means "no markdown",
        recorded as original_price == price.
        """
        if not price or price <= 0:
            return None, None

        if original_price is not None:
            if original_price <= 0 or original_price < price or original_price > price * 10:
                original_price = price
        else:
            original_price = price

        return price, original_price
