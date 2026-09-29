from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer


class BHPhotoParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) in ["bhphotovideo.com", "bhphoto.com"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "USD"
            data.store_domain = "bhphotovideo.com"
            data.resolution_layer = "layer2_bhphoto_jsonld"
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one("[data-selenium='regularPrice'], [data-selenium='strikeThroughPrice'], .strikeThrough_1XG4t, .strike")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("h1", attrs={"data-selenium": "productTitle"}) or \
                   soup.select_one("[data-selenium='miniProductPageName']") or \
                   soup.select_one("[data-selenium='miniProductPageTitleLink']") or \
                   soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_sels = [
            "[data-selenium='pricingPrice']",
            "[data-selenium='uppedDecimalPriceString']",
            "[data-selenium='price']",
            ".price_1DPoS",
            ".price_1Cpn_",
            "[itemprop='price']"
        ]
        strike_sels = [
            "[data-selenium='regularPrice']",
            "[data-selenium='strikeThroughPrice']",
            ".strikeThrough_1XG4t",
            ".strike",
            ".strikethrough"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="USD",
            domain="bhphotovideo.com"
        )
        if not price or price <= 0:
            return None

        img_el = soup.select_one("img[data-selenium='inlineMediaMainImage']") or \
                 soup.select_one("img[data-selenium='miniProductPageImg']") or \
                 soup.select_one("img.main-image")
        image_url = img_el.get("src") if img_el else None

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="USD",
            in_stock=True,
            image_url=image_url,
            url=url,
            store_domain="bhphotovideo.com",
            resolution_layer="layer2_bhphoto_dom"
        )

