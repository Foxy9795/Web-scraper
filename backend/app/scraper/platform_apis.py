"""
Platform product APIs: the public product JSON that a storefront platform serves for its own pages.

Shopify: https://<store>/products/<handle>.js  (prices in minor units, per-variant `available`) and https://<store>/cart.js (the session's currency).
Used only AFTER the HTML layers have failed: the page itself is market-aware (a /en-in/ storefront shows INR), the root JSON may not be.

WooCommerce: https://<store>/wp-json/wc/store/v1/products?slug=<slug>  (the public Store API every WooCommerce storefront ships; prices in minor units with the
store's own `currency_code` / `currency_minor_unit`, explicit `is_in_stock`). A variable product whose price is a range has no single price: refused.

Rules (tests/test_platform_apis.py): identity = the handle in the URL equals the handle in the response; stock only from the variant's explicit `available`;
price in minor units divided by 100 exactly once; currency only from the store's own cart.js; any doubt -> None.
"""
import logging
import re
import time
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.base_parser import ScrapedData
from app.scraper.shopify_variant import select_shopify_variant
from app.scraper.fetch_policy import get_with_retry
from app.scraper.browser_identity import CHROME_TARGET
from app.services import image_resolver
from app.services.image_resolver import (
    is_valid_product_image_url,
    normalize_product_image_url,
)

logger = logging.getLogger("pricehound.platform_api")

API_HEADERS = {
    "Accept": "application/json",
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}

OFFICIAL_API = "OFFICIAL_API"
_SHOPIFY_PATH = re.compile(r"^/(?:[a-z]{2}(?:-[a-z]{2})?/)?products/([^/?#]+)/?$", re.I)
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def shopify_handle(url: str) -> Optional[str]:
    match = _SHOPIFY_PATH.match(urlparse(url).path or "")
    return match.group(1).lower() if match else None


def _minor_units(value: Any) -> Optional[float]:
    """Shopify's .js endpoint prices are integers in minor units (2940 = 29.40). A non-integer would be a different format: refuse it."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return round(value / 100.0, 2)


def parse_shopify_product_js(product: Dict[str, Any], currency: Optional[str], url: str) -> Optional[ScrapedData]:
    handle = shopify_handle(url)
    if not handle or str(product.get("handle") or "").lower() != handle:
        return None  # identity check
    if not currency or not _CURRENCY_RE.match(currency):
        return None  # a price without a stated currency is not a price
    title = str(product.get("title") or "").strip()
    variants = [v for v in (product.get("variants") or []) if isinstance(v, dict)]
    if not title or not variants:
        return None

    wanted = (parse_qs(urlparse(url).query).get("variant") or [None])[0]
    chosen = select_shopify_variant(variants, url)
    if chosen is None:
        return None
    if wanted:
        how = f"variant {wanted}"
    else:
        how = "default variant" if len({v.get("price") for v in variants if isinstance(v.get("price"), int)}) > 1 else "all variants share one price"
    price = _minor_units(chosen.get("price"))
    if price is None:
        return None
    compare = _minor_units(chosen.get("compare_at_price"))
    available = chosen.get("available")
    featured = product.get("featured_image")
    raw_images = [featured] if featured else []
    for img in product.get("images") or []:
        src = img.get("src") if isinstance(img, dict) else img
        if src:
            raw_images.append(src)
    image_candidates = []
    for raw_img in raw_images:
        norm_img = normalize_product_image_url(raw_img, url)
        if norm_img and is_valid_product_image_url(norm_img) and norm_img not in image_candidates:
            image_candidates.append(norm_img)
    host = urlparse(url).netloc.lower().removeprefix("www.")
    data = ScrapedData(
        title=title,
        price=price,
        original_price=compare if compare and compare > price else None,
        currency=currency,
        image_url=image_candidates[0] if image_candidates else None,
        image_candidates=image_candidates,
        brand=(str(product.get("vendor")).strip() or None) if product.get("vendor") else None,
        sku=str(chosen.get("sku")) if chosen.get("sku") else None,
        store_domain=host,
        url=url,
        resolution_layer="L2B_SHOPIFY_PRODUCT_JS",
        winning_selector=f"shopify:products/{handle}.js ({how})",
        price_source=OFFICIAL_API,
        identity_verified=True,
    )
    if isinstance(available, bool):
        data.in_stock, data.in_stock_known = available, True   # explicit per-variant availability
        # a sold-out item keeps the price the store lists (shown with its stock state, never counted as the best price), like the other platform readers
    else:
        data.in_stock_known = False
    return data


_WOO_NOT_A_PRODUCT = {"cart", "checkout", "my-account", "shop", "product", "products", "category", "product-category", "blog", "search", "login", "contact"}
_woo_absent: Dict[str, float] = {}   # domain -> time of a negative answer; a store that has no Store API is not asked again for an hour
_WOO_ABSENT_TTL = 3600.0


def woocommerce_slug(url: str) -> Optional[str]:
    """Any WooCommerce permalink structure ends in the product's slug, so the last path segment is the candidate; the response must confirm it."""
    segments = [seg for seg in (urlparse(url).path or "").split("/") if seg]
    if not segments:
        return None
    slug = re.sub(r"\.(?:html?|php)$", "", segments[-1].lower())
    return slug if "-" in slug and slug not in _WOO_NOT_A_PRODUCT and re.match(r"^[a-z0-9][a-z0-9\-_%]*$", slug) else None


def parse_woocommerce_product(item: Dict[str, Any], url: str) -> Optional[ScrapedData]:
    slug = woocommerce_slug(url)
    if not slug or str(item.get("slug") or "").lower() != slug:
        return None  # identity check
    prices = item.get("prices") or {}
    currency = str(prices.get("currency_code") or "").upper()
    if not _CURRENCY_RE.match(currency):
        return None
    try:
        minor = int(prices.get("currency_minor_unit"))
        price_raw, regular_raw = int(str(prices.get("price") or "")), prices.get("regular_price")
    except (TypeError, ValueError):
        return None
    rng = prices.get("price_range")
    if isinstance(rng, dict) and rng.get("min_amount") != rng.get("max_amount"):
        return None  # variable product priced as a range: no single price to report
    if price_raw <= 0 or not 0 <= minor <= 4:
        return None
    divisor = 10 ** minor
    price = round(price_raw / divisor, minor)
    try:
        regular = round(int(str(regular_raw)) / divisor, minor) if regular_raw not in (None, "") else None
    except ValueError:
        regular = None
    title = re.sub(r"<[^>]+>", "", str(item.get("name") or "")).strip()
    if not title:
        return None
    images = []
    for i in item.get("images") or []:
        if isinstance(i, dict) and i.get("src"):
            norm_img = normalize_product_image_url(i.get("src"), url)
            if norm_img and is_valid_product_image_url(norm_img) and norm_img not in images:
                images.append(norm_img)
    host = urlparse(url).netloc.lower().removeprefix("www.")
    data = ScrapedData(
        title=title,
        price=price,
        original_price=regular if regular and regular > price else None,
        currency=currency,
        image_url=images[0] if images else None,
        image_candidates=images,
        sku=str(item.get("sku")) if item.get("sku") else None,
        store_domain=host,
        url=url,
        resolution_layer="L2B_WOOCOMMERCE_STORE_API",
        winning_selector=f"woocommerce:store/v1/products?slug={slug}",
        price_source=OFFICIAL_API,
        identity_verified=True,
    )
    in_stock = item.get("is_in_stock")
    if isinstance(in_stock, bool):
        data.in_stock, data.in_stock_known = in_stock, True
    else:
        data.in_stock_known = False
    return data


_LD_BLOCK_RE = re.compile(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.S | re.I)
_LD_OOS_RE = re.compile(r'"availability"\s*:\s*"(?:https?://schema\.org/)?(?:OutOfStock|SoldOut|Discontinued)"', re.I)


def page_says_out_of_stock_in_markup(html: str) -> bool:
    """True when any schema.org JSON-LD block of the page states an offer as OutOfStock / SoldOut / Discontinued."""
    return any(_LD_OOS_RE.search(block) for block in _LD_BLOCK_RE.findall(html or ""))


class PlatformApis:
    @classmethod
    async def try_resolve(cls, url: str) -> Optional[ScrapedData]:
        if not await image_resolver.is_safe_url_host_async(url):
            return None
        handle = shopify_handle(url)
        if not handle:
            return await cls._try_woocommerce(url) or await cls._try_magento(url)
        parts = urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        try:
            async with AsyncSession(impersonate=CHROME_TARGET) as session:
                resp = await get_with_retry(session, f"{origin}/products/{handle}.js", headers=API_HEADERS, timeout=12)
                if resp.status_code != 200 or not resp.text.lstrip().startswith("{"):
                    return None
                product = resp.json()
                cart = await get_with_retry(session, f"{origin}/cart.js", headers=API_HEADERS, timeout=12)
                currency = (cart.json().get("currency") or "").upper() if cart.status_code == 200 and cart.text.lstrip().startswith("{") else None
                data = parse_shopify_product_js(product, currency, url)
                if data is not None and data.in_stock and data.in_stock_known:
                    # The cart API counts a variant as available when ANY location can sell it; the page's own schema.org data can say otherwise (Staples shows
                    # "Out of Stock" while .js says available). Contradicting evidence is not resolved by guessing: the stock is reported as not confirmed.
                    try:
                        page = await session.get(url, timeout=12, headers={"Accept": "text/html"})
                        if page.status_code == 200 and page_says_out_of_stock_in_markup(page.text):
                            data.in_stock_known = False
                            data.availability_detail = "conflicting"
                    except Exception:
                        pass
                return data
        except Exception as exc:
            logger.debug(f"[PlatformApi] {parts.netloc}: {type(exc).__name__}: {exc}")
            return None

    @classmethod
    async def _try_magento(cls, url: str) -> Optional[ScrapedData]:
        key = magento_url_key(url)
        if not key:
            return None
        parts = urlparse(url)
        now = time.monotonic()
        if now - _magento_absent.get(parts.netloc, -1e9) < _WOO_ABSENT_TTL:
            return None
        try:
            from urllib.parse import quote
            t_now = int(time.time() * 1000)
            async with AsyncSession(impersonate=CHROME_TARGET) as session:
                resp = await get_with_retry(session, f"{parts.scheme}://{parts.netloc}/graphql?query={quote(_MAGENTO_QUERY % key)}",
                                            headers=API_HEADERS, timeout=12)
                if resp.status_code != 200 or not resp.text.lstrip().startswith("{") or '"products"' not in resp.text:
                    resp = await get_with_retry(session, f"{parts.scheme}://{parts.netloc}/graphql?query={quote(_MAGENTO_QUERY % key)}",
                                                headers=API_HEADERS, timeout=12)
                    if resp.status_code != 200 or not resp.text.lstrip().startswith("{") or '"products"' not in resp.text:
                        _magento_absent[parts.netloc] = now
                        return None
                return parse_magento_products(resp.json(), key, url)
        except Exception as exc:
            logger.debug(f"[PlatformApi] magento {parts.netloc}: {type(exc).__name__}: {exc}")
            return None

    @classmethod
    async def _try_woocommerce(cls, url: str) -> Optional[ScrapedData]:
        slug = woocommerce_slug(url)
        if not slug:
            return None
        parts = urlparse(url)
        now = time.monotonic()
        if now - _woo_absent.get(parts.netloc, -1e9) < _WOO_ABSENT_TTL:
            return None
        try:
            t_now = int(time.time() * 1000)
            async with AsyncSession(impersonate=CHROME_TARGET) as session:
                resp = await get_with_retry(session, f"{parts.scheme}://{parts.netloc}/wp-json/wc/store/v1/products?slug={slug}", headers=API_HEADERS, timeout=12)
                if resp.status_code != 200 or not resp.text.lstrip().startswith("["):
                    resp = await get_with_retry(session, f"{parts.scheme}://{parts.netloc}/wp-json/wc/store/v1/products?slug={slug}", headers=API_HEADERS, timeout=12)
                    if resp.status_code != 200 or not resp.text.lstrip().startswith("["):
                        _woo_absent[parts.netloc] = now
                        return None
                items = resp.json()
                return parse_woocommerce_product(items[0], url) if isinstance(items, list) and items and isinstance(items[0], dict) else None
        except Exception as exc:
            logger.debug(f"[PlatformApi] woo {parts.netloc}: {type(exc).__name__}: {exc}")
            return None


# ── Magento 2 GraphQL (public storefront API) ─────────────────────────────────────────────────────
_MAGENTO_QUERY = ("{products(filter:{url_key:{eq:\"%s\"}}){items{name sku url_key stock_status image{url} "
                  "price_range{minimum_price{final_price{value currency} regular_price{value currency}}}}}}")
_magento_absent: Dict[str, float] = {}


def magento_url_key(url: str) -> Optional[str]:
    last = [seg for seg in (urlparse(url).path or "").split("/") if seg]
    if not last:
        return None
    key = re.sub(r"\.html?$", "", last[-1].lower())
    return key if re.match(r"^[a-z0-9][a-z0-9-]{2,}$", key) and "-" in key else None


def parse_magento_products(payload: Dict[str, Any], url_key: str, url: str) -> Optional[ScrapedData]:
    items = (((payload or {}).get("data") or {}).get("products") or {}).get("items") or []
    item = next((i for i in items if isinstance(i, dict) and str(i.get("url_key") or "").lower() == url_key), None)
    if not item:
        return None
    minimum = ((item.get("price_range") or {}).get("minimum_price") or {})
    final, regular = minimum.get("final_price") or {}, minimum.get("regular_price") or {}
    currency = str(final.get("currency") or "").upper()
    try:
        price = float(final.get("value"))
    except (TypeError, ValueError):
        return None
    title = str(item.get("name") or "").strip()
    if price <= 0 or not title or not _CURRENCY_RE.match(currency):
        return None
    try:
        reg = float(regular.get("value"))
    except (TypeError, ValueError):
        reg = None
    raw_image = (item.get("image") or {}).get("url") if isinstance(item.get("image"), dict) else None
    image_url = normalize_product_image_url(raw_image, url)
    if image_url and not is_valid_product_image_url(image_url):
        image_url = None
    data = ScrapedData(
        title=title, price=price, original_price=reg if reg and reg > price else None, currency=currency,
        image_url=image_url, image_candidates=[image_url] if image_url else [],
        sku=str(item.get("sku")) if item.get("sku") else None, store_domain=urlparse(url).netloc.lower().removeprefix("www."), url=url,
        resolution_layer="L2B_MAGENTO_GRAPHQL", winning_selector=f"magento:graphql url_key={url_key}", price_source=OFFICIAL_API, identity_verified=True,
    )
    stock = str(item.get("stock_status") or "").upper()
    if stock in ("IN_STOCK", "OUT_OF_STOCK"):
        data.in_stock, data.in_stock_known = stock == "IN_STOCK", True
        # Note: retain data.price so out-of-stock items still display their listed price with an (Out of stock) badge
    else:
        data.in_stock_known = False
    return data
