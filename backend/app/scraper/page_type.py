"""
Does this page prove it is a single-product page?

A price read from visible markup (not from a Product's structured data) is only trustworthy on a product page. Terms-of-service pages,
blog articles and promo landing pages contain prices too. Evidence accepted, any one of:
  * schema.org Product / ProductGroup type in JSON-LD or microdata
  * og:type = product / og:product / product.item
  * an `itemprop="price"` element
  * a cart-add mechanism that does not depend on wording or language (a /cart/add form, data-add-to-cart, an add-to-cart id/class)
  * a visible, enabled add-to-cart / buy-now control, in English or one of the common store languages
"""
import json
import re
import unicodedata

from bs4 import BeautifulSoup

from app.scraper.stock_signals import _ADD_TO_CART_RE, has_active_purchase_control

_JSONLD_PRODUCT_RE = re.compile(r'"@type"\s*:\s*(?:"(?:Product|ProductGroup|IndividualProduct)"|\[[^\]]*"(?:Product|ProductGroup)"[^\]]*\])', re.I)
_MICRODATA_PRODUCT_RE = re.compile(r'itemtype\s*=\s*["\']https?://schema\.org/(?:Product|ProductGroup|IndividualProduct)["\']', re.I)
_OG_PRODUCT_RE = re.compile(r'<meta[^>]+property\s*=\s*["\']og:type["\'][^>]+content\s*=\s*["\'](?:og:)?product(?:\.item|\.group)?["\']', re.I)
_OG_PRODUCT_RE_REVERSED = re.compile(r'<meta[^>]+content\s*=\s*["\'](?:og:)?product(?:\.item|\.group)?["\'][^>]+property\s*=\s*["\']og:type["\']', re.I)
_ITEMPROP_PRICE_RE = re.compile(r'itemprop\s*=\s*["\']price["\']', re.I)
_CART_MECHANISM_RE = re.compile(
    r'(?:<form[^>]+action\s*=\s*["\'][^"\']*/cart/add'
    r'|<(?:button|input|a)\b[^>]*\bdata-(?:add-to-cart|addtocart)\b'
    r'|<(?:button|input)\b[^>]*\bname\s*=\s*["\']add-to-cart["\']'
    r'|<(?:button|input|a)\b[^>]*\bdata-(?:cy|testid|test|test-id|qa|automation-id)\s*=\s*["\'][^"\']*add-?to-?(?:cart|bag|basket)[^"\']*["\']'
    r'|<(?:button|input|a)\b[^>]*\bid\s*=\s*["\'](?:add-to-cart|addtocart|add_to_cart|product-addtocart-button)["\']'
    r'|<(?:button|input|a)\b[^>]*\bclass\s*=\s*["\'][^"\']*(?:add-to-cart|addtocart|btn-add-to|buy-now)[^"\']*["\'])',
    re.I,
)
# A <form> classed as the add-to-cart form (MUI storefronts render its button disabled until the page hydrates). Kept apart from _CART_MECHANISM_RE so that
# `looks_like_listing` still counts one control per button and not one more for the form around it.
_CART_FORM_RE = re.compile(r'<form\b[^>]*\bclass\s*=\s*["\'][^"\']*(?:add-to-cart|addtocart|add_to_cart)[^"\']*["\']', re.I)
_PLATFORM_PRODUCT_RE = re.compile(
    r'"variants"\s*:\s*\[\s*\{\s*"id"\s*:\s*\d+|ShopifyAnalytics\.meta|"productVariants"\s*:|Shopify\.product\b|"@type"\s*:\s*"ProductModel"',
    re.I,
)
_LOCALISED_BUY_RE = re.compile(
    r"in den warenkorb|ajouter au panier|a[nñ]adir al carrito|agregar al carrito|aggiungi al carrello|in winkelwagen|l[aä]gg i (?:varukorg|kundvagn)"
    r"|adicionar ao carrinho|dodaj do koszyka|カートに入れる|加入购物车|加入購物車|장바구니|kup teraz|jetzt kaufen|acheter maintenant|buy it now|order now|add to basket|add to trolley",
    re.I,
)


def has_product_evidence(html: str) -> bool:
    if not html:
        return False
    head = html[:900_000]
    if _JSONLD_PRODUCT_RE.search(head) or _MICRODATA_PRODUCT_RE.search(head):
        return True
    if _OG_PRODUCT_RE.search(head) or _OG_PRODUCT_RE_REVERSED.search(head) or _ITEMPROP_PRICE_RE.search(head):
        return True
    if _CART_MECHANISM_RE.search(head) or _CART_FORM_RE.search(head) or _PLATFORM_PRODUCT_RE.search(head):
        return True
    try:
        soup = BeautifulSoup(head, "lxml")
        if "__ecButtonContainer" in head and "in.store.asus.com" in head:
            from app.scraper.stores.asus import estore_offer
            if estore_offer(soup):
                return True
        if has_active_purchase_control(soup):
            return True
        return any(_LOCALISED_BUY_RE.search(el.get_text(" ", strip=True) or str(el.get("value", ""))) for el in soup.find_all(["button", "input", "a"]))
    except Exception:
        return False


LISTING_PURCHASE_CONTROLS = 5
_URL_PRODUCT_MARKERS = frozenset({"product", "products", "p", "pd", "pdp", "dp", "item", "ip", "prod", "product-detail", "productdetail"})


_YEAR_RUN_RE = re.compile(r"(?:19|20)\d{2}")


def _has_product_id(segment: str, strict: bool = False) -> bool:
    """
    A digit run or standard alphanumeric product ID (e.g. Amazon ASIN) in a URL segment that can be a product id.
    Loose: any run of 4+ digits or 10-char ASIN. Strict: 5+ digits, or four digits that are not a year
    ("/products/spring-sale-2024" names a sale, not a product).
    """
    seg_clean = segment.strip().lower()
    if re.fullmatch(r"b0[0-9a-z]{8}|[a-z0-9]{10}", seg_clean) and any(c.isdigit() for c in seg_clean) and any(c.isalpha() for c in seg_clean):
        return True
    runs = re.findall(r"\d+", segment)
    if not strict:
        return any(len(run) >= 4 for run in runs)
    return any(len(run) >= 5 or (len(run) == 4 and not _YEAR_RUN_RE.fullmatch(run)) for run in runs)


def url_declares_product(url: str, strict: bool = False) -> bool:
    u_lower = (url or "").lower()
    if re.search(r"/(?:dp|gp/product)/([a-z0-9]{10})(?:[/?#]|$)", u_lower):
        return True
    """
    The URL itself names one product: a product marker segment immediately followed by (or ending in) a numeric product id
    ("/products/15172/boys-sherwani", "/p/309676", "/product-detail/charminar-long-grain-rice-1234"). JavaScript storefronts often ship no
    product markup and render the buy button as a styled <div>, so the URL is the only evidence available.
    `strict` is for the places where the URL OVERRIDES other evidence of a listing (many buy buttons, an FAQ block): a year in a campaign slug
    ("/products/spring-sale-2024") is not an id there.
    """
    from urllib.parse import urlparse
    segments = [seg for seg in (urlparse(url or "").path or "").lower().split("/") if seg]
    for i, seg in enumerate(segments[:-1]):
        if seg in _URL_PRODUCT_MARKERS and _has_product_id(segments[i + 1], strict):
            return True
    if len(segments) >= 2 and segments[-2] in _URL_PRODUCT_MARKERS and _has_product_id(segments[-1], strict):
        return True
    # "/en-ca/product/<slug>/19178563" (Best Buy Canada): a product marker, a slug, and a final segment that is a bare product id
    return len(segments) >= 3 and any(seg in _URL_PRODUCT_MARKERS for seg in segments[:-2]) and bool(re.fullmatch(r"\d{5,}", segments[-1]))


def has_strong_product_evidence(html: str) -> bool:
    """Markup that declares a single product (JSON-LD / microdata Product, og:type product, itemprop=price). Buttons alone are weak evidence."""
    head = (html or "")[:900_000]
    return bool(_JSONLD_PRODUCT_RE.search(head) or _MICRODATA_PRODUCT_RE.search(head) or _OG_PRODUCT_RE.search(head)
                or _OG_PRODUCT_RE_REVERSED.search(head) or _ITEMPROP_PRICE_RE.search(head))


def looks_like_listing(html: str, url: str = "") -> bool:
    """
    A category / series / editorial page whose only "product evidence" is add-to-cart buttons: it has one per tile. A product page with weak
    evidence has one main buy control (plus perhaps a couple in a carousel). Five or more, with no markup declaring a product, is a listing.
    A URL that names one product id is not a listing, whatever number of buy controls the page repeats (sticky bar, pickup modal, per-variant
    copies): Wayfair /pdp/..-w006238502.html, The Toy Shop /p/091876, Best Buy Canada /product/<slug>/19178563.
    """
    if not html or has_strong_product_evidence(html) or url_declares_product(url, strict=True):
        return False
    head = html[:900_000]
    markup_controls = len(_CART_MECHANISM_RE.findall(head))
    if markup_controls >= LISTING_PURCHASE_CONTROLS:
        return True
    try:
        soup = BeautifulSoup(head, "lxml")
        labelled = 0
        for el in soup.find_all(["button", "input", "a"]):
            label = " ".join(filter(None, [el.get_text(" ", strip=True), str(el.get("value", "")), str(el.get("aria-label", ""))]))
            if _ADD_TO_CART_RE.search(label) or _LOCALISED_BUY_RE.search(label):
                labelled += 1
        # the two counts see the same buttons through different signals: the larger one is the number of controls
        if max(markup_controls, labelled) >= LISTING_PURCHASE_CONTROLS:
            return True
        return _is_tile_grid(soup)
    except Exception:
        return False


LISTING_PRODUCT_LINKS = 6
LISTING_DISTINCT_PRICES = 8
_MONEY_RE = re.compile(r"(?:[$€£₹¥]|\bRs\.?|\b(?:USD|EUR|GBP|INR|CAD|AUD))\s?\d[\d,]*(?:\.\d+)?")


def _is_tile_grid(soup: BeautifulSoup) -> bool:
    """
    A category page rendered as a grid of product tiles: many distinct links to product pages AND many distinct prices in the page body (header, footer
    and nav menus excluded), with no markup declaring one product. Purplle's "Hair Removal Cream & Powders" lists fourteen product links and seventeen
    prices behind only two add-to-cart buttons. Only reached for a page that no structured data and no product URL vouches for.
    """
    from urllib.parse import urlparse
    from app.scraper.price_sanitizer import strip_related_containers
    soup = strip_related_containers(soup)   # also drops header/footer/nav; a product page's own carousels and recommendation rows are not its grid
    product_paths = set()
    for a in soup.find_all("a", href=True):
        segments = [seg for seg in (urlparse(a["href"]).path or "").lower().split("/") if seg]
        if any(seg in _URL_PRODUCT_MARKERS for seg in segments[:-1]):
            product_paths.add("/".join(segments))
    if len(product_paths) < LISTING_PRODUCT_LINKS:
        return False
    return len(set(_MONEY_RE.findall(soup.get_text(" ")))) >= LISTING_DISTINCT_PRICES


_NON_PRODUCT_TYPES = frozenset({"collectionpage", "searchresultspage", "article", "newsarticle", "blogposting", "faqpage", "aboutpage", "contactpage", "itemlist"})
_STRONG_NON_PRODUCT_TYPES = frozenset({"collectionpage", "searchresultspage"})
_PRODUCT_TYPES = frozenset({"product", "productgroup", "individualproduct", "productmodel"})


def _types_of(node) -> set:
    raw = node.get("@type") if isinstance(node, dict) else None
    items = raw if isinstance(raw, list) else [raw]
    return {str(t).rsplit("/", 1)[-1].lower() for t in items if t}


# An FAQPage block is how a product page marks up its own "Questions about this item" section, so on its own it says nothing about what the page IS.
_SECTION_LEVEL_TYPES = frozenset({"faqpage"})


def _declares_one_product(html: str) -> bool:
    """og:type=product, or exactly one microdata Product scope (a grid of tiles has one per tile, and each tile carries its own itemprop=price)."""
    head = (html or "")[:900_000]
    return bool(_OG_PRODUCT_RE.search(head) or _OG_PRODUCT_RE_REVERSED.search(head) or len(_MICRODATA_PRODUCT_RE.findall(head)) == 1)


def declares_non_product_page(html: str, url: str = "") -> bool:
    """
    The page's own JSON-LD says, at its TOP LEVEL (or in its @graph), that it is a collection / search result / article / FAQ and declares no
    Product of its own. Products nested inside an ItemList belong to the listing, not to the page, so they do not make it a product page.
    An FAQPage block alone does not count when something else proves the page is ONE product: og:type=product, exactly one microdata Product, or a
    URL that names a single product id (`url_declares_product`, strict). A category page whose tiles carry itemprop=price plus an FAQ block for SEO stays
    a category page.
    """
    if not html:
        return False
    declared: set = set()
    # Magento puts priced Product schemas on each category tile. Its body class
    # identifies the page even when a retired product URL redirected here.
    if "catalog-category-view" in html or "catalogsearch-result-index" in html:
        body = re.search(r"<body\b[^>]*>", html, re.I)
        if body:
            element = BeautifulSoup(body[0], "lxml").body
            if element and {"catalog-category-view", "catalogsearch-result-index"}.intersection(element.get("class", [])):
                return True
    for block in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', html[:900_000], re.S | re.I):
        try:
            doc = json.loads(block.strip())
        except Exception:
            continue
        nodes = doc if isinstance(doc, list) else [doc]
        for node in nodes:
            declared |= _types_of(node)
            if isinstance(node, dict):
                for member in node.get("@graph") or []:
                    declared |= _types_of(member)
    if declared & _PRODUCT_TYPES:
        return False
    if declared & _STRONG_NON_PRODUCT_TYPES:
        return True   # the page says outright that it is a collection / search result, whatever products its list contains
    # FAQ / article / list markup often sits next to a product (and a store's own Product block may be malformed JSON that only the lenient extractor can
    # read), so these count only when no Product type appears anywhere in the page.
    stray = declared & _NON_PRODUCT_TYPES
    if not stray or _JSONLD_PRODUCT_RE.search(html[:900_000]):
        return False
    if stray <= _SECTION_LEVEL_TYPES and (_declares_one_product(html) or url_declares_product(url, strict=True)):
        return False   # a product page that also marks up its FAQ: Newegg (/p/N82E...), Williams-Sonoma and Pottery Barn (og:type product)
    return True


_CANONICAL_LINK_RE = re.compile(r"<link\b[^>]*\brel\s*=\s*[\"']?canonical[\"']?[^>]*>", re.I)
_HREF_ATTR_RE = re.compile(r"\bhref\s*=\s*[\"']([^\"']+)[\"']", re.I)
_SLUG_STOPWORDS = frozenset({"the", "and", "for", "with", "new", "www", "html", "htm", "php", "aspx", "shop", "buy", "online", "store", "page"})


def _word_tokens(text: str) -> set:
    """Lower-case ASCII words of 3+ letters ("Pokémon" -> "pokemon"); the stop words of a URL slug are dropped."""
    folded = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z]{3,}", folded) if w not in _SLUG_STOPWORDS}


def served_landing_page_for_product_url(html: str, url: str) -> bool:
    """
    The URL names one product, but the document is the store's own landing page: a discontinued product that redirects to the store home or a
    section page (Nintendo /us/store/products/<slug>-<id>/ -> the "Nintendo Store" home with a rail of game tiles; SPACES /products/<slug> -> the
    home page). Every price on such a page belongs to some tile, never to the requested product, and `url_declares_product` must not vouch for it.

    All of these must hold (each one alone is common on genuine product pages):
      * no markup that declares a product (JSON-LD / microdata Product, og:type product, itemprop=price);
      * the page's rel=canonical is on the same site and its path is a STRICT parent of the requested path ("/us/store/" of
        "/us/store/products/<slug>"), and that parent has no product marker of its own, while the remainder of the URL does;
      * the canonical does not still name the requested slug or id anywhere (WordPress "/?product=<slug>" is the same product);
      * the page's <title>, og:title and <h1> share no word with the URL's slug.
    A canonical that names a sibling (Amazon's parent ASIN), a shortened product path or a query-less variant is not a parent and never fires.
    """
    if not html or not url:
        return False
    head = html[:300_000]
    match = _CANONICAL_LINK_RE.search(head)
    href = _HREF_ATTR_RE.search(match.group(0)) if match else None
    if not href:
        return False
    from urllib.parse import urljoin, urlparse
    from app.scraper.trust import registrable_site
    requested, canonical = urlparse(url), urlparse(urljoin(url, href.group(1).strip().replace("&amp;", "&")))
    if registrable_site(requested.netloc) != registrable_site(canonical.netloc):
        return False
    wanted = [seg for seg in requested.path.lower().split("/") if seg]
    parent = [seg for seg in canonical.path.lower().split("/") if seg]
    if len(parent) >= len(wanted) or wanted[:len(parent)] != parent or any(seg in _URL_PRODUCT_MARKERS for seg in parent):
        return False
    rest = wanted[len(parent):]
    if not any(seg in _URL_PRODUCT_MARKERS for seg in rest):
        return False
    if rest[-1] in (canonical.path + "?" + canonical.query).lower():
        return False
    slug_words = _word_tokens(" ".join(seg.replace("_", "-") for seg in rest if seg not in _URL_PRODUCT_MARKERS))
    if not slug_words or has_strong_product_evidence(html):
        return False
    try:
        soup = BeautifulSoup(html[:900_000], "lxml")
        names = [soup.title.get_text(" ") if soup.title else ""]
        names += [m.get("content", "") for m in soup.find_all("meta", attrs={"property": "og:title"})]
        names += [h.get_text(" ") for h in soup.find_all("h1")]
    except Exception:
        return False
    return not (slug_words & _word_tokens(" ".join(names)))


_JSONLD_BLOCK_RE = re.compile(r'<script[^>]+type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)
_PRICE_KEYS = ("price", "lowPrice", "highPrice")


def _jsonld_nodes(value):
    if isinstance(value, dict):
        yield value
        for v in value.values():
            if isinstance(v, (dict, list)):
                yield from _jsonld_nodes(v)
    elif isinstance(value, list):
        for v in value:
            yield from _jsonld_nodes(v)


def _is_product_type(node: dict) -> bool:
    t = node.get("@type")
    types = t if isinstance(t, list) else [t]
    return any(x in ("Product", "ProductGroup", "IndividualProduct") for x in types)


def _positive_number(v) -> bool:
    try:
        return float(str(v).replace(",", "")) > 0
    except (TypeError, ValueError):
        return False


def has_priced_product_jsonld(html: str) -> bool:
    """
    True when the page's own JSON-LD declares a Product with an offer that states a positive price. A bot-wall or maintenance document never
    carries one, so a large page that does is a product page whatever else it mentions (reCAPTCHA field names, an auth0 data attribute, a 403 status).
    This says nothing about WHICH product it is: identity stays the trust gate's job.
    """
    if not html or "ld+json" not in html[:2_000_000].lower():
        return False
    for block in _JSONLD_BLOCK_RE.findall(html[:2_000_000]):
        if '"Product' not in block and '"IndividualProduct' not in block:
            continue
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for node in _jsonld_nodes(data):
            if not isinstance(node, dict) or not _is_product_type(node):
                continue
            for offer in _jsonld_nodes(node.get("offers")):
                if isinstance(offer, dict) and any(_positive_number(offer.get(k)) for k in _PRICE_KEYS):
                    return True
    return False
