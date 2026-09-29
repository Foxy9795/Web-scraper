"""
PriceHound Gen 5 — Universal 850-Store Scraping Engine.
Provides high-stealth, multi-strategy scraping, platform drivers, and card-by-card
entity verification across the entire 850-store e-commerce ecosystem.
Zero-Tolerance Invariant: Never return synthetic data; reject any candidate card
that fails exact model/edition/category matching.
"""

import re
import json
import urllib.parse
import logging
from typing import Dict, Any, List, Optional, Tuple, Set
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from app.scraper.base_parser import ScrapedData, parse_numeric_price
from app.services.currency import infer_currency_from_domain_or_text
from app.services.image_resolver import upgrade_cdn_image_url
from app.scraper.entity_matcher import is_exact_entity_match, EntitySignature
from app.services.store_registry import find_store_by_domain
from app.scraper.price_sanitizer import UniversalPriceSanitizer

logger = logging.getLogger("pricehound.universal_store_engine")

DESKTOP_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
MOBILE_SAFARI_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"


class UniversalStoreEngine:
    """
    Universal scraping and discovery engine for all 850 stores in the PriceHound ecosystem.
    Dispatches requests to dedicated store drivers or universal platform drivers.
    """

    # -------------------------------------------------------------------------
    # 1. DIRECT PRODUCT PAGE PARSER (Multi-Strategy Extraction)
    # -------------------------------------------------------------------------
    @staticmethod
    def parse_product_page_html(html: str, url: str, target_title: str = "", target_brand: str = "") -> Optional[ScrapedData]:
        """
        Extracts structured product data from any store product detail page (PDP)
        using a cascade of:
        1. JSON-LD Schema.org/Product (Most reliable across modern stores)
        2. Next.js __NEXT_DATA__ / Nuxt __NUXT__ hydration state
        3. OpenGraph / Twitter Meta Tags
        4. Platform-Specific DOM Selectors (Amazon, Walmart, Flipkart, GameStop, Shopify, Magento, WooCommerce)
        5. Exact Entity Validation (ensuring the PDP actually matches the target product)
        """
        if not html or len(html) < 100:
            return None

        domain = urllib.parse.urlparse(url).netloc.replace("www.", "").lower()
        soup = BeautifulSoup(html, "lxml")

        # Strategy 1: JSON-LD Schema.org/Product
        json_ld_data = UniversalStoreEngine._extract_json_ld(soup, url, domain)
        if json_ld_data and json_ld_data.price and json_ld_data.price > 0:
            if target_title:
                _, is_valid = is_exact_entity_match(target_title, json_ld_data.title or "", target_brand)
                if not is_valid:
                    logger.warning(f"JSON-LD extracted title '{json_ld_data.title}' failed entity match against '{target_title}'")
                    return None
            return json_ld_data

        # Strategy 2: Next.js __NEXT_DATA__
        next_data = UniversalStoreEngine._extract_next_data(html, url, domain)
        if next_data and next_data.price and next_data.price > 0:
            if target_title:
                _, is_valid = is_exact_entity_match(target_title, next_data.title or "", target_brand)
                if not is_valid:
                    logger.warning(f"Next.js extracted title '{next_data.title}' failed entity match against '{target_title}'")
                    return None
            return next_data

        # Strategy 3: Dedicated Store & Platform DOM Selectors
        dom_data = UniversalStoreEngine._extract_via_dom_selectors(soup, html, url, domain)
        if dom_data and dom_data.price and dom_data.price > 0:
            if target_title:
                _, is_valid = is_exact_entity_match(target_title, dom_data.title or "", target_brand)
                if not is_valid:
                    logger.warning(f"DOM extracted title '{dom_data.title}' failed entity match against '{target_title}'")
                    return None
            return dom_data

        # Strategy 4: OpenGraph & Microdata Fallback
        og_data = UniversalStoreEngine._extract_opengraph(soup, url, domain)
        if og_data and og_data.price and og_data.price > 0:
            if target_title:
                _, is_valid = is_exact_entity_match(target_title, og_data.title or "", target_brand)
                if not is_valid:
                    return None
            return og_data

        return None

    # -------------------------------------------------------------------------
    # 2. STORE SEARCH SCRAPERS WITH CARD-BY-CARD ENTITY VALIDATION
    # -------------------------------------------------------------------------
    @staticmethod
    async def search_store_live(
        domain: str,
        query: str,
        target_title: str = "",
        target_brand: str = "",
        min_similarity: float = 0.35
    ) -> List[Dict[str, Any]]:
        """
        Executes a live search against a specific store, parses product cards,
        and enforces CARD-BY-CARD entity validation.
        Any card that is an accessory (controller when searching console) or wrong edition
        (Series S when searching Series X) is STRICTLY REJECTED.
        """
        clean_domain = domain.replace("www.", "").lower()
        match_title = target_title.strip() or query.strip()

        # Route to dedicated store scrapers
        if "amazon." in clean_domain:
            return await UniversalStoreEngine._search_amazon(clean_domain, query, match_title, target_brand, min_similarity)
        elif "walmart.com" in clean_domain:
            return await UniversalStoreEngine._search_walmart(query, match_title, target_brand, min_similarity)
        elif "flipkart.com" in clean_domain:
            return await UniversalStoreEngine._search_flipkart(query, match_title, target_brand, min_similarity)
        elif "gamestop.com" in clean_domain:
            return await UniversalStoreEngine._search_gamestop(query, match_title, target_brand, min_similarity)
        elif "bestbuy.com" in clean_domain:
            return await UniversalStoreEngine._search_bestbuy(query, match_title, target_brand, min_similarity)
        elif "target.com" in clean_domain:
            return await UniversalStoreEngine._search_target(query, match_title, target_brand, min_similarity)
        elif "newegg.com" in clean_domain:
            return await UniversalStoreEngine._search_newegg(query, match_title, target_brand, min_similarity)
        elif "bhphotovideo.com" in clean_domain:
            return await UniversalStoreEngine._search_bhphoto(query, match_title, target_brand, min_similarity)
        elif "nike.com" in clean_domain:
            return await UniversalStoreEngine._search_nike(clean_domain, query, match_title, target_brand, min_similarity)
        else:
            # Generic 850-Store Search via Search Query Endpoint & Meta-Search
            return await UniversalStoreEngine._search_generic_store(clean_domain, query, match_title, target_brand, min_similarity)

    # -------------------------------------------------------------------------
    # DEDICATED STORE SEARCH IMPLEMENTATIONS (With Invariant Enforcement)
    # -------------------------------------------------------------------------

    @staticmethod
    async def _search_amazon(domain: str, query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        search_url = f"https://www.{domain}/s?k={urllib.parse.quote_plus(query)}"
        headers = {"User-Agent": DESKTOP_UA, "Accept-Language": "en-US,en;q=0.9"}
        cookies = {"i18n-prefs": "USD" if "amazon.com" in domain else ("INR" if ".in" in domain else "GBP")}

        try:
            async with AsyncSession(impersonate="chrome124", cookies=cookies) as s:
                r = await s.get(search_url, headers=headers, timeout=12)
                if r.status_code != 200 or not r.text:
                    return []
                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select("div[data-asin]:not([data-asin=''])")
                results = []

                for card in cards[:12]:
                    asin = card.get("data-asin", "").strip()
                    title_el = card.select_one("h2 a span, h2 span, a.a-link-normal span")
                    price_el = card.select_one("span.a-price span.a-offscreen, span.a-price-whole")
                    img_el = card.select_one("img.s-image")

                    if not asin or not title_el or not price_el:
                        continue

                    cand_title = title_el.get_text(strip=True)
                    price = parse_numeric_price(price_el.get_text(strip=True))
                    if not price or price <= 0:
                        continue

                    # Card-by-card strict entity validation
                    score, is_valid = is_exact_entity_match(match_title, cand_title, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    # Extract original price / MRP
                    orig_price_el = card.select_one("span.a-price.a-text-price span.a-offscreen, span.a-text-strike")
                    orig_price = parse_numeric_price(orig_price_el.get_text(strip=True)) if orig_price_el else None

                    curr = "INR" if ".in" in domain else ("GBP" if ".co.uk" in domain else "USD")
                    img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None
                    store_name = "Amazon India" if ".in" in domain else ("Amazon UK" if ".co.uk" in domain else "Amazon US")

                    results.append({
                        "title": cand_title,
                        "price": price,
                        "original_price": orig_price,
                        "currency": curr,
                        "url": f"https://www.{domain}/dp/{asin}",
                        "image_url": img_url,
                        "store_name": store_name,
                        "domain": domain,
                        "sku": asin,
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception as e:
            logger.debug(f"Amazon search error for {query}: {e}")
            return []

    @staticmethod
    async def _search_walmart(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        search_url = f"https://www.walmart.com/search?q={urllib.parse.quote_plus(query)}"
        headers = {"User-Agent": MOBILE_SAFARI_UA, "Accept-Language": "en-US,en;q=0.9"}

        try:
            async with AsyncSession(impersonate="safari17_2_ios") as s:
                r = await s.get(search_url, headers=headers, timeout=12)
                if r.status_code != 200 or not r.text or "Robot or human?" in r.text:
                    return []
                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select("div[data-item-id]")
                results = []

                for card in cards[:12]:
                    title_el = card.select_one("span[data-automation-id='product-title'], a span.w_iUH7, h2")
                    price_el = card.select_one("span[itemprop='price'], div[data-testid='unified-global-product-price'], [data-testid='ugpp-main-price'], div[data-automation-id='product-price'] span.w_iUH7, div[data-automation-id='product-price']")
                    link_el = card.select_one("a[href*='/ip/'], a")
                    img_el = card.select_one("img[data-testid='productTileImage'], img")

                    if not title_el or not price_el:
                        continue

                    cand_title = title_el.get_text(strip=True)
                    price = parse_numeric_price(price_el.get_text(strip=True))
                    if not price or price <= 0:
                        continue

                    # Card-by-card strict entity validation (Rejects Series S when searching Series X!)
                    score, is_valid = is_exact_entity_match(match_title, cand_title, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    href = link_el.get("href", "") if link_el else ""
                    if href and not href.startswith("http"):
                        href = f"https://www.walmart.com{href}"

                    # Clean tracking parameters from Walmart URL
                    clean_url = href.split("?")[0] if "/ip/" in href else href
                    img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                    was_el = card.select_one("span[data-automation-id='was-price'], span.strike")
                    orig_price = parse_numeric_price(was_el.get_text(strip=True)) if was_el else None

                    results.append({
                        "title": cand_title,
                        "price": price,
                        "original_price": orig_price,
                        "currency": "USD",
                        "url": clean_url or search_url,
                        "image_url": img_url,
                        "store_name": "Walmart",
                        "domain": "walmart.com",
                        "sku": card.get("data-item-id", ""),
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception as e:
            logger.debug(f"Walmart search error for {query}: {e}")
            return []

    @staticmethod
    async def _search_flipkart(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        search_url = f"https://www.flipkart.com/search?q={urllib.parse.quote_plus(query)}"
        headers = {"User-Agent": MOBILE_SAFARI_UA, "Accept-Language": "en-US,en;q=0.9"}

        try:
            async with AsyncSession(impersonate="safari17_2_ios") as s:
                r = await s.get(search_url, headers=headers, timeout=12)
                if r.status_code != 200 or not r.text:
                    return []
                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select("div[data-id]")
                results = []

                for card in cards[:12]:
                    # Extract text content and link
                    link_el = card.select_one("a[href*='/p/'], a")
                    text = card.get_text(separator=" ", strip=True)

                    # Extract price
                    price_match = re.search(r"₹\s*([\d,]+)", text)
                    if not price_match:
                        continue
                    price = parse_numeric_price(price_match.group(1))
                    if not price or price <= 0:
                        continue

                    # Extract title
                    title_text = ""
                    title_el = card.select_one("div.KzDlHZ, div._4rR01T, a.wjcEIp, a.s1Q9rs, div._2WkVRV")
                    if title_el:
                        title_text = title_el.get_text(strip=True)
                    else:
                        # Find text before price symbol
                        p_pos = text.find("₹")
                        if p_pos > 5:
                            title_text = text[:p_pos].strip()

                    if not title_text or len(title_text) < 5:
                        continue

                    # Card-by-card strict entity validation (Rejects Series S when searching Series X!)
                    score, is_valid = is_exact_entity_match(match_title, title_text, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    href = link_el.get("href", "") if link_el else ""
                    if href and not href.startswith("http"):
                        href = f"https://www.flipkart.com{href}"

                    # Clean Flipkart URL
                    clean_url = href.split("?")[0] if "/p/" in href else href
                    img_el = card.select_one("img")
                    img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                    # Extract MRP
                    all_prices = re.findall(r"₹\s*([\d,]+)", text)
                    orig_price = parse_numeric_price(all_prices[1]) if len(all_prices) >= 2 else None
                    if orig_price and orig_price < price:
                        orig_price = None

                    results.append({
                        "title": title_text,
                        "price": price,
                        "original_price": orig_price,
                        "currency": "INR",
                        "url": clean_url or search_url,
                        "image_url": img_url,
                        "store_name": "Flipkart",
                        "domain": "flipkart.com",
                        "sku": card.get("data-id", ""),
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception as e:
            logger.debug(f"Flipkart search error for {query}: {e}")
            return []

    @staticmethod
    async def _search_gamestop(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        """
        GameStop Search Resolver with strict Controller vs Console segregation.
        """
        search_url = f"https://www.gamestop.com/search/?q={urllib.parse.quote_plus(query)}"
        headers = {"User-Agent": DESKTOP_UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(search_url, headers=headers, timeout=12)
                if r.status_code != 200 or not r.text or "Just a moment..." in r.text:
                    # Cloudflare challenge - fallback to meta search resolver for GameStop
                    return await UniversalStoreEngine._search_via_meta_for_domain("gamestop.com", query, match_title, target_brand, min_similarity)

                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select(".product-grid-tile, .product-tile, div[data-pid]")
                results = []

                for card in cards[:10]:
                    title_el = card.select_one(".product-name a, .pdp-link a, h3 a, a.product-tile-link")
                    price_el = card.select_one(".actual-price, .product-price .price, span.price")
                    img_el = card.select_one("img.tile-image, img")

                    if not title_el or not price_el:
                        continue

                    cand_title = title_el.get_text(strip=True)
                    price = parse_numeric_price(price_el.get_text(strip=True))
                    if not price or price <= 0:
                        continue

                    # Card-by-card strict entity validation (Rejects Controller when searching Console!)
                    score, is_valid = is_exact_entity_match(match_title, cand_title, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    href = title_el.get("href", "")
                    if href and not href.startswith("http"):
                        href = f"https://www.gamestop.com{href}"

                    img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                    results.append({
                        "title": cand_title,
                        "price": price,
                        "original_price": None,
                        "currency": "USD",
                        "url": href.split("?")[0],
                        "image_url": img_url,
                        "store_name": "GameStop",
                        "domain": "gamestop.com",
                        "sku": card.get("data-pid", ""),
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception as e:
            logger.debug(f"GameStop direct search error for {query}: {e}")
            return await UniversalStoreEngine._search_via_meta_for_domain("gamestop.com", query, match_title, target_brand, min_similarity)

    @staticmethod
    async def _search_bestbuy(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        search_url = f"https://www.bestbuy.com/site/searchpage.jsp?st={urllib.parse.quote_plus(query)}"
        headers = {"User-Agent": DESKTOP_UA, "Accept-Language": "en-US,en;q=0.9"}
        cookies = {"intl_splash": "false"}

        try:
            async with AsyncSession(impersonate="chrome124", cookies=cookies) as s:
                r = await s.get(search_url, headers=headers, timeout=12)
                if r.status_code != 200 or not r.text:
                    return await UniversalStoreEngine._search_via_meta_for_domain("bestbuy.com", query, match_title, target_brand, min_similarity)

                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select("li.sku-item")
                results = []

                for card in cards[:10]:
                    title_el = card.select_one("h4.sku-title a, h4.sku-header a")
                    price_el = card.select_one(".priceView-customer-price span, .pricing-price__regular-price")
                    img_el = card.select_one("img.product-image")

                    if not title_el or not price_el:
                        continue

                    cand_title = title_el.get_text(strip=True)
                    price = parse_numeric_price(price_el.get_text(strip=True))
                    if not price or price <= 0:
                        continue

                    score, is_valid = is_exact_entity_match(match_title, cand_title, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    href = title_el.get("href", "")
                    if href and not href.startswith("http"):
                        href = f"https://www.bestbuy.com{href}"

                    img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                    results.append({
                        "title": cand_title,
                        "price": price,
                        "original_price": None,
                        "currency": "USD",
                        "url": href.split("?")[0],
                        "image_url": img_url,
                        "store_name": "Best Buy",
                        "domain": "bestbuy.com",
                        "sku": card.get("data-sku-id", ""),
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception:
            return await UniversalStoreEngine._search_via_meta_for_domain("bestbuy.com", query, match_title, target_brand, min_similarity)

    @staticmethod
    async def _search_target(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        return await UniversalStoreEngine._search_via_meta_for_domain("target.com", query, match_title, target_brand, min_similarity)

    @staticmethod
    async def _search_newegg(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        return await UniversalStoreEngine._search_via_meta_for_domain("newegg.com", query, match_title, target_brand, min_similarity)

    @staticmethod
    async def _search_bhphoto(query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        return await UniversalStoreEngine._search_via_meta_for_domain("bhphotovideo.com", query, match_title, target_brand, min_similarity)

    @staticmethod
    async def _search_nike(domain: str, query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        search_url = f"https://www.{domain}/w?q={urllib.parse.quote_plus(query)}"
        headers = {"User-Agent": DESKTOP_UA, "Accept-Language": "en-US,en;q=0.9"}

        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(search_url, headers=headers, timeout=12)
                if r.status_code != 200 or not r.text:
                    return []
                soup = BeautifulSoup(r.text, "lxml")
                cards = soup.select("div.product-card, div[data-testid='product-card']")
                results = []

                for card in cards[:8]:
                    title_el = card.select_one("div.product-card__title, a.product-card__link-overlay, div[data-testid='product-card__title']")
                    price_el = card.select_one("div.product-price, div[data-testid='product-price'], span.is--current-price")
                    link_el = card.select_one("a.product-card__link-overlay, a[data-testid='product-card__link-overlay']")
                    img_el = card.select_one("img.product-card__hero-image, img")

                    if not title_el or not price_el:
                        continue

                    cand_title = title_el.get_text(strip=True)
                    price = parse_numeric_price(price_el.get_text(strip=True))
                    if not price or price <= 0:
                        continue

                    score, is_valid = is_exact_entity_match(match_title, cand_title, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    href = link_el.get("href", "") if link_el else ""
                    img_url = upgrade_cdn_image_url(img_el.get("src", "")) if img_el else None

                    results.append({
                        "title": cand_title,
                        "price": price,
                        "original_price": None,
                        "currency": "INR" if ".in" in domain else "USD",
                        "url": href or search_url,
                        "image_url": img_url,
                        "store_name": "Nike India" if ".in" in domain else "Nike US",
                        "domain": domain,
                        "sku": "",
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception as e:
            logger.debug(f"Nike search error for {query}: {e}")
            return []

    @staticmethod
    async def _search_generic_store(domain: str, query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        """Searches any of the 850 canonical stores using high-precision meta-search."""
        return await UniversalStoreEngine._search_via_meta_for_domain(domain, query, match_title, target_brand, min_similarity)

    @staticmethod
    async def _search_via_meta_for_domain(target_domain: str, query: str, match_title: str, target_brand: str, min_similarity: float) -> List[Dict[str, Any]]:
        """
        Direct domain-targeted meta-search query: site:{domain} {query} price buy online.
        Extracts authentic PDP URL, price, and verifies exact entity match.
        """
        clean_d = target_domain.replace("www.", "").lower()
        search_query = f"site:{clean_d} {query} price buy"
        ddg_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(search_query)}"
        headers = {"User-Agent": DESKTOP_UA, "Accept-Language": "en-US,en;q=0.9"}

        try:
            async with AsyncSession(impersonate="chrome124") as s:
                r = await s.get(ddg_url, headers=headers, timeout=10)
                if r.status_code != 200 or not r.text:
                    return []

                soup = BeautifulSoup(r.text, "lxml")
                results = []

                for res in soup.select(".result"):
                    title_a = res.select_one(".result__title a")
                    snippet_el = res.select_one(".result__snippet")
                    if not title_a:
                        continue

                    cand_title = title_a.get_text(strip=True)
                    snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                    raw_href = title_a.get("href", "")

                    m = re.search(r"uddg=([^&]+)", raw_href)
                    target_url = urllib.parse.unquote(m.group(1)) if m else raw_href
                    if not target_url.startswith("http") or clean_d not in target_url.lower():
                        continue

                    # Card-by-card strict entity validation (Rejects Series S, Rejects Controllers)
                    score, is_valid = is_exact_entity_match(match_title, cand_title, target_brand)
                    if not is_valid or score < min_similarity:
                        continue

                    # Extract price from snippet/title using UniversalPriceSanitizer
                    curr = infer_currency_from_domain_or_text(clean_d, snippet)
                    price = UniversalPriceSanitizer.extract_best_price_from_snippet(snippet, cand_title, currency=curr)
                    if not price or price <= 0:
                        continue

                    store_meta = find_store_by_domain(clean_d)
                    store_name = store_meta["name"] if store_meta else clean_d.capitalize()

                    results.append({
                        "title": cand_title,
                        "price": price,
                        "original_price": None,
                        "currency": curr,
                        "url": target_url.split("?")[0],
                        "image_url": None,
                        "store_name": store_name,
                        "domain": clean_d,
                        "sku": "",
                        "similarity_score": score,
                        "in_stock": True,
                    })

                return results
        except Exception as e:
            logger.debug(f"Meta search error for {target_domain}: {e}")
            return []

    # -------------------------------------------------------------------------
    # PDP EXTRACTION STRATEGY HELPERS
    # -------------------------------------------------------------------------

    @staticmethod
    def _extract_json_ld(soup: BeautifulSoup, url: str, domain: str) -> Optional[ScrapedData]:
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or script.text or "{}")
                items = data if isinstance(data, list) else [data]

                for item in items:
                    t = item.get("@type", "")
                    if t == "Product" or (isinstance(t, list) and "Product" in t):
                        name = item.get("name", "")
                        offers = item.get("offers", {})
                        if isinstance(offers, list):
                            offers = offers[0] if offers else {}

                        curr = offers.get("priceCurrency") or infer_currency_from_domain_or_text(domain)
                        raw_p = offers.get("price") or offers.get("lowPrice")
                        price = UniversalPriceSanitizer.parse_numeric_price(raw_p, currency=curr, domain=domain, source_type="jsonld")
                        
                        orig_price = None
                        if offers.get("highPrice"):
                            orig_price = UniversalPriceSanitizer.parse_numeric_price(offers.get("highPrice"), currency=curr, domain=domain, source_type="jsonld")

                        price, orig_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, orig_price)
                        avail = "InStock" in str(offers.get("availability", ""))
                        images = item.get("image", [])
                        img_url = images[0] if isinstance(images, list) and images else (images if isinstance(images, str) else None)

                        if price and price > 0:
                            return ScrapedData(
                                title=name,
                                price=price,
                                original_price=orig_price,
                                currency=curr,
                                image_url=upgrade_cdn_image_url(img_url) if img_url else None,
                                in_stock=avail,
                                image_candidates=[upgrade_cdn_image_url(img_url)] if img_url else [],
                            )
            except Exception:
                pass
        return None

    @staticmethod
    def _extract_next_data(html: str, url: str, domain: str) -> Optional[ScrapedData]:
        soup = BeautifulSoup(html, "lxml")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script or not script.string:
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>([\s\S]*?)</script>', html)
            raw_json = m.group(1) if m else None
        else:
            raw_json = script.string

        if not raw_json:
            return None

        try:
            data = json.loads(raw_json)
            props = data.get("props", {}).get("pageProps", {})
            prod = props.get("product") or props.get("initialData", {}).get("product") or props.get("initialState", {}).get("product")
            if prod and isinstance(prod, dict):
                title = prod.get("title") or prod.get("name")
                curr = infer_currency_from_domain_or_text(domain)
                price = UniversalPriceSanitizer.parse_numeric_price(
                    prod.get("price") or prod.get("currentPrice") or prod.get("offers", {}).get("price"),
                    currency=curr,
                    domain=domain,
                    source_type="embedded_state"
                )
                if price and price > 0:
                    img = prod.get("imageUrl") or prod.get("image")
                    return ScrapedData(
                        title=title,
                        price=price,
                        currency=curr,
                        image_url=upgrade_cdn_image_url(img) if img else None,
                        in_stock=True
                    )
        except Exception:
            pass
        return None

    @staticmethod
    def _extract_via_dom_selectors(soup: BeautifulSoup, html: str, url: str, domain: str) -> Optional[ScrapedData]:
        title_selectors = [
            "#productTitle", "h1[data-automation-id='product-title']", "h1.product-title",
            "h1.pdp-title", "h1.page-title", "h1", "h2.title"
        ]

        title = None
        for sel in title_selectors:
            el = soup.select_one(sel)
            if el and len(el.get_text(strip=True)) > 5:
                title = el.get_text(strip=True)
                break

        curr = infer_currency_from_domain_or_text(domain)
        price, orig_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            currency=curr,
            domain=domain
        )

        if price and price > 0:
            return ScrapedData(
                title=title or "Tracked Product",
                price=price,
                original_price=orig_price,
                currency=curr,
                in_stock=True
            )
        return None
        return None

    @staticmethod
    def _extract_opengraph(soup: BeautifulSoup, url: str, domain: str) -> Optional[ScrapedData]:
        title_tag = soup.find("meta", property="og:title")
        price_tag = soup.find("meta", property="product:price:amount") or soup.find("meta", property="og:price:amount")
        img_tag = soup.find("meta", property="og:image")

        if price_tag:
            price = parse_numeric_price(price_tag.get("content", ""))
            if price and price > 0:
                title = title_tag.get("content", "") if title_tag else ""
                img = img_tag.get("content", "") if img_tag else None
                return ScrapedData(
                    title=title,
                    price=price,
                    currency=infer_currency_from_domain_or_text(domain),
                    image_url=upgrade_cdn_image_url(img) if img else None,
                    in_stock=True
                )
        return None
