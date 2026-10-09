"""
More first-party store APIs (same rules as official_api_resolvers.py: the endpoint the store's own pages call, a normal request, identity by the
URL's own id, stock only when stated, currency from the response; anything doubtful returns None).

  Best Buy Canada  /api/v2/json/product/<sku>                      sku from /en-ca/product/<slug>/<sku>
  Uniqlo Japan     /jp/api/commerce/v5/ja/products?productIds=<id>  id from /jp/ja/products/<E123456-000>/<colour>
  ASOS             /api/product/search/v2/?q=<id>                   id from /prd/<id>  (the search API returns the item for its own id)
"""
import logging
import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.base_parser import ScrapedData
from app.scraper.fetch_policy import get_with_retry
from app.scraper.browser_identity import CHROME_TARGET

logger = logging.getLogger("pricehound.official_api")
OFFICIAL_API = "OFFICIAL_API"


def _num(value: Any) -> Optional[float]:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _host(url: str) -> str:
    return (urlparse(url).netloc or "").lower().removeprefix("www.")


# ── Best Buy Canada ──────────────────────────────────────────────────────────────────────────────
def bestbuy_ca_sku(url: str) -> Optional[str]:
    m = re.search(r"/product/[^/]+/(\d{7,9})(?:[/?#]|$)", url)
    return m.group(1) if m else None


def parse_bestbuy_ca_product(payload: Dict[str, Any], sku: str, url: str) -> Optional[ScrapedData]:
    if not isinstance(payload, dict) or str(payload.get("sku") or "") != sku:
        return None
    if payload.get("isMarketplace"):
        return None   # a marketplace seller's offer, not Best Buy's own price
    title = str(payload.get("name") or "").strip()
    sale, regular = _num(payload.get("salePrice")), _num(payload.get("regularPrice"))
    price = sale or regular
    if not title or not price:
        return None
    data = ScrapedData(
        title=title, price=price, original_price=regular if regular and regular > price else None, currency="CAD",
        image_url=payload.get("highResImage") or payload.get("thumbnailImage"), sku=sku, store_domain="bestbuy.ca", url=url,
        resolution_layer="L0A_BESTBUY_CA_API", winning_selector=f"bestbuy.ca:api/v2/json/product/{sku}", price_source=OFFICIAL_API, identity_verified=True,
    )
    availability = str((payload.get("availability") or {}).get("onlineAvailability") or "").lower()
    if availability in ("instock", "limitedquantity"):
        data.in_stock, data.in_stock_known = True, True
    elif availability in ("soldoutonline", "outofstock", "notavailable"):
        data.in_stock, data.in_stock_known = False, True
        data.price, data.original_price = None, None
    else:
        data.in_stock_known = False   # pre-order / coming soon / not stated
    return data


# ── Uniqlo Japan ─────────────────────────────────────────────────────────────────────────────────
def uniqlo_jp_product_id(url: str) -> Optional[str]:
    if _host(url) not in ("uniqlo.com", "gu-global.com") or not urlparse(url).path.startswith("/jp/"):
        return None
    m = re.search(r"/products/(E?\d{6}-\d{3})(?:[/?#]|$)", url)
    return m.group(1) if m else None


def parse_uniqlo_jp(payload: Dict[str, Any], product_id: str, url: str) -> Optional[ScrapedData]:
    items = ((payload or {}).get("result") or {}).get("items") or []
    item = next((i for i in items if str(i.get("productId") or "") == product_id), None)
    if not item:
        return None
    prices = item.get("prices") or {}
    base = prices.get("base") or {}
    promo = prices.get("promo") or {}
    currency = str(((base.get("currency") or {}).get("code")) or "").upper()
    price = _num(promo.get("value")) or _num(base.get("value"))
    full = _num(base.get("value"))
    title = str(item.get("name") or "").strip()
    if not title or not price or currency != "JPY":
        return None
    host = _host(url) or "uniqlo.com"
    return ScrapedData(
        title=title, price=price, original_price=full if full and full > price else None, currency=currency, sku=product_id,
        brand="GU" if host == "gu-global.com" else "UNIQLO",
        store_domain=host, url=url, resolution_layer="L0A_UNIQLO_JP_API", winning_selector=f"{host}:commerce/v5/products?productIds={product_id}",
        price_source=OFFICIAL_API, identity_verified=True,
    )


# ── ASOS ─────────────────────────────────────────────────────────────────────────────────────────
_ASOS_STORES = {"": ("COM", "en-GB", "GBP"), "us": ("US", "en-US", "USD"), "au": ("AU", "en-AU", "AUD")}


def asos_product_id(url: str) -> Optional[str]:
    m = re.search(r"/prd/(\d{6,10})", url)
    return m.group(1) if m and _host(url) == "asos.com" else None


def asos_store(url: str) -> Optional[tuple]:
    first = (urlparse(url).path or "/").strip("/").split("/")[0].lower()
    return _ASOS_STORES.get(first if first in _ASOS_STORES else "")


def parse_asos_search(payload: Dict[str, Any], product_id: str, url: str, currency: str) -> Optional[ScrapedData]:
    for product in (payload or {}).get("products") or []:
        if str(product.get("id")) != product_id:
            continue
        price_info = product.get("price") or {}
        price = _num((price_info.get("current") or {}).get("value"))
        previous = _num((price_info.get("previous") or {}).get("value")) or _num((price_info.get("rrp") or {}).get("value"))
        cur = str(price_info.get("currency") or currency).upper()
        title = str(product.get("name") or "").strip()
        if not price or not title or cur != currency:
            return None
        image = product.get("imageUrl")
        return ScrapedData(
            title=title, price=price, original_price=previous if previous and previous > price else None, currency=cur,
            image_url=("https://" + image) if isinstance(image, str) and not image.startswith("http") else image, sku=product_id,
            brand=product.get("brandName"), store_domain="asos.com", url=url, resolution_layer="L0A_ASOS_API",
            winning_selector=f"asos:product/search/v2?q={product_id}", price_source=OFFICIAL_API, identity_verified=True,
        )
    return None


async def try_resolve_intl(url: str) -> Optional[ScrapedData]:
    host = _host(url)
    headers = {"Accept": "application/json"}
    try:
        async with AsyncSession(impersonate=CHROME_TARGET) as session:
            if host == "bestbuy.ca":
                sku = bestbuy_ca_sku(url)
                if not sku:
                    return None
                resp = await get_with_retry(session, f"https://www.bestbuy.ca/api/v2/json/product/{sku}?lang=en-CA", headers=headers, timeout=12)
                ok = resp.status_code == 200 and resp.text.lstrip().startswith("{")
                return parse_bestbuy_ca_product(resp.json(), sku, url) if ok else None
            if host in ("uniqlo.com", "gu-global.com"):   # GU is Fast Retailing's second brand: the same commerce API
                pid = uniqlo_jp_product_id(url)
                if not pid:
                    return None
                resp = await get_with_retry(session, f"https://www.{host}/jp/api/commerce/v5/ja/products?productIds={pid}", headers=headers, timeout=12)
                ok = resp.status_code == 200 and resp.text.lstrip().startswith("{")
                return parse_uniqlo_jp(resp.json(), pid, url) if ok else None
            if host == "asos.com":
                pid, store = asos_product_id(url), asos_store(url)
                if not pid or not store:
                    return None
                code, lang, currency = store
                query = f"?q={pid}&store={code}&lang={lang}&currency={currency}&limit=5&offset=0"
                resp = await get_with_retry(session, "https://www.asos.com/api/product/search/v2/" + query, headers=headers, timeout=12)
                ok = resp.status_code == 200 and resp.text.lstrip().startswith("{")
                return parse_asos_search(resp.json(), pid, url, currency) if ok else None
    except Exception as exc:
        logger.debug(f"[OfficialApi intl] {host}: {type(exc).__name__}: {exc}")
    return None
