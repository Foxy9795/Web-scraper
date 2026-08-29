import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld


class CostcoParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "costco.com"

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price > 0:
            data.currency = "USD"
            data.store_domain = "costco.com"
            data.resolution_layer = "layer2_costco_jsonld"
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("h1", attrs={"automation-id": "productName"}) or soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_el = soup.select_one("div.price") or \
                   soup.select_one(".your-price span") or \
                   soup.select_one("[automation-id='itemPriceOutput']")
        price = parse_numeric_price(price_el.get_text()) if price_el else None
        if not price:
            return None

        img_el = soup.select_one("img#initialPlatformConfig") or soup.select_one("img.img-responsive")
        image_url = img_el.get("src") if img_el else None

        return ScrapedData(
            title=title,
            price=price,
            currency="USD",
            in_stock=True,
            image_url=image_url,
            url=url,
            store_domain="costco.com",
            resolution_layer="layer2_costco_dom"
        )
