"""
Resolvers for stores whose product pages are read but carry no price in anything a generic parser can reach (the 'NO_PRICE' coverage bucket).
Same rules as official_api_resolvers.py: the endpoint (or markup) the store's own page shows, a normal request, identity by the URL's own slug/id,
currency from the response, anything doubtful returns None. Nothing here invents a value.

  Schiit Audio   api.schiit.com/api/v1/product_families/<slug>   the Angular storefront's own call; slug from /products/<slug>
  GOAT           /web-api/v1/product_variants/buy_bar_data        the buy bar's per-size asks; template id read from the page's own productTemplate
  Google Store   store.google.com/.../product/<id>               the 'data-test=price' block of the server-rendered page (page markup, not an API)
  Gmarket        global.gmarket.co.kr/item?goodscode=<id>        the page's own __NEXT_DATA__ goods record for that goodscode (KRW sellPrice)
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.base_parser import ScrapedData
from app.scraper.browser_identity import CHROME_TARGET
from app.scraper.fetch_policy import get_with_retry

logger = logging.getLogger("pricehound.resolvers_noprice")
OFFICIAL_API = "OFFICIAL_API"
PAGE_DOM = "PAGE_DOM"
HOSTS = ("schiit.com", "goat.com", "store.google.com", "gmarket.co.kr", "global.gmarket.co.kr")


def _host(url: str) -> str:
    return (urlparse(url).netloc or "").lower().removeprefix("www.")


def _num(value: Any) -> Optional[float]:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


# ── Schiit Audio ─────────────────────────────────────────────────────────────────────────────────
def schiit_slug(url: str) -> Optional[str]:
    m = re.match(r"^/products/([a-z0-9][a-z0-9-]*)/?$", urlparse(url).path or "", re.I)
    return m.group(1).lower() if m and _host(url) == "schiit.com" else None


def parse_schiit_family(payload: Dict[str, Any], slug: str, url: str) -> Optional[ScrapedData]:
    """product_families/<slug>. Identity = the family's own slug; the price is its base price (what the storefront shows as 'FROM $x'),
    which must equal the cheapest active, non-B-stock product when the response lists products."""
    family = (payload or {}).get("product_family") if isinstance(payload, dict) else None
    if not isinstance(family, dict) or str(family.get("slug") or "").lower() != slug or not family.get("is_active", True):
        return None
    title = str(family.get("name") or "").strip()
    products: List[Dict[str, Any]] = [p for p in (family.get("products") or []) if isinstance(p, dict) and p.get("is_active", True) and not p.get("is_bstock")]
    cents = [c for c in (_num(p.get("price_cents")) for p in products) if c]
    base = _num(family.get("base_price_cents"))
    if not title or not (base or cents):
        return None
    if base and cents and base != min(cents):
        return None   # the family price and its products disagree: do not pick one
    currencies = {str(p.get("currency") or "").upper() for p in products if p.get("price_cents")}
    currency = (currencies.pop() if len(currencies) == 1 else "USD") if products else "USD"
    if not re.fullmatch(r"[A-Z]{3}", currency):
        return None
    data = ScrapedData(
        title=title, price=(base or min(cents)) / 100.0, currency=currency, sku=str(family.get("sku") or "") or None, brand="Schiit Audio",
        image_url=family.get("summary_image_url") or None, store_domain="schiit.com", url=url,
        resolution_layer="L0A_SCHIIT_API", winning_selector=f"api.schiit.com:product_families/{slug}", price_source=OFFICIAL_API, identity_verified=True,
    )
    stock = [p.get("in_stock") for p in products if isinstance(p.get("in_stock"), bool)]
    if stock:
        data.in_stock, data.in_stock_known = any(stock), True
        if not any(stock):
            data.price = None
    return data


# ── GOAT ─────────────────────────────────────────────────────────────────────────────────────────
def goat_slug(url: str) -> Optional[str]:
    m = re.match(r"^/(?:sneakers|apparel|accessories|collectibles|handbags|watches|home|electronics)/([a-z0-9][a-z0-9-]*)/?$", urlparse(url).path or "", re.I)
    return m.group(1).lower() if m and _host(url) == "goat.com" else None


def goat_template(html: str, slug: str) -> Optional[Dict[str, Any]]:
    """The page's own productTemplate block -> {id, name}; only when its slug is the URL's slug."""
    start = (html or "").find('"productTemplate":{')
    if start < 0:
        return None
    block = html[start:start + 6000]
    sl = re.search(r'"slug":"([^"]+)"', block)
    pid = re.search(r'"id":(\d{4,10})\b', block)
    name = re.search(r'"name":"((?:[^"\\]|\\.){3,200})"', block)
    if not (sl and pid and name) or sl.group(1).lower() != slug:
        return None
    return {"id": pid.group(1), "name": name.group(1).encode().decode("unicode_escape", "ignore") if "\\" in name.group(1) else name.group(1)}


def parse_goat_buy_bar(payload: Any, template: Dict[str, Any], url: str) -> Optional[ScrapedData]:
    """buy_bar_data: one row per size/condition with the lowest ask. The 'BUY NEW' price is the lowest ask over new, no-defect rows (any row when the
    item has no condition split); asks in a currency other than one single stated currency are refused."""
    rows = [r for r in (payload if isinstance(payload, list) else []) if isinstance(r, dict)]
    asks, currencies = [], set()
    for r in rows:
        cond = str(r.get("shoeCondition") or "new_no_defects")
        if cond != "new_no_defects":
            continue
        ask = r.get("lowestPriceCents") or {}
        amount = _num(ask.get("amount"))
        if amount:
            asks.append(amount / 100.0)
            currencies.add(str(ask.get("currency") or "").upper())
    if not asks or len(currencies) != 1 or not re.fullmatch(r"[A-Z]{3}", next(iter(currencies))):
        return None
    return ScrapedData(
        title=template["name"], price=min(asks), currency=next(iter(currencies)), store_domain="goat.com", url=url, sku=template["id"],
        resolution_layer="L0A_GOAT_API", winning_selector=f"goat.com:buy_bar_data?productTemplateId={template['id']}", price_source=OFFICIAL_API,
        identity_verified=True, in_stock=True, in_stock_known=True, condition="new",
    )


# ── Google Store ─────────────────────────────────────────────────────────────────────────────────
_GSTORE_CURRENCY = {"$": "USD", "CA$": "CAD", "A$": "AUD", "£": "GBP", "€": "EUR", "₹": "INR"}
_AMOUNT = re.compile(r"(CA\$|A\$|\$|£|€|₹)\s?([\d,]+(?:\.\d{1,2})?)")


def google_store_product(url: str) -> bool:
    return _host(url) == "store.google.com" and "/product/" in (urlparse(url).path or "")


def parse_google_store_page(html: str, url: str) -> Optional[ScrapedData]:
    """The product page's first data-test="price" block: 'From $749' with the struck-through list price after it. One currency throughout or nothing."""
    m = re.search(r'data-test=["\']price["\'][^>]*>(.*?)</div>', html or "", re.S)
    if not m:
        return None
    found = _AMOUNT.findall(re.sub(r"<[^>]+>", " ", m.group(1)))
    symbols = {s for s, _ in found}
    if not found or len(symbols) != 1:
        return None
    values = [_num(v.replace(",", "")) for _, v in found]
    if not values[0]:
        return None
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    name = re.sub(r"\s+", " ", title.group(1)).strip() if title else ""
    if not name:
        return None
    original = values[1] if len(values) > 1 and values[1] and values[1] > values[0] else None
    return ScrapedData(
        title=name, price=values[0], original_price=original, currency=_GSTORE_CURRENCY[next(iter(symbols))], store_domain="store.google.com", url=url,
        resolution_layer="L0A_GOOGLE_STORE_PAGE", winning_selector='store.google.com:[data-test="price"]', price_source=PAGE_DOM,
    )


# ── Gmarket ──────────────────────────────────────────────────────────────────────────────────────
def gmarket_goodscode(url: str) -> Optional[str]:
    m = re.search(r"[?&]goodscode=(\d{6,12})(?:&|$)", urlparse(url).query and "?" + urlparse(url).query, re.I)
    return m.group(1) if m and _host(url) in ("gmarket.co.kr", "global.gmarket.co.kr") and (urlparse(url).path or "").rstrip("/").lower() == "/item" else None


def _find_goods(node: Any, code: str) -> Optional[Dict[str, Any]]:
    if isinstance(node, dict):
        if str(node.get("goodsCode") or "") == code and node.get("goodsName") and _num(node.get("sellPrice")):
            return node
        for v in node.values():
            hit = _find_goods(v, code)
            if hit:
                return hit
    elif isinstance(node, list):
        for v in node:
            hit = _find_goods(v, code)
            if hit:
                return hit
    return None


def parse_gmarket_item(html: str, code: str, url: str) -> Optional[ScrapedData]:
    """__NEXT_DATA__ of an item page: the goods record whose goodsCode is the URL's own goodscode; sellPrice is in KRW (the page's USD figure is a conversion)."""
    m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html or "", re.S)
    if not m:
        return None
    try:
        goods = _find_goods(json.loads(m.group(1)), code)
    except ValueError:
        return None
    if not goods:
        return None
    price = _num(goods.get("sellPrice"))
    return ScrapedData(
        title=str(goods["goodsName"]).strip(), price=price, currency="KRW", sku=code, store_domain=_host(url), url=url,
        resolution_layer="L0A_GMARKET_NEXT_DATA", winning_selector=f"__NEXT_DATA__:goods[{code}].sellPrice", price_source="PAGE_STRUCTURED", identity_verified=True,
    ) if price else None


# ── dispatch ─────────────────────────────────────────────────────────────────────────────────────
async def try_resolve_noprice(url: str) -> Optional[ScrapedData]:
    host = _host(url)
    try:
        async with AsyncSession(impersonate=CHROME_TARGET) as session:
            if host == "schiit.com":
                slug = schiit_slug(url)
                if not slug:
                    return None
                resp = await get_with_retry(session, f"https://api.schiit.com/api/v1/product_families/{slug}", headers={"Accept": "application/json"}, timeout=12)
                ok = resp.status_code == 200 and resp.text.lstrip().startswith("{")
                return parse_schiit_family(resp.json(), slug, url) if ok else None
            if host == "goat.com":
                slug = goat_slug(url)
                if not slug:
                    return None
                page = await get_with_retry(session, f"https://www.goat.com/{urlparse(url).path.strip('/')}", timeout=20)
                template = goat_template(page.text, slug) if page.status_code == 200 else None
                if not template:
                    return None
                resp = await get_with_retry(session, f"https://www.goat.com/web-api/v1/product_variants/buy_bar_data?productTemplateId={template['id']}&countryCode=US",
                                            headers={"Accept": "application/json"}, timeout=12)
                ok = resp.status_code == 200 and resp.text.lstrip().startswith("[")
                return parse_goat_buy_bar(resp.json(), template, url) if ok else None
            if host in ("gmarket.co.kr", "global.gmarket.co.kr"):
                code = gmarket_goodscode(url)
                if not code:
                    return None
                resp = await get_with_retry(session, f"https://global.gmarket.co.kr/item?goodscode={code}", timeout=25)
                return parse_gmarket_item(resp.text, code, url) if resp.status_code == 200 else None
            if host == "store.google.com" and google_store_product(url):
                resp = await get_with_retry(session, url, timeout=25)
                return parse_google_store_page(resp.text, url) if resp.status_code == 200 else None
    except Exception as exc:
        logger.debug(f"[resolvers_noprice] {host}: {type(exc).__name__}: {exc}")
    return None
