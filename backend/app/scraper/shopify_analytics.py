"""
The product Shopify's own analytics block names for a page.

Every Shopify storefront prints its web-pixel bootstrap on a product page:

    initData: {..., "productVariants":[{"price":{"amount":32.0,"currencyCode":"USD"},
                "product":{"title":"Gymshark 700ml Metal Insulated Straw Bottle - Black","vendor":"...","id":"6806920200394",
                           "url":"\\/products\\/gymshark-700ml-bottle-bottles-black-aw26", ...}, "sku":"...", "title":"One Size"}], ...}

Pages that ship no `<title>`, `og:title`, JSON-LD name or `<h1>` (the shop's checkout-domain copy of a product page, a theme that renders its heading
client-side) still carry the product's real name there. It is only used to NAME a product whose price some other reader already found, and only when:
  * the entry's product URL is the requested page's own `/products/<handle>` (identity), and
  * the price that reader found equals the amount Shopify states for that product (the price belongs to this product).
It never supplies a price and never guesses a name.
"""
import json
import re
from typing import Optional
from urllib.parse import unquote, urlparse

_PRODUCTS_HANDLE_RE = re.compile(r"/products/([^/?#]+)", re.I)
# {"price":{"amount":32.0,"currencyCode":"USD"},"product":{...flat object...}
_VARIANT_ENTRY_RE = re.compile(
    r'\{\s*"price"\s*:\s*\{\s*"amount"\s*:\s*"?([\d.]+)"?\s*,\s*"currencyCode"\s*:\s*"([A-Z]{3})"\s*\}\s*,\s*"product"\s*:\s*(\{[^{}]*\})'
)


def product_handle(url: str) -> Optional[str]:
    """The `<handle>` of a `/products/<handle>` URL (any locale prefix / collection prefix), lower-cased, or None."""
    m = _PRODUCTS_HANDLE_RE.search(urlparse(url or "").path or "")
    return unquote(m.group(1)).lower() if m else None


def analytics_title_for_price(html: str, url: str, price: Optional[float]) -> Optional[str]:
    """
    The product title Shopify's analytics block gives for THIS url's product, or None. When `price` is given it must equal the amount stated for
    that product (so a title is never attached to a price that came from some other product's JSON).
    """
    handle = product_handle(url)
    if not handle or not html or "productVariants" not in html:
        return None
    title: Optional[str] = None
    amounts = []
    for amount, _currency, product_json in _VARIANT_ENTRY_RE.findall(html[:900_000]):
        try:
            product = json.loads(product_json)
        except ValueError:
            continue
        product_url = product.get("url") if isinstance(product, dict) else None
        if not isinstance(product_url, str) or product_handle(product_url) != handle:
            continue
        name = re.sub(r"\s+", " ", str(product.get("title") or "")).strip()
        if not name:
            continue
        title = title or name
        try:
            amounts.append(float(amount))
        except ValueError:
            continue
    if not title:
        return None
    if price and not any(abs(a - price) <= max(0.005, price * 0.001) for a in amounts):
        return None
    return title
