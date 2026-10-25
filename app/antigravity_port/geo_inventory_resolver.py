# Ported from Antigravity/pricehound/backend/app/scraper/geo_inventory_resolver.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
geo_inventory_resolver.py — Postal Code / Store Location Hyper-Local Inventory & Pricing Engine.

Enables institutional-grade geographic price differentiation and in-store pickup intelligence.
Retailers vary prices and fulfillment availability by consumer ZIP code / postal code.

Supports:
  - Walmart (postal code cookies, nearest club/supercenter inventory)
  - Target (guest_zip, preferred_store_id, drive-up & in-store pickup status)
  - Best Buy (store pickup availability, aisle location, curbside eligibility)
  - Home Depot & Lowe's (local store unit pricing and aisle bay inventory)
  - Amazon (delivery ZIP estimate, Prime same-day delivery slots)
  - Croma & Reliance Digital (Indian 6-digit PIN code delivery feasibility & local store pickup)
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.geo_inventory")


class FulfillmentOption(BaseModel):
    fulfillment_type: str  # "SHIPPING" | "STORE_PICKUP" | "SAME_DAY_DELIVERY" | "CURBSIDE"
    is_available: bool
    estimated_arrival: Optional[str] = None
    cost: float = 0.0
    store_name: Optional[str] = None
    store_address: Optional[str] = None
    store_distance_miles: Optional[float] = None
    stock_quantity: Optional[int] = None


class GeoInventoryQuote(BaseModel):
    url: str
    store_domain: str
    postal_code: str
    effective_price: float
    currency: str = "USD"
    price_has_geo_surcharge: bool = False
    in_stock_for_delivery: bool = True
    in_stock_for_pickup: bool = False
    nearest_pickup_store: Optional[str] = None
    fulfillment_options: List[FulfillmentOption] = Field(default_factory=list)


class GeoInventoryResolver:
    """
    Simulates localized browser sessions with specific geographic delivery coordinates.
    """

    @staticmethod
    def get_geo_headers_and_cookies(domain: str, postal_code: str, store_id: Optional[str] = None) -> Dict[str, Dict[str, str]]:
        """
        Returns {'headers': {...}, 'cookies': {...}} targeted to the given postal code.
        """
        clean_d = domain.lower().removeprefix("www.")
        cookies: Dict[str, str] = {}
        headers: Dict[str, str] = {}

        if "walmart." in clean_d:
            cookies["vt_delivery_zip"] = postal_code
            cookies["postalCode"] = postal_code
            if store_id:
                cookies["preferredStore"] = store_id

        elif "target." in clean_d:
            cookies["guest_zip"] = postal_code
            if store_id:
                cookies["preferred_store_id"] = store_id

        elif "bestbuy." in clean_d:
            cookies["bby_rdp"] = f"zipCode={postal_code}"
            cookies["zipCode"] = postal_code

        elif "homedepot." in clean_d:
            cookies["THD_CUSTOMER"] = f"zipCode={postal_code}"
            if store_id:
                cookies["locStoreNum"] = store_id

        elif "amazon." in clean_d:
            headers["x-amzn-delivery-zip"] = postal_code
            cookies["delivery-zip"] = postal_code

        elif "croma." in clean_d or "reliancedigital." in clean_d:
            cookies["pincode"] = postal_code
            headers["x-pincode"] = postal_code

        return {"headers": headers, "cookies": cookies}

    @staticmethod
    def parse_geo_fulfillment(html: str, url: str, postal_code: str) -> Optional[GeoInventoryQuote]:
        """
        Extracts localized fulfillment options, delivery windows, and pickup availability from page HTML.
        """
        if not html:
            return None

        domain = urlparse(url).netloc.lower().removeprefix("www.")
        soup = BeautifulSoup(html, "lxml")

        fulfillment_list: List[FulfillmentOption] = []
        is_delivery_available = True
        is_pickup_available = False
        pickup_store = None
        effective_price = 0.0

        # Find price on page
        price_el = soup.select_one("[data-test='product-price'], [itemprop='price'], .price, span.a-price-whole")
        if price_el:
            p = UniversalPriceSanitizer.parse_numeric_price(price_el.get_text(strip=True))
            if p and p > 0:
                effective_price = p

        # 1. Pickup signals
        pickup_containers = soup.select("[data-test*='pickup'], .store-pickup, [class*='pickup'], [id*='pickup'], [data-test='store-fulfillment']")
        for c in pickup_containers:
            txt = c.get_text(separator=" ", strip=True).lower()
            if any(k in txt for k in ["store pickup", "pick up today", "ready in 2 hours", "in store pickup", "curbside"]):
                if not any(k in txt for k in ["not available", "out of stock", "unavailable"]):
                    is_pickup_available = True
                    # Try to extract store name
                    m_store = re.search(r"(?:at|near)\s+([A-Za-z0-9\s,]{4,30})(?:store|\.|\band\b|$)", txt)
                    if m_store:
                        pickup_store = m_store.group(1).strip().title()

                    fulfillment_list.append(FulfillmentOption(
                        fulfillment_type="STORE_PICKUP",
                        is_available=True,
                        estimated_arrival="Ready in 2 hours" if "2 hours" in txt else "Today",
                        cost=0.0,
                        store_name=pickup_store or "Nearest Store"
                    ))
                    break

        # 2. Shipping signals
        ship_containers = soup.select("[data-test*='shipping'], [data-test*='delivery'], .delivery-facet, [class*='shipping-time'], #delivery-message")
        for sc in ship_containers:
            txt = sc.get_text(separator=" ", strip=True)
            if any(k in txt.lower() for k in ["arrives", "get it by", "delivery", "shipping"]):
                m_date = re.search(r"(?:arrives|get it by|delivered by)\s+([A-Za-z]+,?\s+[A-Za-z0-9\s]+?)(?:\.|\n|$|with)", txt, re.I)
                speed = m_date.group(1).strip() if m_date else "Standard Shipping"
                m_cost = re.search(r'\$([0-9]+(?:\.[0-9]{2})?)', txt)
                cost = float(m_cost.group(1)) if m_cost else 0.0

                fulfillment_list.append(FulfillmentOption(
                    fulfillment_type="SHIPPING",
                    is_available=True,
                    estimated_arrival=speed,
                    cost=cost
                ))
                break

        if not fulfillment_list:
            # Baseline standard shipping if page didn't have localized markup
            fulfillment_list.append(FulfillmentOption(
                fulfillment_type="SHIPPING",
                is_available=True,
                estimated_arrival="Standard Shipping",
                cost=0.0
            ))

        return GeoInventoryQuote(
            url=url,
            store_domain=domain,
            postal_code=postal_code,
            effective_price=effective_price or 0.0,
            currency="USD",
            price_has_geo_surcharge=False,
            in_stock_for_delivery=is_delivery_available,
            in_stock_for_pickup=is_pickup_available,
            nearest_pickup_store=pickup_store,
            fulfillment_options=fulfillment_list
        )

    @classmethod
    async def resolve_fulfillment(cls, url: str, postal_code: str, store_id: Optional[str] = None) -> Optional[GeoInventoryQuote]:
        """
        Fetches the product page or runs cascade with localized headers and cookies for the postal code.
        """
        from urllib.parse import urlparse
        from app.scraper.cascade import ScraperCascade
        from app.scraper.fetch_policy import get_with_retry
        from app.scraper.browser_identity import CHROME_TARGET
        from curl_cffi.requests import AsyncSession

        domain = urlparse(url).netloc.lower().removeprefix("www.")
        geo_params = cls.get_geo_headers_and_cookies(domain, postal_code, store_id)
        headers = geo_params.get("headers", {})
        cookies = geo_params.get("cookies", {})

        html = None
        try:
            async with AsyncSession(impersonate=CHROME_TARGET, cookies=cookies) as s:
                resp = await get_with_retry(s, url, headers=headers, timeout=12)
                if resp.status_code == 200 and resp.text:
                    html = resp.text
        except Exception as e:
            logger.debug(f"[GeoInventoryResolver] Direct localized fetch failed for {url}: {e}")

        if not html:
            cascade = ScraperCascade()
            res, _ = await cascade.scrape(url)
            html = cascade._last_html or ""

        return cls.parse_geo_fulfillment(html, url, postal_code)

