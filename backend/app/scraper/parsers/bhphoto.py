from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld


class BHPhotoParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) in ["bhphotovideo.com", "bhphoto.com"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price > 0:
            data.currency = "USD"
            data.store_domain = "bhphotovideo.com"
            data.resolution_layer = "layer2_bhphoto_jsonld"
            return data

        soup = BeautifulSoup(html, "lxml")
        title_el = soup.find("h1", attrs={"data-selenium": "productTitle"}) or \
                   soup.select_one("span[data-selenium='miniProductPageName']") or \
                   soup.select_one("a[data-selenium='miniProductPageTitleLink']") or \
                   soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_el = soup.select_one("span[data-selenium='pricingPrice']") or \
                   soup.select_one("span[data-selenium='uppedDecimalPriceString']") or \
                   soup.select_one("span[data-selenium='price']") or \
                   soup.select_one(".price_1DPoS") or \
                   soup.select_one(".price_1Cpn_") or \
                   soup.select_one("[itemprop='price']")
        price = parse_numeric_price(price_el.get_text()) if price_el else None
        if not price:
            return None

        img_el = soup.select_one("img[data-selenium='inlineMediaMainImage']") or \
                 soup.select_one("img[data-selenium='miniProductPageImg']") or \
                 soup.select_one("img.main-image")
        image_url = img_el.get("src") if img_el else None

        return ScrapedData(
            title=title,
            price=price,
            currency="USD",
            in_stock=True,
            image_url=image_url,
            url=url,
            store_domain="bhphotovideo.com",
            resolution_layer="layer2_bhphoto_dom"
        )

