import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain, extract_image_url
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer
import logging
logger = logging.getLogger(__name__)


class WalmartParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "walmart.com"

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        # 1. High-Fidelity Next.js Embedded State Extraction
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        if m:
            try:
                import json
                state = json.loads(m.group(1))
                page_props = state.get("props", {}).get("pageProps", {})
                init_data = page_props.get("initialData", {}).get("data", {})
                prod = init_data.get("product", {}) or init_data.get("selectedProduct", {})
                if prod:
                    title = prod.get("name")
                    # Reject unrelated redirects (e.g. expired item ID redirected to random carousel product)
                    slug_match = re.search(r"/ip/([^/?#]+)/", url)
                    if slug_match and title:
                        slug_raw = slug_match.group(1).replace("-", " ")
                        if not slug_raw.isdigit() and len(slug_raw) > 6 and slug_raw.lower() not in ["ip", "product"]:
                            from app.scraper.dedup import calculate_token_similarity
                            if calculate_token_similarity(slug_raw, title) < 0.20:
                                return None

                    price_info = prod.get("priceInfo", {})
                    curr_price = price_info.get("currentPrice", {}).get("price")
                    if curr_price:
                        p_val = parse_numeric_price(curr_price)
                        was_val = parse_numeric_price(price_info.get("wasPrice", {}).get("price") or price_info.get("listPrice", {}).get("price"))
                        if not was_val:
                            was_val = p_val
                        
                        # In-stock check
                        avail = str(prod.get("availabilityStatus", "")).upper()
                        is_orderable = prod.get("isOrderable")
                        in_stock = avail != "OUT_OF_STOCK" and avail != "OUTOFSTOCK" and is_orderable is not False

                        img_info = prod.get("imageInfo", {})
                        img_url = img_info.get("thumbnailUrl") or (img_info.get("allImages", [{}])[0].get("url") if img_info.get("allImages") else None)

                        p_val, was_val = UniversalPriceSanitizer.validate_price_mrp_pair(p_val, was_val)

                        return ScrapedData(
                            title=title,
                            price=p_val,
                            original_price=was_val,
                            currency="USD",
                            in_stock=in_stock,
                            image_url=img_url,
                            url=url,
                            store_domain="walmart.com",
                            resolution_layer="layer2_walmart_nextdata"
                        )
            except Exception:
                logger.debug("walmart.parse: ignored error", exc_info=True)

        # 2. Schema.org JSON-LD Extraction
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "USD"
            data.store_domain = "walmart.com"
            data.resolution_layer = "layer2_walmart_jsonld"
            soup_pre = BeautifulSoup(html, "html.parser")
            
            # Robust out-of-stock check on DOM
            page_text = soup_pre.get_text(separator=" ").lower()
            if any(k in page_text for k in ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"]):
                data.in_stock = False
            if soup_pre.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
                data.in_stock = False

            if not data.original_price:
                strike_el = soup_pre.select_one("span[data-automation-id='was-price'], .was-price, span.strike, [data-testid='was-price']")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            if data.price:
                data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)
            return data

        # 3. CSS DOM Fallback
        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("h1", id="main-title") or \
                   soup.select_one("h1[itemprop='name']") or \
                   soup.select_one("span[data-automation-id='product-title']") or \
                   soup.select_one("a span.w_iUH7") or \
                   soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)
        title = re.sub(r"^In\s+\d+\+?\s+people's\s+carts\s+", "", title, flags=re.I).strip()

        title_lower = title.lower()
        if any(bad in title_lower for bad in ["couldn't find this page", "couldn’t find this page", "page not found", "robot or human", "access denied", "blocked"]):
            return None

        # Reject unrelated redirects (e.g. expired item ID redirected to random carousel product)
        slug_match = re.search(r"/ip/([^/?#]+)/", url)
        if slug_match and title:
            slug_raw = slug_match.group(1).replace("-", " ")
            if not slug_raw.isdigit() and len(slug_raw) > 6 and slug_raw.lower() not in ["ip", "product"]:
                from app.scraper.dedup import calculate_token_similarity
                if calculate_token_similarity(slug_raw, title) < 0.20:
                    return None


        # Check itemprop="price" content attribute first (cleanest)
        price = None
        itemprop_el = soup.select_one("span[itemprop='price'], [itemprop='price']")
        if itemprop_el:
            content_val = itemprop_el.get("content")
            if content_val:
                p = parse_numeric_price(content_val)
                if p and p > 0:
                    price = p

        price_sels = [
            "span[itemprop='price']",
            "div[data-testid='unified-global-product-price']",
            "[data-testid='ugpp-main-price']",
            "[data-testid='price-wrap']",
            "div[data-automation-id='product-price'] span.w_iUH7",
            "div[data-automation-id='product-price']",
            ".price-characteristic"
        ]
        strike_sels = [
            "span[data-automation-id='was-price']",
            ".was-price",
            "span.strike"
        ]

        if not price:
            price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
                soup=soup,
                custom_price_selectors=price_sels,
                custom_strike_selectors=strike_sels,
                currency="USD",
                domain="walmart.com"
            )
        else:
            strike_el = soup.select_one("span[data-automation-id='was-price'], .was-price, span.strike")
            original_price = parse_numeric_price(strike_el.get_text(strip=True)) if strike_el else None

        if not price or price <= 0:
            return None

        img_el = soup.select_one("img[data-testid='hero-image']") or \
                 soup.select_one("img[data-testid='productTileImage']") or \
                 soup.select_one("img.w-100") or \
                 soup.select_one("img")
        image_url = extract_image_url(img_el, url)

        # Stock Status Detection
        in_stock = True
        page_text = soup.get_text(separator=" ").lower()
        if any(k in page_text for k in ["out of stock", "sold out", "currently unavailable", "get in-stock alert", "options from $", "available from other sellers"]):
            in_stock = False
        if soup.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
            in_stock = False

        if not original_price:
            original_price = price

        price, original_price = UniversalPriceSanitizer.validate_price_mrp_pair(price, original_price)

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="USD",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="walmart.com",
            resolution_layer="layer2_walmart_dom"
        )

