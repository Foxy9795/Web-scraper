import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain, extract_image_url
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer


class BestBuyParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "bestbuy.com"

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "USD"
            data.store_domain = "bestbuy.com"
            data.resolution_layer = "layer2_bestbuy_jsonld"
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one(".pricing-price__regular-price, .priceView-regular-price, div[data-testid='regular-price'], .priceView-was-price")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            if data.price and data.original_price:
                data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("h1", class_=re.compile(r"heading|product-title")) or \
                   soup.select_one("h4.sku-title a") or \
                   soup.select_one("div.sku-title a") or \
                   soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_sels = [
            ".priceView-hero-price span",
            ".priceView-customer-price span",
            "div[data-testid='customer-price'] span",
            ".priceView-hero-price",
            "div[data-testid='customer-price']"
        ]
        strike_sels = [
            ".pricing-price__regular-price",
            ".priceView-regular-price",
            "div[data-testid='regular-price']"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="USD",
            domain="bestbuy.com"
        )
        if not price or price <= 0:
            return None

        img_el = soup.select_one("img.primary-image") or soup.select_one("img.product-image")
        image_url = extract_image_url(img_el, url)

        # Stock Status Detection
        in_stock = True
        page_text = soup.get_text().lower()
        btn_el = soup.select_one(".add-to-cart-button, button.btn-disabled")
        if btn_el and ("sold out" in btn_el.get_text().lower() or "unavailable" in btn_el.get_text().lower()):
            in_stock = False
        elif any(k in page_text for k in ["sold out", "currently unavailable", "check stores"]):
            in_stock = False

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="USD",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="bestbuy.com",
            resolution_layer="layer2_bestbuy_dom"
        )
