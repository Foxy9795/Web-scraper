"""What an international store shows a shopper in the PERSON'S country: real price, delivery charge, delivery date and stock, read from the store's own page.

Amazon's regional sites (amazon.de, amazon.com, amazon.co.uk ...) answer a visitor from India with the price in rupees, "INR 3,401.11 delivery" (shipping plus
the import charges Amazon collects) and a delivery date. The shopper can also pick the country in the "Deliver to" box; that box is one request
(`/portal-migration/hz/glow/address-change`) which this module sends with the same anti-forgery token the page itself carries, so the answer is for the
country on the saved address even when the server's own address is elsewhere. Nothing is computed: every figure is text on the store's page. A store that
cannot be read this way simply has no "in your country" row.
"""
from __future__ import annotations

import asyncio
import html as html_lib
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

from curl_cffi.requests import AsyncSession

from app.scraper.browser_identity import CHROME_TARGET
from app.scraper.ship_signals import location_used_from_soup
from app.services.store_country import store_country_code

logger = logging.getLogger("pricehound.market_view")

_CSRF_RE = re.compile(r'anti-csrftoken-a2z"\s*:\s*"([^"]+)"')
# Out of stock is a statement about the item. "Cannot be shipped to your selected delivery location" is a statement about the PLACE (ships_to_location), not stock.
_UNAVAILABLE_RE = re.compile(r"currently unavailable|out of stock", re.I)
_CAPTCHA_RE = re.compile(r"validateCaptcha|Type the characters you see in this image|Enter the characters you see below|opfcaptcha|Sorry, we just need to make sure you.re not a robot", re.I)
_NO_SHIP_RE = re.compile(r"cannot be shipped to your selected delivery location|can.t be shipped to your selected|does not ship to|not available for delivery to", re.I)
_CUR_SYMBOLS = {"₹": "INR", "€": "EUR", "£": "GBP", "$": "USD"}


def _amount(text: str) -> Optional[Dict[str, Any]]:
    """('INR 3,401.11' | '€1,104.83' | 'USD 10.99') -> {"currency", "amount"}; European decimal commas are read by position of the last separator."""
    m = re.match(r"\s*([A-Z]{3}|[₹€£$])\s?([\d][\d.,]*)", (text or "").replace("\xa0", " "))
    if not m:
        return None
    code = _CUR_SYMBOLS.get(m.group(1), m.group(1))
    num = m.group(2).rstrip(".,")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", num):          # "1.499" / "1.234.567": dots are thousands separators
        num = num.replace(".", "")
    elif "," in num and "." in num:
        num = num.replace(",", "") if num.rfind(".") > num.rfind(",") else num.replace(".", "").replace(",", ".")
    elif "," in num:
        head, _, tail = num.rpartition(",")
        num = head.replace(",", "") + "." + tail if len(tail) <= 2 else num.replace(",", "")
    try:
        value = float(num)
    except ValueError:
        return None
    return {"currency": code, "amount": value} if value > 0 else None


def parse_amazon_market_page(page_html: str, url: str) -> Optional[Dict[str, Any]]:
    """The shopper-country facts from an Amazon product page already fetched with the country set: price, delivery charge, delivery date, stock.
    Read from the page's own buy box markup (price, the delivery block's data attributes, the availability line); nothing is computed."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page_html or "", "lxml")
    out: Dict[str, Any] = {}
    price_el = soup.select_one(
        "#corePrice_feature_div span.a-price:not(.a-text-price) span.a-offscreen, #corePriceDisplay_desktop_feature_div span.a-price:not(.a-text-price) span.a-offscreen, "
        "#apex_desktop span.a-price:not(.a-text-price) span.a-offscreen")
    price = _amount(price_el.get_text(" ", strip=True)) if price_el else None
    if price:
        out["price"], out["currency"] = price["amount"], price["currency"]
    avail = soup.select_one("#availability")
    avail_text = avail.get_text(" ", strip=True) if avail else ""
    if avail_text:
        out["in_stock"] = False if _UNAVAILABLE_RE.search(avail_text) else (True if re.search(r"in stock|only \d+ left|available|auf lager", avail_text, re.I) else None)
    elif price:
        out["in_stock"] = None
    block = soup.select_one("#deliveryBlockMessage, #mir-layout-DELIVERY_BLOCK, #desktop_buybox")
    region_text = block.get_text(" ", strip=True) if block else ""
    carrier = block.select_one("[data-csa-c-delivery-price]") if block else None
    if carrier is not None:
        raw = (carrier.get("data-csa-c-delivery-price") or "").strip()
        if raw.upper() == "FREE":
            out["delivery_cost"] = 0.0
        else:
            cost = _amount(raw)
            if cost and (not out.get("currency") or cost["currency"] == out["currency"]):
                out["delivery_cost"] = cost["amount"]
        when = (carrier.get("data-csa-c-delivery-time") or "").strip()
        if when:
            out["delivery_text"] = f"Delivery {when}"
    elif re.search(r"\bFREE\s+(?:delivery|shipping)\b(?!\s+(?:on|over|above|when|for|with|if|to)\b)", region_text, re.I):
        out["delivery_cost"] = 0.0
    if out.get("in_stock") is None and _UNAVAILABLE_RE.search(region_text):
        out["in_stock"] = False
    buybox = soup.select_one("#desktop_buybox, #buybox, #availability")
    if _NO_SHIP_RE.search(region_text) or (buybox is not None and _NO_SHIP_RE.search(buybox.get_text(" ", strip=True))):
        out["ships_to_country"] = False          # the store's own buy box says it cannot deliver to the chosen country
        out["ships_to_location"] = False         # same fact under the name every scrape result uses; stock is NOT touched by it
    shown = location_used_from_soup(soup)
    if shown:
        out["location_used"] = shown
    return out if out.get("price") or out.get("in_stock") is False or out.get("ships_to_country") is False else None

# ── reading a listing with the delivery location set ─────────────────────────────────────────────────────────────────────────────────────────────
# The address-change request is the one the store's own "Deliver to" box sends, with the anti-forgery token the page itself carries. The cookies it
# returns are kept per marketplace + location for a day so the next read of the same place needs no second change. A check page (CAPTCHA) is never
# solved or worked around here: the result is "needs_owner_browser", and the person opens the page in their own browser.
JAR_TTL_SECONDS = 24 * 3600
GATE_SIZE = 2                                      # Amazon is never hit by more than two location reads at once
_jars: Dict[Tuple[str, str, str], Tuple[float, Dict[str, str]]] = {}
_gates: Dict[int, asyncio.Semaphore] = {}
STATUS_OK, STATUS_OWNER_BROWSER, STATUS_NOT_READ = "ok", "needs_owner_browser", "not_read"
_AMAZON_HOST_RE = re.compile(r"(?:www\.)?amazon\.(?:com|[a-z]{2}|co\.[a-z]{2}|com\.[a-z]{2})")


def _gate() -> asyncio.Semaphore:
    loop_id = id(asyncio.get_running_loop())
    gate = _gates.get(loop_id)
    if gate is None:
        gate = _gates[loop_id] = asyncio.Semaphore(GATE_SIZE)
    return gate


def _new_session(cookies: Optional[Dict[str, str]] = None) -> AsyncSession:
    return AsyncSession(impersonate=CHROME_TARGET, cookies=cookies or None)


def _jar_get(key: Tuple[str, str, str]) -> Optional[Dict[str, str]]:
    entry = _jars.get(key)
    if entry and time.time() - entry[0] < JAR_TTL_SECONDS:
        return dict(entry[1])
    _jars.pop(key, None)
    return None


def _jar_put(key: Tuple[str, str, str], session: Any) -> None:
    try:
        jar = {c.name: c.value for c in session.cookies.jar}
    except Exception:
        try:
            jar = dict(session.cookies.get_dict())
        except Exception:
            jar = {}
    if jar:
        _jars[key] = (time.time(), jar)


def is_check_page(text: str) -> bool:
    """A robot / CAPTCHA page. It is reported, never solved."""
    return bool(text) and bool(_CAPTCHA_RE.search(text))


def _norm_postcode(value: Optional[str]) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def location_payload(marketplace_country: Optional[str], country: str, postcode: Optional[str]) -> Optional[Dict[str, str]]:
    """Same country as the marketplace: the address-change with the postcode. Another country: the COUNTRY payload. None when there is nothing to change to."""
    country = (country or "").upper()
    base = {"deviceType": "web", "storeContext": "generic", "pageType": "Detail", "actionSource": "glow"}
    if marketplace_country and marketplace_country == country:
        if not postcode:
            return None
        return {"locationType": "LOCATION_INPUT", "zipCode": postcode, "countryCode": country, **base}
    return {"locationType": "COUNTRY", "district": country, "countryCode": country, **base}


def location_used_from_page(page_html: str) -> Optional[str]:
    from bs4 import BeautifulSoup
    return location_used_from_soup(BeautifulSoup(page_html or "", "lxml"))


async def amazon_with_location(url: str, country: str, postcode: Optional[str] = None, *, want_html: bool = False, timeout: float = 20.0) -> Dict[str, Any]:
    """The listing as the store shows it with the delivery location set to `country` (+ `postcode` when the store is in that country).

    Always returns a dict with `status`: "ok" (facts below), "needs_owner_browser" (the store showed a check; open the page in your own browser) or
    "not_read" (the page could not be read that way). On "ok": price / currency / in_stock / delivery_* as the page states them, `ships_to_location`
    (False when the page says it cannot deliver there; True when it priced the item for that place), `location_used` (the page's own "Deliver to" text),
    `country`, `postal`, `observed_at`, `source`; and `html` when `want_html`."""
    parts = urlparse(url)
    host = (parts.netloc or "").lower()
    country = (country or "").upper()
    if not _AMAZON_HOST_RE.fullmatch(host) or len(country) != 2:
        return {"status": STATUS_NOT_READ, "reason": "not an Amazon product address"}
    origin = f"{parts.scheme}://{parts.netloc}"
    market_country = store_country_code(host, None)
    payload = location_payload(market_country, country, postcode)
    key = (host.removeprefix("www."), country, _norm_postcode(postcode) if market_country == country else "")
    out: Dict[str, Any] = {"country": country, "postal": postcode or None}
    try:
        async with _gate():
            jar = _jar_get(key)
            async with _new_session(jar) as session:
                first = await session.get(url, timeout=timeout, allow_redirects=True)
                if is_check_page(first.text or ""):
                    return {**out, "status": STATUS_OWNER_BROWSER, "reason": "the store showed a check page"}
                if first.status_code != 200 or not first.text:
                    return {**out, "status": STATUS_NOT_READ, "reason": f"HTTP {first.status_code}"}
                page = first.text
                shown_now = _norm_postcode(location_used_from_page(page))
                already = bool(jar) and (market_country != country or (_norm_postcode(postcode) and _norm_postcode(postcode) in shown_now))
                if payload is not None and not already:
                    token = _CSRF_RE.search(html_lib.unescape(page))
                    if not token:
                        return {**out, "status": STATUS_NOT_READ, "reason": "no location token on the page (the page is for wherever the server is)"}
                    resp = await session.post(
                        f"{origin}/portal-migration/hz/glow/address-change?actionSource=glow", json=payload, timeout=timeout,
                        headers={"anti-csrftoken-a2z": token.group(1), "x-requested-with": "XMLHttpRequest", "origin": origin, "referer": url,
                                 "accept": "application/json, text/javascript, */*; q=0.01"})
                    if is_check_page(resp.text or ""):
                        return {**out, "status": STATUS_OWNER_BROWSER, "reason": "the store showed a check page"}
                    if resp.status_code != 200:
                        return {**out, "status": STATUS_NOT_READ, "reason": f"location change HTTP {resp.status_code}"}
                    second = await session.get(url, timeout=timeout, allow_redirects=True)
                    if is_check_page(second.text or ""):
                        return {**out, "status": STATUS_OWNER_BROWSER, "reason": "the store showed a check page"}
                    if second.status_code != 200 or not second.text:
                        return {**out, "status": STATUS_NOT_READ, "reason": f"HTTP {second.status_code}"}
                    page = second.text
                    _jar_put(key, session)
                facts = parse_amazon_market_page(page, url)
    except Exception as exc:
        logger.info("location read of %s for %s failed: %s", host, country, type(exc).__name__)
        return {**out, "status": STATUS_NOT_READ, "reason": type(exc).__name__}
    if not facts:
        return {**out, "status": STATUS_NOT_READ, "reason": "no price or delivery notice on the page"}
    if facts.get("ships_to_location") is not False and facts.get("price"):
        facts["ships_to_location"] = True          # the store priced it for the chosen place
    facts.update({**out, "status": STATUS_OK, "observed_at": datetime.now(timezone.utc).isoformat(),
                  "source": "the store's own page, delivery set to " + country + (f" {postcode}" if postcode else "")})
    if want_html:
        facts["html"] = page
    return facts


async def amazon_market_view(url: str, country: str, timeout: float = 20.0) -> Optional[Dict[str, Any]]:
    """The listing as the store shows it for `country` (two letters), or None when it cannot be read that way (kept for older callers; see amazon_with_location)."""
    facts = await amazon_with_location(url, country, None, timeout=timeout)
    if facts.get("status") != STATUS_OK:
        return None
    facts.pop("status", None)
    return facts
