# Ported from Antigravity/pricehound/backend/app/scraper/buybox_marketplace_engine.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
buybox_marketplace_engine.py — Institutional Buy-Box Winner & 3P Marketplace Intelligence.

Extracts:
  1. Primary Buy-Box Winner:
     - Winning merchant name ("Sold by")
     - Dispatch logistics ("Ships from")
     - Fulfillment classification: 1P Retailer vs FBA/WFS vs 3P Merchant Direct
     - Merchant reputation metrics (% positive feedback, review volume)
  2. Multi-Seller Competitive Landscape ("Other Sellers on Amazon / Walmart / Newegg / eBay"):
     - Competing seller price distribution
     - Condition spreads (New, Like New, Refurbished)
     - Spread vs Buy-Box winner (savings or premium)
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.buybox_marketplace")


class CompetingSellerOffer(BaseModel):
    seller_name: Optional[str] = None
    price: float
    currency: str = "USD"
    condition: str = "New"
    shipping_cost: float = 0.0
    seller_rating: Optional[float] = None
    ships_from: Optional[str] = None
    is_buybox_winner: bool = False
    price_delta_vs_winner: float = 0.0


class BuyBoxIntelligenceReport(BaseModel):
    has_marketplace_sellers: bool = False
    buybox_winner_name: Optional[str] = None
    ships_from: Optional[str] = None
    fulfillment_model: str = "FIRST_PARTY"  # FIRST_PARTY | FULFILLED_BY_RETAILER | THIRD_PARTY_DIRECT
    seller_positive_rating: Optional[float] = None
    seller_total_ratings: Optional[int] = None
    competing_offers_count: int = 0
    lowest_marketplace_price: Optional[float] = None
    highest_marketplace_price: Optional[float] = None
    competing_offers: List[CompetingSellerOffer] = Field(default_factory=list)


class BuyBoxMarketplaceEngine:
    """
    Decodes merchant buy-box allocations and secondary seller competition matrices.
    """

    @classmethod
    def extract_buybox_report(cls, html: str, url: str, currency: str = "USD") -> BuyBoxIntelligenceReport:
        if not html:
            return BuyBoxIntelligenceReport()

        soup = BeautifulSoup(html, "lxml")
        html_lower = html.lower()

        winner_seller = None
        ships_from = None
        fulfillment = "FIRST_PARTY"
        rating_pct = None
        rating_count = None

        # ── 1. Amazon Buy Box Detection ───────────────────────────────────────────────
        tabular_box = soup.select_one("#tabular-buybox, #desktop_qualifiedBuyBox, #merchant-info, [id*='merchant']")
        if tabular_box:
            txt = tabular_box.get_text(separator="\n", strip=True)
            for line in txt.splitlines():
                line = line.strip()
                m_sold = re.search(r"sold\s+by\s*[:\s]*([^\n\r]+)", line, re.I)
                if m_sold:
                    cand = re.sub(r"\s*(?:\band\b|\bships\b|\bfulfilled\b|\d+%).*$", "", m_sold.group(1).strip(), flags=re.I).strip()
                    if cand and len(cand) >= 2:
                        winner_seller = cand

                m_ships = re.search(r"ships\s+from\s*[:\s]*([^\n\r]+)", line, re.I)
                if m_ships:
                    cand_s = re.sub(r"\s*(?:\bsold\b|\band\b|\bfulfilled\b).*$", "", m_ships.group(1).strip(), flags=re.I).strip()
                    if cand_s and len(cand_s) >= 2:
                        ships_from = cand_s

            # Classify fulfillment
            w_low = (winner_seller or "").lower()
            s_low = (ships_from or "").lower()
            if any(k in w_low for k in ["amazon", "walmart", "target", "best buy"]):
                fulfillment = "FIRST_PARTY"
            elif any(k in s_low for k in ["amazon", "walmart", "target"]):
                fulfillment = "FULFILLED_BY_RETAILER"
            elif winner_seller:
                fulfillment = "THIRD_PARTY_DIRECT"

            # Check seller feedback: e.g. "98% positive over past 12 months (14,290 ratings)"
            m_feed = re.search(r"(\d{1,3})%\s*positive", txt, re.I)
            if m_feed:
                rating_pct = float(m_feed.group(1))
            m_cnt = re.search(r"\((\d[\d,]*)\s*ratings?\)", txt, re.I)
            if m_cnt:
                rating_count = int(m_cnt.group(1).replace(",", ""))

        # ── 2. Walmart Marketplace Seller Detection ──────────────────────────────────
        if not winner_seller:
            wm_seller = soup.select_one("[data-testid='seller-name'], [class*='seller-info']")
            if wm_seller:
                s_txt = wm_seller.get_text(strip=True)
                if s_txt:
                    winner_seller = s_txt
                    fulfillment = "FIRST_PARTY" if "walmart" in s_txt.lower() else "THIRD_PARTY_DIRECT"

        # ── 3. Competing Offers Grid ("Other sellers on Amazon / Walmart") ──────────
        competing: List[CompetingSellerOffer] = []
        offer_rows = soup.select("#aod-offer, .olpOffer, [data-testid*='marketplace-offer'], .marketplace-offer-row")
        
        # Primary price for delta comparison
        primary_price_el = soup.select_one("[data-test='product-price'], span.a-price-whole, [itemprop='price']")
        primary_price = UniversalPriceSanitizer.parse_numeric_price(primary_price_el.get_text(strip=True)) if primary_price_el else 0.0

        for row in offer_rows:
            r_text = row.get_text(separator=" ", strip=True)
            m_p = re.search(r"[\$₹£€]\s*([\d,]+\.?\d*)", r_text)
            if not m_p:
                continue

            p_val = UniversalPriceSanitizer.parse_numeric_price(m_p.group(1))
            if not p_val or p_val <= 0:
                continue

            # Extract seller name
            seller_node = row.select_one("[id*='seller'], [class*='seller'], a[href*='seller']")
            s_name = seller_node.get_text(strip=True) if seller_node else None

            # Condition
            cond = "New"
            if "used" in r_text.lower():
                cond = "Used"
            elif "refurbished" in r_text.lower() or "renewed" in r_text.lower():
                cond = "Refurbished"

            delta = round(p_val - (primary_price or p_val), 2)

            competing.append(CompetingSellerOffer(
                seller_name=s_name[:40] if s_name else None,
                price=p_val,
                currency=currency,
                condition=cond,
                shipping_cost=0.0,
                is_buybox_winner=False,
                price_delta_vs_winner=delta
            ))

        prices = [c.price for c in competing]
        min_p = min(prices) if prices else None
        max_p = max(prices) if prices else None

        return BuyBoxIntelligenceReport(
            has_marketplace_sellers=len(competing) > 0 or (fulfillment != "FIRST_PARTY" and winner_seller is not None),
            buybox_winner_name=winner_seller,
            ships_from=ships_from,
            fulfillment_model=fulfillment,
            seller_positive_rating=rating_pct,
            seller_total_ratings=rating_count,
            competing_offers_count=len(competing),
            lowest_marketplace_price=min_p,
            highest_marketplace_price=max_p,
            competing_offers=competing[:15]
        )
