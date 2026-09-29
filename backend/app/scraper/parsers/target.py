import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.services.image_resolver import upgrade_cdn_image_url


class TargetParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "target.com"

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "USD"
            data.store_domain = "target.com"
            data.resolution_layer = "layer2_target_jsonld"
            if data.image_url:
                data.image_url = upgrade_cdn_image_url(data.image_url)
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one("span[data-test='regular-price'], span[data-test='comparison-price'], [data-test='regular-price'], [data-test='was-price']")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            if data.price and data.original_price:
                data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = (
            soup.find("h1", attrs={"data-test": "product-title"})
            or soup.select_one("a[data-test='product-title']")
            or soup.select_one("[data-test='product-details'] h2")
            or soup.find("h1")
        )
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_sels = [
            "span[data-test='product-price']",
            "span[data-test='current-price'] span",
            "span[data-test='current-price']",
            ".styles__CurrentPriceFontSize",
            "[data-test='product-price']"
        ]
        strike_sels = [
            "span[data-test='regular-price']",
            "span[data-test='comparison-price']"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="USD",
            domain="target.com"
        )
        if not price or price <= 0:
            return None

        # Image Extraction with CDN upgrade
        img_el = soup.select_one("img[data-test='product-image'], picture img, img[data-test='base-image-renderer']")
        image_url = None
        if img_el:
            raw_src = img_el.get("src") or img_el.get("data-src")
            if raw_src:
                image_url = upgrade_cdn_image_url(raw_src)

        # Robust Stock Detection
        page_text = soup.get_text(separator=" ", strip=True).lower()
        out_of_stock_el = soup.select_one(
            "[data-test='outOfStockLabel'], .styles__SoldOutText, [data-test='soldOutPill'], .styles__OutOfStock"
        )
        has_out_of_stock_text = any(
            phrase in page_text
            for phrase in [
                "out of stock",
                "currently out of stock",
                "temporarily out of stock",
                "sold out",
                "not available for shipping"
            ]
        )
        in_stock = not bool(out_of_stock_el or has_out_of_stock_text)

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="USD",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="target.com",
            resolution_layer="layer2_target_dom"
        )

