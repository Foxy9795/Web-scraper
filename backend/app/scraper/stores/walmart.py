import json
import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class WalmartParser(BaseStoreParser):
    """
    Dedicated selector and state parser for Walmart (walmart.com).
    Extracts authentic title, live price, original MRP, high-res images, and stock availability.
    """

    def __init__(self):
        super().__init__(domain="walmart.com")

    def _parse_embedded_js(self, html: str, data: ScrapedData):
        super()._parse_embedded_js(html, data)
        
        # Check Next.js __NEXT_DATA__
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
        if m:
            try:
                state = json.loads(m.group(1))
                page_props = state.get("props", {}).get("pageProps", {})
                init_data = page_props.get("initialData", {}).get("data", {})
                props = init_data.get("product", {}) or init_data.get("selectedProduct", {})
                
                if props:
                    if not data.title:
                        data.title = props.get("name")
                    price_info = props.get("priceInfo", {}).get("currentPrice", {})
                    p = parse_numeric_price(price_info.get("price"))
                    if p and not data.price:
                        data.price = p
                    was_price = props.get("priceInfo", {}).get("wasPrice", {})
                    orig = parse_numeric_price(was_price.get("price"))
                    if orig and data.price and orig > data.price:
                        data.original_price = orig
                    images = props.get("imageInfo", {}).get("allImages", [])
                    if images and isinstance(images, list):
                        for im in images:
                            if isinstance(im, dict) and "url" in im:
                                data.image_candidates.append(im["url"])
                        if data.image_candidates and not data.image_url:
                            data.image_url = data.image_candidates[0]
            except Exception:
                pass

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        # 1. Title Extraction
        if not data.title:
            title_el = soup.select_one("h1#main-title, h1[itemprop='name'], span[data-automation-id='product-title'], h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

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

            # Fallback to product-price automation ID or ld_Ec class
            if not data.price:
                price_el = soup.select_one("span.ld_Ec, div[data-automation-id='product-price'] span.w_iUH7, div[data-automation-id='product-price']")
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
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)

        # 5. Stock status
        full_text = soup.get_text().lower()
        if "out of stock" in full_text or "sold out" in full_text or "get in-stock alert" in full_text or "currently unavailable" in full_text:
            data.in_stock = False
