"""
More platform product APIs, with the rules of scraper/platform_apis.py: a store's OWN public catalog endpoint, one normal request, nothing evasive.

VTEX   https://<store host>/api/catalog_system/pub/products/search?fq=productId:<id> (or skuId:<id>, or the documented /search/<slug>/p form)
       on the store's own host; the platform host https://<account>.vtexcommercestable.com.br only when <account> is stated by the store's OWN page
       (never guessed from the host name). Prices are decimals in the store's currency; the currency is the one the store's own /api/segments states.
Shopify `/products/<handle>.js` on the store's own <shop>.myshopify.com host, where <shop> is the one the store's own page declares
       (`Shopify.shop = "x.myshopify.com"`). Used when the public domain's `.js` is not served; the host is never guessed, redirects are not followed.

Rules (tests/test_platform_apis_extra.py): identity = the slug / id in the URL equals the one in the response; currency only from the store's own endpoint;
stock only from an explicit quantity or availability field; sold-out items carry no selling price; any doubt -> None. Registered in the cascade after the
HTML layers, next to L2B. Offline-tested on recorded/documented-shape fixtures only.
"""
import logging
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, quote, urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.base_parser import ScrapedData
from app.scraper.browser_identity import CHROME_TARGET
from app.scraper.fetch_policy import get_with_retry
from app.scraper.platform_apis import OFFICIAL_API, parse_shopify_product_js, shopify_handle

logger = logging.getLogger("pricehound.platform_api_extra")

API_HEADERS = {
    "Accept": "application/json",
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_ABSENT_TTL = 3600.0
_absent: Dict[str, float] = {}   # "<kind>:<host>" -> time of a negative answer; asked again after an hour

# ── Shopify: the store's own myshopify host ─────────────────────────────────────────────────────────────────────────────────────
_MYSHOPIFY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}\.myshopify\.com$")
_SHOP_DECLARATION_RES = (
    re.compile(r"""Shopify\.shop\s*=\s*["']([a-z0-9-]+\.myshopify\.com)["']""", re.I),
    re.compile(r""""myshopifyDomain"\s*:\s*"([a-z0-9-]+\.myshopify\.com)\"""", re.I),
    re.compile(r"""["']shop["']\s*:\s*["']([a-z0-9-]+\.myshopify\.com)["']""", re.I),
)


def myshopify_host(html: str) -> Optional[str]:
    """The `<shop>.myshopify.com` host the store's own page declares for itself, or None. Only a declaration counts (a link to some other shop does not)."""
    head = (html or "")[:1_500_000]
    for rx in _SHOP_DECLARATION_RES:
        hosts = {m.lower() for m in rx.findall(head)}
        if len(hosts) == 1:
            host = hosts.pop()
            return host if _MYSHOPIFY_RE.match(host) else None
        if len(hosts) > 1:
            return None   # a page that declares several shops is not one store's page
    return None


def parse_myshopify_product(product: Dict[str, Any], currency: Optional[str], url: str, shop_host: str) -> Optional[ScrapedData]:
    if not _MYSHOPIFY_RE.match(shop_host or ""):
        return None
    data = parse_shopify_product_js(product, currency, url)
    if data is None:
        return None
    data.resolution_layer = "L2B_SHOPIFY_MYSHOPIFY_JS"
    data.winning_selector = f"shopify:{shop_host}/products/{shopify_handle(url)}.js"
    return data


# ── VTEX ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
_VTEX_PATH = re.compile(r"^/(?:[a-z]{2}(?:-[a-z]{2})?/)?([^/?#]+)/p/?$", re.I)
_VTEX_ACCOUNT_RES = (
    re.compile(r"""https?://([a-z0-9][a-z0-9-]*)\.vtexcommercestable\.com\.br""", re.I),
    re.compile(r"""["']?vtex["']?[^<>{}]{0,80}["']account["']\s*:\s*["']([a-z0-9][a-z0-9-]*)["']""", re.I),
    re.compile(r"""["']account["']\s*:\s*["']([a-z0-9][a-z0-9-]*)["']\s*,\s*["']workspace["']""", re.I),
)
_VTEX_PRODUCT_ID_RES = (
    re.compile(r""""productId"\s*:\s*"?(\d{1,12})"?"""),
    re.compile(r"""vtex-product-id["']?\s*[:=]\s*["']?(\d{1,12})"""),
)
_ACCOUNT_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")


def vtex_slug(url: str) -> Optional[str]:
    match = _VTEX_PATH.match(urlparse(url).path or "")
    slug = match.group(1).lower() if match else None
    return slug if slug and slug not in {"p", "api", "checkout", "account", "login"} else None


def vtex_account(html: str) -> Optional[str]:
    """The VTEX account the store's own page states for itself, or None. A single consistent answer is required."""
    head = (html or "")[:1_500_000]
    found = {m.lower() for rx in _VTEX_ACCOUNT_RES for m in rx.findall(head) if _ACCOUNT_OK.match(m.lower())}
    return found.pop() if len(found) == 1 else None


def vtex_product_id(html: str) -> Optional[str]:
    head = (html or "")[:1_500_000]
    ids = {m for rx in _VTEX_PRODUCT_ID_RES for m in rx.findall(head)}
    return ids.pop() if len(ids) == 1 else None


def vtex_search_url(base: str, slug: Optional[str], product_id: Optional[str] = None, sku_id: Optional[str] = None) -> Optional[str]:
    base = base.rstrip("/")
    if sku_id and sku_id.isdigit():
        return f"{base}/api/catalog_system/pub/products/search?fq=skuId:{sku_id}"
    if product_id and product_id.isdigit():
        return f"{base}/api/catalog_system/pub/products/search?fq=productId:{product_id}"
    if slug:
        return f"{base}/api/catalog_system/pub/products/search/{quote(slug)}/p"
    return None


def _offer_price(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    return round(float(value), 2)


def _default_offer(sku: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    sellers = [s for s in (sku.get("sellers") or []) if isinstance(s, dict) and isinstance(s.get("commertialOffer"), dict)]
    if not sellers:
        return None
    seller = next((s for s in sellers if s.get("sellerDefault")), sellers[0])
    return seller["commertialOffer"]


def parse_vtex_products(payload: Any, url: str, currency: Optional[str], product_id: Optional[str] = None) -> Optional[ScrapedData]:
    """One VTEX product from `/api/catalog_system/pub/products/search`. Identity: the response's linkText equals the URL's slug, or (when the search
    was by id) its productId equals the id searched for. Currency must come from the store's own endpoint."""
    if not currency or not _CURRENCY_RE.match(currency):
        return None
    if not isinstance(payload, list):
        return None
    slug = vtex_slug(url)
    wanted_sku = (parse_qs(urlparse(url).query).get("skuId") or [None])[0]
    products: List[Dict[str, Any]] = [p for p in payload if isinstance(p, dict)]
    item = next((p for p in products if (slug and str(p.get("linkText") or "").lower() == slug) or (product_id and str(p.get("productId")) == str(product_id))), None)
    if item is None:
        return None
    title = str(item.get("productName") or "").strip()
    skus = [s for s in (item.get("items") or []) if isinstance(s, dict)]
    if not title or not skus:
        return None
    chosen = next((s for s in skus if wanted_sku and str(s.get("itemId")) == str(wanted_sku)), None)
    how = f"sku {wanted_sku}"
    if chosen is None:
        chosen = next((s for s in skus if (_default_offer(s) or {}).get("AvailableQuantity", 0) not in (0, None) and (_default_offer(s) or {}).get("IsAvailable") is not False), skus[0])
        how = "default sku" if len(skus) > 1 else "only sku"
    offer = _default_offer(chosen)
    if not offer:
        return None
    price = _offer_price(offer.get("Price"))
    if price is None:
        return None
    list_price = _offer_price(offer.get("ListPrice"))
    images = [i.get("imageUrl") for i in (chosen.get("images") or []) if isinstance(i, dict) and isinstance(i.get("imageUrl"), str)]
    host = urlparse(url).netloc.lower().removeprefix("www.")
    data = ScrapedData(
        title=title,
        price=price,
        original_price=list_price if list_price and list_price > price else None,
        currency=currency,
        image_url=images[0] if images else None,
        image_candidates=images,
        brand=(str(item.get("brand")).strip() or None) if item.get("brand") else None,
        sku=str(chosen.get("itemId")) if chosen.get("itemId") else None,
        store_domain=host,
        url=url,
        resolution_layer="L2B_VTEX_CATALOG",
        winning_selector=f"vtex:catalog_system/pub/products/search ({how})",
        price_source=OFFICIAL_API,
        identity_verified=True,
    )
    qty, available = offer.get("AvailableQuantity"), offer.get("IsAvailable")
    if isinstance(qty, int) and not isinstance(qty, bool):
        data.in_stock, data.in_stock_known = qty > 0, True
    elif isinstance(available, bool):
        data.in_stock, data.in_stock_known = available, True
    else:
        data.in_stock_known = False
    if data.in_stock_known and not data.in_stock:
        data.price, data.original_price = None, None   # same policy as the HTML parsers: a sold-out item carries no selling price
    return data


def parse_vtex_segments(payload: Any) -> Optional[str]:
    """The store's own currency code from `/api/segments`, or None."""
    code = str((payload or {}).get("currencyCode") or "").upper() if isinstance(payload, dict) else ""
    return code if _CURRENCY_RE.match(code) else None


class PlatformApisExtra:
    @classmethod
    async def try_resolve(cls, url: str, seen_html: str = "") -> Optional[ScrapedData]:
        """`seen_html` is the store's own page as an earlier layer fetched it: where the shop / account declarations come from."""
        if shopify_handle(url):
            return await cls._try_myshopify(url, seen_html)
        if vtex_slug(url):
            return await cls._try_vtex(url, seen_html)
        return None

    @staticmethod
    def _recently_absent(kind: str, host: str) -> bool:
        return time.monotonic() - _absent.get(f"{kind}:{host}", -1e9) < _ABSENT_TTL

    @classmethod
    async def _try_myshopify(cls, url: str, seen_html: str) -> Optional[ScrapedData]:
        shop = myshopify_host(seen_html)
        parts = urlparse(url)
        if not shop or parts.netloc.lower() == shop or cls._recently_absent("myshopify", shop):
            return None
        handle = shopify_handle(url)
        try:
            async with AsyncSession(impersonate=CHROME_TARGET) as session:
                resp = await get_with_retry(session, f"https://{shop}/products/{handle}.js", headers=API_HEADERS, timeout=12, allow_redirects=False)
                if resp.status_code != 200 or not resp.text.lstrip().startswith("{"):
                    _absent[f"myshopify:{shop}"] = time.monotonic()   # a redirect to the public domain, a password page, a refusal: not served here
                    return None
                product = resp.json()
                cart = await get_with_retry(session, f"https://{shop}/cart.js", headers=API_HEADERS, timeout=12, allow_redirects=False)
                currency = (cart.json().get("currency") or "").upper() if cart.status_code == 200 and cart.text.lstrip().startswith("{") else None
                return parse_myshopify_product(product, currency, url, shop)
        except Exception as exc:
            logger.debug(f"[PlatformApiExtra] myshopify {shop}: {type(exc).__name__}: {exc}")
            return None

    @classmethod
    async def _try_vtex(cls, url: str, seen_html: str) -> Optional[ScrapedData]:
        slug = vtex_slug(url)
        parts = urlparse(url)
        account = vtex_account(seen_html)
        product_id = vtex_product_id(seen_html)
        sku_id = (parse_qs(parts.query).get("skuId") or [None])[0]
        bases = [f"{parts.scheme}://{parts.netloc}"]
        if account:
            bases.append(f"https://{account}.vtexcommercestable.com.br")   # the store's own account, stated by its own page
        for base in bases:
            host = urlparse(base).netloc
            if cls._recently_absent("vtex", host):
                continue
            search = vtex_search_url(base, slug, product_id, sku_id)
            if not search:
                return None
            try:
                async with AsyncSession(impersonate=CHROME_TARGET) as session:
                    resp = await get_with_retry(session, search, headers=API_HEADERS, timeout=12, allow_redirects=False)
                    if resp.status_code != 200 or not resp.text.lstrip().startswith("["):
                        _absent[f"vtex:{host}"] = time.monotonic()
                        continue
                    seg = await get_with_retry(session, f"{base}/api/segments", headers=API_HEADERS, timeout=12, allow_redirects=False)
                    currency = parse_vtex_segments(seg.json()) if seg.status_code == 200 and seg.text.lstrip().startswith("{") else None
                    data = parse_vtex_products(resp.json(), url, currency, product_id)
                    if data:
                        return data
            except Exception as exc:
                logger.debug(f"[PlatformApiExtra] vtex {host}: {type(exc).__name__}: {exc}")
        return None
