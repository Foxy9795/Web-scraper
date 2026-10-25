# Ported from Antigravity/pricehound/backend/app/scraper/opengraph_microdata_extractor.py (2026-10-23). Not wired into the cascade; opt-in import only. See docs/ANTIGRAVITY_PORT.md.
"""
opengraph_microdata_extractor.py — Dedicated High-Fidelity OpenGraph, Twitter Cards & HTML5 Microdata Extractor.

Extracts structured product intelligence from semantic meta tags and microdata specifications:
- OpenGraph (og:price:amount, og:price:currency, og:title, og:image)
- Facebook / Pinterest Product Graph (product:price:amount, product:sale_price:amount, product:availability)
- Twitter Cards (twitter:data1, twitter:title, twitter:image)
- HTML5 Schema.org Microdata (itemscope itemtype="http://schema.org/Product")
"""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import urlparse
from bs4 import BeautifulSoup, Tag

from app.scraper.base_parser import ScrapedData
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url

logger = logging.getLogger("pricehound.opengraph_microdata")

_OOS_TERMS = frozenset({"out of stock", "outofstock", "discontinued", "sold out", "unavailable"})
_IN_STOCK_TERMS = frozenset({"in stock", "instock", "available", "preorder", "in_stock"})


class OpenGraphMicrodataExtractor:
    """
    Extracts structured product data from OpenGraph, Twitter Cards, and HTML5 Microdata.
    """

    @classmethod
    def extract(cls, html: str, url: str = "", domain: str = "") -> Optional[ScrapedData]:
        if not html:
            return None

        clean_domain = (domain or urlparse(url).netloc or "").lower().removeprefix("www.").strip()
        soup = BeautifulSoup(html, "lxml")

        # 1. Try HTML5 Microdata first (higher specificity to individual product scope)
        micro_data = cls._extract_microdata(soup, url, clean_domain)
        if micro_data and micro_data.price and micro_data.price > 0:
            return micro_data

        # 2. Try OpenGraph / Twitter Cards
        og_data = cls._extract_opengraph(soup, url, clean_domain)
        if og_data and og_data.price and og_data.price > 0:
            return og_data

        return None

    @classmethod
    def _extract_microdata(cls, soup: BeautifulSoup, url: str, domain: str) -> Optional[ScrapedData]:
        prod_scope = soup.find(lambda t: t.has_attr("itemscope") and any(
            "schema.org/product" in str(t.get("itemtype", "")).lower() for _ in [1]
        )) or soup

        price_tag = prod_scope.find(attrs={"itemprop": re.compile(r"^price$", re.I)})
        if not price_tag:
            return None

        # Currency
        curr_tag = prod_scope.find(attrs={"itemprop": re.compile(r"^priceCurrency$", re.I)})
        curr = (
            curr_tag.get("content") or curr_tag.get_text(strip=True)
            if curr_tag else infer_currency_from_domain_or_text(domain)
        )

        raw_p = price_tag.get("content") or price_tag.get_text(strip=True)
        price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=curr, domain=domain, source_type="microdata")
        if not price or price <= 0:
            return None

        # Title
        title_tag = prod_scope.find(attrs={"itemprop": re.compile(r"^(?:name|title)$", re.I)})
        title = (title_tag.get("content") or title_tag.get_text(strip=True)) if title_tag else ""
        if not title:
            h1 = soup.find("h1")
            title = h1.get_text(strip=True) if h1 else ""
        if not title and soup.title:
            title = soup.title.get_text(strip=True)
            title = re.sub(r"\s+[|\-–—]\s+.*$", "", title).strip()

        # Image
        img_tag = prod_scope.find(attrs={"itemprop": re.compile(r"^image$", re.I)})
        img_url = None
        if img_tag:
            raw_img = img_tag.get("src") or img_tag.get("content") or img_tag.get("href")
            if raw_img:
                img_url = upgrade_cdn_image_url(str(raw_img))

        # Availability
        in_stock = True
        avail_tag = prod_scope.find(attrs={"itemprop": re.compile(r"^availability$", re.I)})
        if avail_tag:
            avail_str = (avail_tag.get("href") or avail_tag.get("content") or avail_tag.get_text(strip=True)).lower()
            if any(term in avail_str for term in _OOS_TERMS):
                in_stock = False

        # SKU
        sku_tag = prod_scope.find(attrs={"itemprop": re.compile(r"^(?:sku|gtin13|gtin|mpn|model)$", re.I)})
        sku = (sku_tag.get("content") or sku_tag.get_text(strip=True)) if sku_tag else None

        return ScrapedData(
            title=title or "",
            price=price,
            original_price=price,
            currency=curr,
            in_stock=in_stock,
            image_url=img_url,
            sku=sku,
            url=url,
            store_domain=domain,
            resolution_layer="L2_OPENGRAPH_MICRODATA"
        )

    @classmethod
    def _extract_opengraph(cls, soup: BeautifulSoup, url: str, domain: str) -> Optional[ScrapedData]:
        # Price Amount
        p_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:price:amount|product:price:amount|product:sale_price:amount)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:price:amount|product:price:amount|product:sale_price:amount|price|product_price|product:price|twitter:data1)$", re.I)})
            or soup.find("meta", property=re.compile(r"^(?:twitter:data1|price)$", re.I))
        )
        raw_p = ""
        if p_tag:
            raw_p = p_tag.get("content", "").strip()
        else:
            # Check description tags for explicit price mention ("From ₹2,999", "Price: $19.99")
            desc_tag = (
                soup.find("meta", property=re.compile(r"^(?:og:description|product:description)$", re.I))
                or soup.find("meta", attrs={"name": re.compile(r"^(?:description|og:description|twitter:description)$", re.I)})
            )
            if desc_tag and desc_tag.get("content"):
                d_text = desc_tag.get("content", "").strip()
                m_price = re.search(r"(?:from|price|buy for|only|at)\s*([₹$€£]\s*[\d,]+(?:\.\d{2})?)\b", d_text, re.I)
                if m_price:
                    raw_p = m_price.group(1)
        if not raw_p:
            return None

        # Currency
        curr_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:price:currency|product:price:currency)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:price:currency|product:price:currency|currency|price_currency)$", re.I)})
        )
        curr = curr_tag.get("content", "").strip().upper() if curr_tag else infer_currency_from_domain_or_text(domain)

        price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=curr, domain=domain, source_type="opengraph")
        if not price or price <= 0:
            return None

        # Original / MRP Price
        orig_tag = (
            soup.find("meta", property=re.compile(r"^(?:product:original_price:amount|product:regular_price:amount)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:product:original_price:amount|product:regular_price:amount|original_price|mrp)$", re.I)})
        )
        orig_price = None
        if orig_tag:
            orig_price = UniversalPriceSanitizer.parse_numeric_price(orig_tag.get("content", ""), currency=curr, domain=domain, source_type="opengraph")

        # Title
        t_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:title|product:title)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:title|product:title|twitter:title)$", re.I)})
        )
        title = t_tag.get("content", "").strip() if t_tag else ""
        if not title:
            h1 = soup.find("h1")
            title = h1.get_text(strip=True) if h1 else ""
        if not title and soup.title:
            title = soup.title.get_text(strip=True)
            title = re.sub(r"\s+[|\-–—]\s+.*$", "", title).strip()

        # Image
        i_tag = (
            soup.find("meta", property=re.compile(r"^(?:og:image|og:image:secure_url|product:image)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:og:image|product:image|twitter:image)$", re.I)})
        )
        img_url = upgrade_cdn_image_url(i_tag.get("content", "").strip()) if i_tag else None

        # Availability
        in_stock = True
        avail_tag = (
            soup.find("meta", property=re.compile(r"^(?:product:availability|og:availability)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:product:availability|og:availability|availability)$", re.I)})
        )
        if avail_tag:
            avail_str = avail_tag.get("content", "").strip().lower()
            if any(term in avail_str for term in _OOS_TERMS):
                in_stock = False

        # SKU / Item ID
        id_tag = (
            soup.find("meta", property=re.compile(r"^(?:product:retailer_item_id|product:mfr_part_no)$", re.I))
            or soup.find("meta", attrs={"name": re.compile(r"^(?:product:retailer_item_id|product:mfr_part_no|sku)$", re.I)})
        )
        sku = id_tag.get("content", "").strip() if id_tag else None

        return ScrapedData(
            title=title or "",
            price=price,
            original_price=orig_price or price,
            currency=curr,
            in_stock=in_stock,
            image_url=img_url,
            sku=sku,
            url=url,
            store_domain=domain,
            resolution_layer="L2_OPENGRAPH_MICRODATA"
        )
