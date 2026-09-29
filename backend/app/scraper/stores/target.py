import re
from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.services.image_resolver import upgrade_cdn_image_url


class TargetStoreParser(BaseStoreParser):
    """
    Dedicated selector and Redsky data parser for Target (target.com).
    """

    def __init__(self):
        super().__init__(domain="target.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        page_text = soup.get_text(separator=" ", strip=True).lower()

        # 1. Stock Status
        out_of_stock_el = soup.select_one(
            "[data-test='outOfStockLabel'], .styles__SoldOutText, [data-test='soldOutPill']"
        )
        if out_of_stock_el or any(k in page_text for k in ["out of stock", "currently out of stock", "temporarily out of stock", "sold out"]):
            data.in_stock = False
        else:
            data.in_stock = True

        # 2. Title
        if not data.title:
            title_el = soup.select_one("h1[data-test='product-title'], h1#pdp-product-title-id")
            if title_el:
                data.title = title_el.get_text(strip=True)

        # 3. Price
        if not data.price:
            price_el = soup.select_one("span[data-test='product-price'], div[data-test='product-price'] span, span[data-test='current-price'] span, span[data-test='current-price'], [data-test='product-price'], div[data-test='@web/Price/PriceFull'] span")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        # 4. Original / Was Price
        if not data.original_price:
            strike_el = soup.select_one("span[data-test='regular-price'], span[data-test='comparison-price'], [data-test='regular-price'], [data-test='was-price'], div[data-test='@web/Price/PriceFull'] span[data-test='comparison-price']")
            if strike_el:
                orig = parse_numeric_price(strike_el.get_text(strip=True))
                if orig and (not data.price or orig > data.price):
                    data.original_price = orig

        # 5. Product Image
        if not data.image_url:
            img_el = soup.select_one("div[data-test='product-image-carousel'] img, img[data-test='base-image-renderer'], img[data-test='product-image']")
            if img_el:
                raw_src = img_el.get("src") or img_el.get("data-src")
                if raw_src:
                    data.image_url = upgrade_cdn_image_url(raw_src)
                    data.image_candidates.append(data.image_url)


# Alias for backward compatibility
TargetParser = TargetStoreParser

