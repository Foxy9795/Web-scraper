"""
First-party store APIs: a retailer's OWN product-data endpoint, called the way its web pages call it.

Why: these answer with structured JSON (price, list price, identity), are immune to layout changes and HTML blocks, and are the closest thing to ground truth a scraper
can get. What this module is NOT: it does not solve CAPTCHAs, spoof devices or evade bot detection. If an endpoint refuses a normal request, the resolver returns None
and the cascade continues; the store is then "blocked" for the server and is covered by the browser extension instead.

Rules every resolver here follows (checked by tests/test_official_api_resolvers.py):
  * identity: the id in the response must equal the id in the URL, otherwise no result
  * stock: reported ONLY when the response states it; otherwise in_stock_known stays False (never hardcoded True)
  * currency: from the response / a single-currency storefront, never guessed from a default
  * unknown fields stay None (no invented shipping, seller, condition)
"""
import logging
import re
import time
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.core.config import settings
from app.scraper.base_parser import ScrapedData
from app.scraper.fetch_policy import get_with_retry
from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.official_api")

API_HEADERS = {
    "Accept": "application/json",
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}

OFFICIAL_API = "OFFICIAL_API"

_TARGET_ENDPOINT = "https://redsky.target.com/redsky_aggregations/v1/web/pdp_client_v1"
_TARGET_STORE_ID = "3991"  # RedSky requires a pricing store; this is Target's national-price store, so prices are "as listed online", not store-specific
_BESTBUY_ENDPOINT = "https://www.bestbuy.com/api/3.0/priceBlocks"


def _float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def parse_target_redsky(payload: Dict[str, Any], tcin: str, url: str) -> Optional[ScrapedData]:
    """Pure parser (unit-tested on a recorded response). Returns None unless the response is for this very tcin and carries a title and a price."""
    product = (payload.get("data") or {}).get("product") or {}
    if str(product.get("tcin") or "") != str(tcin):
        return None  # identity check: the API answered for a different item
    item = product.get("item") or {}
    title = ((item.get("product_description") or {}).get("title") or "").strip()
    price_block = product.get("price") or {}
    price = _float(price_block.get("current_retail")) or _float(price_block.get("current_retail_min"))
    if not title or not price:
        return None
    formatted = str(price_block.get("formatted_current_price") or "")
    if formatted and "$" not in formatted:
        return None  # target.com is a USD storefront; anything else means we do not understand this response
    list_price = _float(price_block.get("reg_retail"))
    image = None
    image_info = (item.get("enrichment") or {}).get("image_info") or {}
    primary = image_info.get("primary_image") or {}
    if image_info.get("base_url") and primary.get("url"):
        image = "https:" + image_info["base_url"] + primary["url"] if str(image_info["base_url"]).startswith("//") else image_info["base_url"] + primary["url"]
    return ScrapedData(
        title=title,
        price=price,
        original_price=list_price if list_price and list_price > price else None,
        currency="USD",
        in_stock_known=False,  # RedSky's product endpoint carries no inventory: stock is UNKNOWN, not "in stock"
        image_url=image,
        brand=((item.get("primary_brand") or {}).get("name")) or None,
        sku=str(tcin),
        store_domain="target.com",
        url=url,
        resolution_layer="L0_TARGET_REDSKY_API",
        winning_selector="target:RedSkyAggregations",
        price_source=OFFICIAL_API,
        identity_verified=True,
    )


def parse_bestbuy_price_blocks(payload: Any, sku: str, url: str) -> Optional[ScrapedData]:
    """Pure parser for Best Buy's priceBlocks response ([{"sku": {...}}]). Identity = the sku in the URL."""
    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        return None
    block = payload[0].get("sku") or {}
    if str(block.get("skuId") or "") != str(sku):
        return None
    price_block = block.get("price") or {}
    price = _float(price_block.get("currentPrice")) or _float(price_block.get("customerPrice"))
    title = ((block.get("names") or {}).get("short") or "").strip()
    if not title or not price:
        return None
    regular = _float(price_block.get("regularPrice"))
    button = (block.get("buttonState") or {}).get("buttonState")
    data = ScrapedData(
        title=title,
        price=price,
        original_price=regular if regular and regular > price else None,
        currency="USD",
        brand=((block.get("brand") or {}).get("brand")) or None,
        sku=str(sku),
        store_domain="bestbuy.com",
        url=url,
        resolution_layer="L0_BESTBUY_PRICE_BLOCKS_API",
        winning_selector="bestbuy:priceBlocks",
        price_source=OFFICIAL_API,
        identity_verified=True,
    )
    # Stock only from the explicit button state; any other state (coming soon, check store ...) is not a yes/no.
    if button == "ADD_TO_CART":
        data.in_stock, data.in_stock_known = True, True
    elif button == "SOLD_OUT":
        data.in_stock, data.in_stock_known = False, True
    else:
        data.in_stock_known = False
    return data


_NIKE_ENDPOINT = "https://api.nike.com/product_feed/threads/v2"
_NIKE_WEB_CHANNEL = "d9a5bc42-4b9c-4976-858a-f159cf99c647"   # nike.com's own web channel id (every product page request carries it)
# URL locale prefix -> (marketplace, language). No prefix = US.
_NIKE_LOCALES = {"": ("US", "en"), "gb": ("GB", "en-GB"), "ca": ("CA", "en-GB"), "au": ("AU", "en-GB"), "de": ("DE", "de"), "fr": ("FR", "fr"),
                 "es": ("ES", "es"), "it": ("IT", "it"), "nl": ("NL", "nl"), "jp": ("JP", "ja"), "kr": ("KR", "ko"), "sg": ("SG", "en-GB"),
                 "my": ("MY", "en-GB"), "ae": ("AE", "en-GB"), "mx": ("MX", "es-419"), "br": ("BR", "pt-BR")}


def _nike_style_color(url: str) -> Optional[str]:
    match = re.search(r"/t/[^/]+/([A-Za-z0-9]{6,8}-\d{3})(?:[/?#]|$)", url)
    return match.group(1).upper() if match else None


def _nike_locale(url: str) -> Optional[tuple]:
    first = (urlparse(url).path or "/").strip("/").split("/")[0].lower()
    key = "" if first == "t" else first.split("-")[0]
    return _NIKE_LOCALES.get(key)


def parse_nike_product_feed(payload: Dict[str, Any], style_color: str, url: str) -> Optional[ScrapedData]:
    objects = (payload or {}).get("objects") or []
    for obj in objects:
        for info in obj.get("productInfo") or []:
            merch = info.get("merchProduct") or {}
            if str(merch.get("styleColor") or "").upper() != style_color:
                continue   # identity: the response's style-colour must be the URL's
            price_info = info.get("merchPrice") or {}
            currency = str(price_info.get("currency") or "").upper()
            price = _float(price_info.get("currentPrice"))
            content = info.get("productContent") or {}
            title = str(content.get("title") or content.get("fullTitle") or "").strip()
            if not price or not re.match(r"^[A-Z]{3}$", currency) or not title:
                return None
            full = _float(price_info.get("fullPrice"))
            image = (info.get("imageUrls") or {}).get("productImageUrl")
            data = ScrapedData(
                title=title, price=price, original_price=full if full and full > price else None, currency=currency,
                image_url=image if isinstance(image, str) else None, brand="Nike", sku=style_color,
                store_domain=(urlparse(url).netloc or "").lower().removeprefix("www."), url=url,
                resolution_layer="L0A_NIKE_PRODUCT_FEED", winning_selector=f"nike:product_feed/threads/v2 styleColor={style_color}",
                price_source=OFFICIAL_API, identity_verified=True,
            )
            available = (info.get("availability") or {}).get("available")
            if isinstance(available, bool):
                data.in_stock, data.in_stock_known = available, True
                if not available:
                    data.price, data.original_price = None, None
            else:
                data.in_stock_known = False
            return data
    return None


def _tcin_from(url: str) -> Optional[str]:
    match = re.search(r"/A-(\d{6,10})", url)
    return match.group(1) if match else None


def _bestbuy_sku_from(url: str) -> Optional[str]:
    match = re.search(r"/sku/(\d{6,8})\b", url) or re.search(r"[?&]skuId=(\d{6,8})\b", url) or re.search(r"/(\d{6,8})\.p\b", url)
    return match.group(1) if match else None


class OfficialApiResolvers:
    @classmethod
    async def try_resolve(cls, url: str) -> Optional[ScrapedData]:
        """Returns a result from the store's own API, or None (not covered, endpoint refused, or the response failed an identity/shape check)."""
        if not getattr(settings, "ENABLE_OFFICIAL_API_RESOLVERS", True):
            return None
        host = (urlparse(url).netloc or "").lower().removeprefix("www.")
        try:
            if host == "target.com":
                return await cls._target(url)
            if host == "bestbuy.com":
                return await cls._bestbuy(url)
            if host == "nike.com":
                return await cls._nike(url)
            if host in ("bestbuy.ca", "uniqlo.com", "gu-global.com", "asos.com", "bws.com.au", "takealot.com"):
                from app.scraper.official_api_resolvers_intl import try_resolve_intl
                return await try_resolve_intl(url)
            if host in ("schiit.com", "goat.com", "store.google.com", "gmarket.co.kr", "global.gmarket.co.kr"):   # the NO_PRICE bucket: scraper/resolvers_noprice.py
                from app.scraper.resolvers_noprice import try_resolve_noprice
                return await try_resolve_noprice(url)
        except Exception as exc:  # a resolver must never break the cascade
            logger.debug(f"[OfficialApi] {host}: {type(exc).__name__}: {exc}")
        return None

    @classmethod
    async def _target(cls, url: str) -> Optional[ScrapedData]:
        tcin = _tcin_from(url)
        if not tcin:
            return None
        params = f"?key={settings.TARGET_REDSKY_KEY}&pricing_store_id={_TARGET_STORE_ID}&tcin={tcin}&has_financing_options=false"
        async with AsyncSession(impersonate=CHROME_TARGET) as session:
            resp = await get_with_retry(session, _TARGET_ENDPOINT + params, headers=API_HEADERS, timeout=12)
            if resp.status_code != 200 or not resp.text:
                return None
            return parse_target_redsky(resp.json(), tcin, url)

    @classmethod
    async def _bestbuy(cls, url: str) -> Optional[ScrapedData]:
        sku = _bestbuy_sku_from(url)
        if not sku:
            return None  # Best Buy's current /product/<slug>/<code> URLs carry no numeric sku: this resolver cannot name the item, so it stays silent
        async with AsyncSession(impersonate=CHROME_TARGET) as session:
            resp = await get_with_retry(session, f"{_BESTBUY_ENDPOINT}?skus={sku}", headers=API_HEADERS, timeout=12)
            if resp.status_code != 200 or not resp.text:
                return None
            return parse_bestbuy_price_blocks(resp.json(), sku, url)

    @classmethod
    async def _nike(cls, url: str) -> Optional[ScrapedData]:
        style_color, locale = _nike_style_color(url), _nike_locale(url)
        if not style_color or not locale:
            return None
        marketplace, language = locale
        query = (f"?filter=marketplace({marketplace})&filter=language({language})&filter=channelId({_NIKE_WEB_CHANNEL})"
                 f"&filter=productInfo.merchProduct.styleColor({style_color})")
        async with AsyncSession(impersonate=CHROME_TARGET) as session:
            resp = await get_with_retry(session, _NIKE_ENDPOINT + query, headers=API_HEADERS, timeout=12)
            if resp.status_code != 200 or not resp.text.lstrip().startswith("{"):
                return None
            return parse_nike_product_feed(resp.json(), style_color, url)
