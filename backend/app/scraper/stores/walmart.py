import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price, extract_image_url
import logging
logger = logging.getLogger(__name__)


class WalmartParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Walmart (walmart.com).
    Extracts authentic title, live price, original MRP, high-res images, and stock availability.
    """

    def __init__(self):
        super().__init__(domain="walmart.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        # 1. Prioritize authentic Next.js __NEXT_DATA__ payload for this PDP
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        if m:
            try:
                state = json.loads(m.group(1))
                page_props = state.get("props", {}).get("pageProps", {})
                init_data = page_props.get("initialData", {}).get("data", {})
                props = init_data.get("product", {}) or init_data.get("selectedProduct", {})
                
                if props:
                    cand_name = props.get("name")
                    slug_match = re.search(r"/ip/([^/?#]+)/", data.url or "")
                    if slug_match and cand_name:
                        slug_raw = slug_match.group(1).replace("-", " ")
                        if not slug_raw.isdigit() and len(slug_raw) > 6 and slug_raw.lower() not in ["ip", "product"]:
                            from app.scraper.dedup import calculate_token_similarity
                            if calculate_token_similarity(slug_raw, cand_name) < 0.20:
                                return
                    if not data.title:
                        data.title = cand_name
                    price_info = props.get("priceInfo", {})
                    p = parse_numeric_price(price_info.get("currentPrice", {}).get("price"))
                    if p:
                        data.price = p
                    was_price = price_info.get("wasPrice", {}).get("price") or price_info.get("listPrice", {}).get("price")
                    orig = parse_numeric_price(was_price)
                    if orig:
                        data.original_price = orig
                    avail = str(props.get("availabilityStatus", "")).upper()
                    if avail in ["OUT_OF_STOCK", "OUTOFSTOCK"] or props.get("isOrderable") is False:
                        data.in_stock = False
                    images = props.get("imageInfo", {}).get("allImages", [])
                    if images and isinstance(images, list):
                        for im in images:
                            if isinstance(im, dict) and "url" in im:
                                data.image_candidates.append(im["url"])
                        if data.image_candidates and not data.image_url:
                            data.image_url = data.image_candidates[0]
                    if data.price:
                        return
            except Exception:
                logger.debug("walmart._parse_embedded_js: ignored error", exc_info=True)

        super()._parse_embedded_js(html, data)

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        # 1. Title Extraction
        if not data.title:
            title_el = soup.select_one("h1#main-title, h1[itemprop='name'], span[data-automation-id='product-title'], h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if data.title:
            t_lower = data.title.lower()
            if any(bad in t_lower for bad in ["couldn't find this page", "couldn’t find this page", "page not found", "robot or human", "access denied", "blocked"]):
                data.title = None
                data.price = None
                data.original_price = None
                return

            slug_match = re.search(r"/ip/([^/?#]+)/", data.url or "")
            if slug_match and data.title:
                slug_raw = slug_match.group(1).replace("-", " ")
                if not slug_raw.isdigit() and len(slug_raw) > 6 and slug_raw.lower() not in ["ip", "product"]:
                    from app.scraper.dedup import calculate_token_similarity
                    if calculate_token_similarity(slug_raw, data.title) < 0.20:
                        data.title = None
                        data.price = None
                        data.original_price = None
                        return

        # 2. Price Extraction

        if not data.price:
            # Check itemprop="price" content attribute first (cleanest)
            itemprop_el = soup.select_one("[itemprop='price'], span[itemprop='price']")
            if itemprop_el:
                content_val = itemprop_el.get("content")
                if content_val:
                    p = parse_numeric_price(content_val)
                    if p and p > 0:
                        data.price = p
                if not data.price:
                    raw_text = itemprop_el.get_text(strip=True)
                    m = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_text)
                    if m:
                        data.price = float(m.group(1).replace(",", ""))

            # Fallback to product-price automation ID or unified global price
            if not data.price:
                price_el = soup.select_one("div[data-testid='unified-global-product-price'], [data-testid='ugpp-main-price'], [data-testid='price-wrap'], div[data-automation-id='product-price'] span.w_iUH7, div[data-automation-id='product-price']")
                if price_el:
                    raw_p = price_el.get_text(strip=True)
                    m = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_p)
                    if m:
                        data.price = float(m.group(1).replace(",", ""))
                    else:
                        p = parse_numeric_price(raw_p)
                        if p and p > 0:
                            data.price = p

        # 3. Original Price (MRP / Was Price)
        if not data.original_price:
            was_el = soup.select_one("span[data-automation-id='was-price'], div[data-automation-id='was-price'], span.strike, [data-testid='was-price']")
            if was_el:
                raw_was = was_el.get_text(strip=True)
                m_was = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", raw_was)
                if m_was:
                    orig_val = float(m_was.group(1).replace(",", ""))
                    if data.price and orig_val > data.price:
                        data.original_price = orig_val

        # 4. Hero Image
        if not data.image_url:
            img_el = soup.select_one("img[data-testid='hero-image'], img[data-testid='productTileImage'], img.w-100")
            if img_el:
                data.image_url = extract_image_url(img_el, data.url or "")
                if data.image_url:
                    data.image_candidates.append(data.image_url)

        # 5. Stock status
        full_text = soup.get_text(separator=" ").lower()
        if any(k in full_text for k in ["out of stock", "sold out", "get in-stock alert", "currently unavailable", "options from $", "available from other sellers"]):
            data.in_stock = False
        if soup.select_one("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock"):
            data.in_stock = False

        if not data.original_price and data.price:
            data.original_price = data.price
