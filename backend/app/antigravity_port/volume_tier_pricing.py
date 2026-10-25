# Ported from Antigravity/pricehound/backend/app/scraper/volume_tier_pricing.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
volume_tier_pricing.py — B2B Volume Tier Pricing & MAP Hidden Price Intelligence.

Extracts:
  1. Volume / Bulk Tier Discount Schedules:
     e.g. "Buy 1-4: $49.99, Buy 5-9: $44.99 (-10%), Buy 10+: $39.99 (-20%)"
  2. Minimum Advertised Price (MAP) cart concealment:
     e.g. "See price in cart", "Add to Cart for Price", MAP violation protection flags.
  3. Minimum Order Quantity (MOQ) constraints.
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.volume_pricing")


class PricingTier(BaseModel):
    min_quantity: int
    max_quantity: Optional[int] = None
    unit_price: float
    savings_percent: Optional[float] = None
    currency: str = "USD"


class VolumePricingProfile(BaseModel):
    has_volume_pricing: bool = False
    requires_cart_for_price: bool = False
    cart_trigger_message: Optional[str] = None
    minimum_order_quantity: int = 1
    tiers: List[PricingTier] = Field(default_factory=list)


class VolumeTierPricingExtractor:
    """
    Extracts quantity break tables, B2B wholesale tiers, and MAP concealment flags.
    """

    MAP_PHRASES = [
        "see price in cart",
        "add to cart to see price",
        "add to cart for price",
        "price in cart",
        "our price is too low to show",
        "see final price at checkout",
        "click to see price",
    ]

    @classmethod
    def extract_profile(cls, soup: BeautifulSoup, html: str, currency: str = "USD") -> VolumePricingProfile:
        requires_cart = False
        cart_msg = None
        html_lower = html.lower()

        # 1. Detect MAP concealment
        for phrase in cls.MAP_PHRASES:
            if phrase in html_lower:
                # Confirm with a visible element match
                el = soup.find(string=re.compile(re.escape(phrase), re.I))
                if el:
                    requires_cart = True
                    cart_msg = el.strip()
                    break

        # 2. Extract Volume Tiers from tables or lists
        tiers: List[PricingTier] = []
        moq = 1

        # Search for tier tables: [class*='tier'], [class*='volume'], [id*='bulk-pricing'], table.price-tiers
        tier_containers = soup.select(".bulk-pricing, .tier-pricing, [data-test*='volume-pricing'], table.tier-prices, .quantity-discount-table, [class*='bulk-price']")
        for container in tier_containers:
            rows = container.select("tr, li, .tier-row")
            for r in rows:
                txt = r.get_text(separator=" ", strip=True)
                # Matches patterns like: "5 - 9 $45.00" or "10+ $39.99" or "Buy 5 for $40 each"
                m_range = re.search(r"(\d+)\s*(?:-|to)\s*(\d+)\s*.*?[\$₹£€]?\s*([\d,]+\.?\d*)", txt, re.I)
                m_plus = re.search(r"(\d+)\s*\+?\s*.*?[\$₹£€]?\s*([\d,]+\.?\d*)", txt, re.I)

                if m_range:
                    q_min = int(m_range.group(1))
                    q_max = int(m_range.group(2))
                    p_val = UniversalPriceSanitizer.parse_numeric_price(m_range.group(3))
                    if p_val and p_val > 0:
                        tiers.append(PricingTier(min_quantity=q_min, max_quantity=q_max, unit_price=p_val, currency=currency))
                elif m_plus:
                    q_min = int(m_plus.group(1))
                    p_val = UniversalPriceSanitizer.parse_numeric_price(m_plus.group(2))
                    if p_val and p_val > 0 and q_min > 1:
                        tiers.append(PricingTier(min_quantity=q_min, max_quantity=None, unit_price=p_val, currency=currency))

            if tiers:
                break

        # Check MOQ
        m_moq = re.search(r"(?:minimum order quantity|moq|min\.?\s*order)\s*(?:is|:)?\s*(\d+)", html, re.I)
        if m_moq:
            moq = int(m_moq.group(1))

        # Calculate savings percent against the lowest tier
        if tiers and len(tiers) > 1:
            base_price = tiers[0].unit_price
            for t in tiers:
                if base_price > 0 and t.unit_price < base_price:
                    t.savings_percent = round(((base_price - t.unit_price) / base_price) * 100, 1)

        return VolumePricingProfile(
            has_volume_pricing=len(tiers) > 0,
            requires_cart_for_price=requires_cart,
            cart_trigger_message=cart_msg,
            minimum_order_quantity=moq,
            tiers=tiers
        )
