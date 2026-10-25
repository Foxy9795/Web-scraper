# Ported from Antigravity/pricehound/backend/app/scraper/promotion_stacking_engine.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
promotion_stacking_engine.py — Smart Coupon & Stackable Deal Arbitrage Engine.

Detects and models all promotional discount schedules applied on product pages:
  1. On-Page Click-to-Clip Digital Coupons (e.g. "Save $15.00 with coupon")
  2. Percentage Discount Vouchers (e.g. "Extra 20% off at checkout")
  3. Promotional Promo Codes (e.g. "Use code TECH10 for $10 discount")
  4. True Landed Price Calculation:
     Base Price - Total Coupon Discounts + Shipping & Mandatory Fees.
"""

from __future__ import annotations

import logging
import re
from typing import Optional, List, Tuple
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.promotion_stacking")


class PromotionalBreakdown(BaseModel):
    has_active_promotion: bool = False
    coupon_type: Optional[str] = None  # "CLIP_COUPON" | "PROMO_CODE" | "BUY_X_GET_Y"
    coupon_text: Optional[str] = None
    coupon_code: Optional[str] = None
    discount_amount: float = 0.0
    discount_percent: Optional[float] = None
    base_price: float = 0.0
    net_effective_price: float = 0.0
    shipping_cost: float = 0.0
    true_landed_price: float = 0.0
    currency: str = "USD"
    deal_intensity: str = "STANDARD"  # "STANDARD" | "GREAT_SAVINGS" | "FLASH_DEAL"


_CONDITIONAL_RE = re.compile(
    r"\b(?:above|over|min(?:imum)?|on\s+orders?|orders?\s+(?:of|above|over)|first\s+order|first\s+purchase|new\s+customers?|members?|subscribers?|sign[\s-]?up|select(?:ed)?\s+(?:items|products)|spend|when\s+you|if\s+you)\b",
    re.I
)


class PromotionStackingEngine:
    """
    Parses clip coupons, promo vouchers, and calculates bottom-line landed prices.
    """

    @classmethod
    def evaluate_promotions(
        cls,
        html: str,
        base_price: float,
        shipping_cost: float = 0.0,
        currency: str = "USD"
    ) -> PromotionalBreakdown:
        if not html or base_price <= 0:
            return PromotionalBreakdown(
                base_price=base_price,
                net_effective_price=base_price,
                shipping_cost=shipping_cost,
                true_landed_price=base_price + shipping_cost,
                currency=currency
            )

        soup = BeautifulSoup(html, "lxml")
        html_lower = html.lower()

        found_promo = False
        promo_type = None
        promo_text = None
        promo_code = None
        disc_amount = 0.0
        disc_pct = None

        # ── 1. Digital Click-to-Clip Coupon (Amazon / Walmart / Target style) ────────
        coupon_selectors = [
            "#couponBadge", ".couponBadge", "[data-csa-c-coupon-type]",
            ".promo-badge", "[id*='coupon']", "[class*='coupon-badge']",
            ".a-size-small.a-color-success"
        ]

        for sel in coupon_selectors:
            for el in soup.select(sel):
                t = el.get_text(separator=" ", strip=True)
                t_low = t.lower()
                if "coupon" in t_low or "save" in t_low or "clip" in t_low:
                    is_conditional = bool(_CONDITIONAL_RE.search(t))
                    # Match dollar amount: "Save $15.00 with coupon" or "Apply $20 coupon"
                    m_doll = re.search(r"(?:save|apply|clip)\s*[\$₹£€]?\s*([\d,]+\.?\d*)\s*(?:coupon|with coupon)?", t, re.I)
                    # Match percent: "Save 15% with coupon" or "Apply 10% coupon"
                    m_pct = re.search(r"(?:save|apply|clip)\s*(\d{1,2})%\s*(?:coupon|with coupon)?", t, re.I)

                    if m_pct:
                        p_val = float(m_pct.group(1))
                        if 1 <= p_val <= 90:
                            found_promo = True
                            promo_type = "CLIP_COUPON"
                            promo_text = t[:100]
                            if is_conditional:
                                disc_pct = None
                                disc_amount = 0.0
                            else:
                                disc_pct = p_val
                                disc_amount = round(base_price * (p_val / 100.0), 2)
                            break
                    elif m_doll:
                        d_val = UniversalPriceSanitizer.parse_numeric_price(m_doll.group(1))
                        if d_val and 0 < d_val < base_price:
                            found_promo = True
                            promo_type = "CLIP_COUPON"
                            promo_text = t[:100]
                            if is_conditional:
                                disc_pct = None
                                disc_amount = 0.0
                            else:
                                disc_amount = d_val
                                disc_pct = round((d_val / base_price) * 100.0, 1)
                            break
            if found_promo:
                break

        # ── 2. On-Page Promo Code Banners ──────────────────────────────────────────
        if not found_promo:
            m_code = re.search(r"(?:use|with)\s+code\s+([A-Z0-9_-]{4,15})\s+(?:for|to save)\s+[\$₹£€]?\s*(\d+%?|\d+\.?\d*)\s*(?:off)?([^\n\r<]{0,80})", html, re.I)
            if m_code:
                code_str = m_code.group(1).upper()
                benefit_str = m_code.group(2)
                context_tail = m_code.group(3) if m_code.lastindex >= 3 else ""
                full_matched = m_code.group(0) + " " + context_tail
                is_conditional = bool(_CONDITIONAL_RE.search(full_matched))

                found_promo = True
                promo_type = "PROMO_CODE"
                promo_code = code_str
                promo_text = f"Use code {code_str} for {benefit_str} off"
                if context_tail.strip():
                    promo_text += f" {context_tail.strip()}"

                if is_conditional:
                    disc_pct = None
                    disc_amount = 0.0
                else:
                    if "%" in benefit_str:
                        pct = float(benefit_str.replace("%", ""))
                        disc_pct = pct
                        disc_amount = round(base_price * (pct / 100.0), 2)
                    else:
                        amt = UniversalPriceSanitizer.parse_numeric_price(benefit_str)
                        if amt and amt < base_price:
                            disc_amount = amt
                            disc_pct = round((amt / base_price) * 100.0, 1)

        # Bottom-line calculations
        net_effective = max(0.01, round(base_price - disc_amount, 2)) if base_price > 0 else 0.0
        true_landed = round(net_effective + max(0.0, shipping_cost), 2)

        # Intensity rating
        intensity = "STANDARD"
        if disc_pct and disc_pct >= 25.0:
            intensity = "FLASH_DEAL"
        elif disc_pct and disc_pct >= 10.0:
            intensity = "GREAT_SAVINGS"

        return PromotionalBreakdown(
            has_active_promotion=found_promo,
            coupon_type=promo_type,
            coupon_text=promo_text,
            coupon_code=promo_code,
            discount_amount=disc_amount,
            discount_percent=disc_pct,
            base_price=base_price,
            net_effective_price=net_effective,
            shipping_cost=shipping_cost,
            true_landed_price=true_landed,
            currency=currency,
            deal_intensity=intensity
        )
