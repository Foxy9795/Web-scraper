from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld


class RelianceDigitalParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) in ["reliancedigital.in", "reliancedigital.com"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "INR"
            data.store_domain = "reliancedigital.in"
            data.resolution_layer = "layer2_reliancedigital_jsonld"
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one(".pdp__mrp, .mrp, span.pdp__mrp, span.mrp")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("h1", class_="pdp__title") or soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_el = soup.select_one(".pdp__offerPrice, .pdp__priceSection__priceListText span:not(.strike), .TextWeb__Text-sc-1cyx778-0, .price")
        price = parse_numeric_price(price_el.get_text()) if price_el else None
        if not price:
            return None

        strike_el = soup.select_one(".pdp__mrp, .mrp, .strike, span.strike, .pdp__priceSection__priceListText span.strike")
        original_price = parse_numeric_price(strike_el.get_text()) if strike_el else None

        img_el = soup.select_one(".pdp__mainImg img") or soup.select_one("img.img-responsive")
        image_url = img_el.get("src") if img_el else None

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="INR",
            in_stock=True,
            image_url=image_url,
            url=url,
            store_domain="reliancedigital.in",
            resolution_layer="layer2_reliancedigital_dom"
        )
