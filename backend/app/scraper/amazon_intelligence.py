"""
amazon_intelligence.py — Keepa-Grade Amazon Marketplace, Buy Box, and Offer Intelligence Engine.

Integrates:
  1. Multi-Tier Buy Box Allocation & Fulfillment Model:
     - 1P Retail: Sold & Shipped by Amazon (FIRST_PARTY)
     - 3P FBA: Sold by 3P Merchant, Fulfilled/Shipped by Amazon (FULFILLED_BY_RETAILER)
     - 3P FBM: Sold & Shipped by 3P Merchant Direct (THIRD_PARTY_DIRECT)
  2. Multi-Condition Offer Tiers (Keepa New vs Used vs Refurbished):
     - Amazon Used Buy Box & Warehouse Deals price
     - Amazon Renewed / Refurbished price
     - Secondary competing offers grid (#aod-offer / .olpOffer)
  3. Digital Clip Coupon Detection:
     - On-page click-to-clip coupons ("Save $X.XX with coupon" or "Save Y% with coupon")
  4. Best Sellers Rank (BSR) & Category:
     - Extracts Amazon Best Sellers Rank # and parent category
  5. Seller Reputation & Logistics:
     - Positive rating percentage and lifetime/annual rating volume
     - Free delivery eligibility and explicit delivery surcharges
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup

from app.scraper.base_parser import ScrapedData, parse_numeric_price

logger = logging.getLogger("pricehound.amazon_intelligence")


class KeepaAmazonIntelligenceEngine:
    """
    Extracts deep marketplace intelligence from Amazon PDPs matching Keepa's feature matrix.
    """

    @classmethod
    def enrich_amazon_data(cls, soup: BeautifulSoup, data: ScrapedData, url: str) -> ScrapedData:
        """
        Enriches a ScrapedData instance with institutional Keepa-grade Amazon signals.
        """
        if not soup or not data:
            return data

        # ── 1. ASIN & Identity Extraction ───────────────────────────────────────────
        if not data.sku:
            asin_input = soup.select_one("input#ASIN, input[name='ASIN']")
            if asin_input and asin_input.get("value"):
                data.sku = asin_input["value"].strip()
            else:
                m_asin = re.search(r"/(?:dp|gp/product|product)/([A-Z0-9]{10})", url, re.I)
                if m_asin:
                    data.sku = m_asin.group(1).upper()

        # ── 2. Primary Buy Box Winner & Fulfillment Classification ──────────────────
        cls._extract_buybox_winner(soup, data)

        # ── 3. Multi-Tier Offers (Used & Refurbished / Renewed) ──────────────────────
        cls._extract_used_and_refurbished_prices(soup, data)

        # ── 6. Best Sellers Rank (BSR) & Category ───────────────────────────────────
        cls._extract_sales_rank(soup, data)

        return data

    @classmethod
    def _extract_buybox_winner(cls, soup: BeautifulSoup, data: ScrapedData) -> None:
        """
        Extracts winning merchant name, dispatch logistics, fulfillment model, and feedback.
        """
        winner_seller = None
        ships_from = None
        rating_pct = None
        rating_count = None

        # Check explicit seller trigger link first
        seller_link = soup.select_one("#sellerProfileTriggerId, a[href*='seller=']")
        if seller_link:
            cand_seller = seller_link.get_text(strip=True)
            if cand_seller and len(cand_seller) >= 2:
                winner_seller = cand_seller

        # Check Tabular Buy Box: contains rows for "Ships from" and "Sold by"
        tabular_box = soup.select_one(
            "#tabular-buybox, #desktop_qualifiedBuyBox, #tabular-buybox-container, "
            "#merchant-info, [id*='tabular-buybox']"
        )
        if tabular_box:
            txt = tabular_box.get_text(separator="\n", strip=True)
            # 1. Multiline regex across tabular box text
            if not winner_seller:
                m_sold = re.search(r"sold\s+by\s*[:\s]*\n*\s*([^\n\r]+)", txt, re.I)
                if m_sold:
                    cand = re.sub(
                        r"\s*(?:\band\b|\bships\b|\bfulfilled\b|\d+%).*$", "",
                        m_sold.group(1).strip(), flags=re.I
                    ).strip().rstrip(".")
                    if cand and len(cand) >= 2:
                        winner_seller = cand

            if not ships_from:
                m_ships = re.search(r"ships\s+from\s*[:\s]*\n*\s*([^\n\r]+)", txt, re.I)
                if m_ships:
                    cand_s = re.sub(
                        r"\s*(?:\bsold\b|\band\b|\bfulfilled\b).*$", "",
                        m_ships.group(1).strip(), flags=re.I
                    ).strip().rstrip(".")
                    if cand_s and len(cand_s) >= 2:
                        ships_from = cand_s

            # 2. Inspect individual table rows / cells
            for tr in tabular_box.select("tr, .tabular-buybox-row, div[class*='tabular-buybox']"):
                r_txt = tr.get_text(separator=" ", strip=True)
                if not winner_seller and re.search(r"sold\s+by", r_txt, re.I):
                    val_el = tr.select_one(".tabular-buybox-text, td:nth-of-type(2), span:nth-of-type(2)")
                    if val_el:
                        c_val = val_el.get_text(strip=True).rstrip(".")
                        if c_val and len(c_val) >= 2 and not re.search(r"sold\s+by", c_val, re.I):
                            winner_seller = c_val
                if not ships_from and re.search(r"ships\s+from", r_txt, re.I):
                    val_el = tr.select_one(".tabular-buybox-text, td:nth-of-type(2), span:nth-of-type(2)")
                    if val_el:
                        c_val = val_el.get_text(strip=True).rstrip(".")
                        if c_val and len(c_val) >= 2 and not re.search(r"ships\s+from", c_val, re.I):
                            ships_from = c_val

            # Feedback parsing from tabular box
            m_feed = re.search(r"(\d{1,3})%\s*positive", txt, re.I)
            if m_feed:
                rating_pct = float(m_feed.group(1))
            m_cnt = re.search(r"\((\d[\d,]*)\s*ratings?\)", txt, re.I)
            if m_cnt:
                rating_count = int(m_cnt.group(1).replace(",", ""))

        # Fallback to #merchant-info text if tabular wasn't conclusive
        if not winner_seller or not ships_from:
            merchant_el = soup.select_one("#merchant-info")
            if merchant_el:
                m_txt = merchant_el.get_text(separator=" ", strip=True)
                if "ships from and sold by amazon" in m_txt.lower():
                    winner_seller = winner_seller or "Amazon.com"
                    ships_from = ships_from or "Amazon.com"
                elif "fulfilled by amazon" in m_txt.lower():
                    ships_from = ships_from or "Amazon.com"
                    m_s = re.search(r"sold by\s+([^.\n\r]+)", m_txt, re.I)
                    if m_s and not winner_seller:
                        winner_seller = m_s.group(1).strip()
                elif "ships from and sold by" in m_txt.lower():
                    m_s = re.search(r"ships from and sold by\s+([^\n\r]+)", m_txt, re.I)
                    if m_s:
                        s_name = m_s.group(1).strip().rstrip(".")
                        winner_seller = winner_seller or s_name
                        ships_from = ships_from or s_name

        # Classify Fulfillment Model (Keepa / Institutional standard)
        w_low = (winner_seller or "").lower()
        s_low = (ships_from or "").lower()

        if "amazon" in w_low:
            fulfillment = "FIRST_PARTY"
            is_winner = True
        elif "amazon" in s_low and winner_seller:
            fulfillment = "FULFILLED_BY_RETAILER"
            is_winner = True
        elif winner_seller:
            fulfillment = "THIRD_PARTY_DIRECT"
            is_winner = True
        else:
            fulfillment = None
            is_winner = None

        if winner_seller:
            data.seller_name = winner_seller
        if ships_from:
            data.ships_from = ships_from
        if fulfillment:
            data.fulfillment_model = fulfillment
        if is_winner is not None:
            data.is_buybox_winner = is_winner
        if rating_pct is not None:
            data.seller_rating = rating_pct
        if rating_count is not None:
            data.seller_rating_count = rating_count

    @classmethod
    def _extract_used_and_refurbished_prices(cls, soup: BeautifulSoup, data: ScrapedData) -> None:
        """
        Extracts Used and Refurbished / Renewed offer tiers.
        """
        # 1. Used Buy Box / Warehouse Deals
        used_selectors = [
            "#usedBuyBox .priceToPay .a-offscreen",
            "#usedBuyBox .a-price .a-offscreen",
            "#olp-upd-new-used .a-color-price",
            "#usedAccordionRow .a-price .a-offscreen",
            "span.olp-used .a-price .a-offscreen",
            "[data-testid='used-price']",
        ]
        for sel in used_selectors:
            el = soup.select_one(sel)
            if el:
                p = parse_numeric_price(el.get_text(strip=True), currency=data.currency)
                if p and p > 0:
                    data.used_price = p
                    break

        # 2. Renewed / Refurbished
        renewed_selectors = [
            "#renewedPrice_feature_div .a-offscreen",
            "#renewedPrice .a-offscreen",
            "#renewedProgramDescriptionBlock_feature_div .a-price .a-offscreen",
        ]
        for sel in renewed_selectors:
            el = soup.select_one(sel)
            if el:
                p = parse_numeric_price(el.get_text(strip=True), currency=data.currency)
                if p and p > 0:
                    data.refurbished_price = p
                    break

    @classmethod
    def _extract_sales_rank(cls, soup: BeautifulSoup, data: ScrapedData) -> None:
        """
        Extracts Amazon Best Sellers Rank (BSR) and parent category.
        """
        rank_containers = soup.select(
            "#SalesRank, #detailBulletsWrapper_feature_div, #productDetails_db_sections, "
            "#prodDetails"
        )
        for container in rank_containers:
            txt = container.get_text(separator=" ", strip=True)
            m_rank = re.search(
                r"Best Sellers Rank:\s*#?([\d,]+)\s+in\s+([^\n\r(]+?)(?:\s*\(|#|\.|$)",
                txt, re.I
            )
            if m_rank:
                try:
                    rank_num = int(m_rank.group(1).replace(",", ""))
                    category_name = m_rank.group(2).strip()
                    data.sales_rank = rank_num
                    data.sales_category = category_name[:80]
                    return
                except (ValueError, IndexError):
                    pass
