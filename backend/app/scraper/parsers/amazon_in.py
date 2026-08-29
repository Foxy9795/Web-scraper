import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer


class AmazonINParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        d = extract_domain(domain_or_url)
        return d in ["amazon.in"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "INR"
            data.store_domain = "amazon.in"
            data.resolution_layer = "layer2_amazon_in_jsonld"
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find(id="productTitle") or soup.find("h1", id="title")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        price_sels = [
            ".apexPriceToPay .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
            "#corePrice_feature_div .a-price .a-offscreen",
            "#priceblock_ourprice",
            "#priceblock_dealprice",
            "#apex_desktop .a-price .a-offscreen"
        ]
        strike_sels = [
            ".a-price.a-text-price .a-offscreen",
            ".basisPrice .a-offscreen",
            "#priceblock_saleprice"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="INR",
            domain="amazon.in"
        )
        if not price or price <= 0:
            return None

        img_el = soup.find(id="landingImage")
        image_url = None
        if img_el:
            image_url = img_el.get("src") or img_el.get("data-old-hires")
            if image_url:
                image_url = re.sub(r"\._[A-Za-z0-9_,]+_\.", ".", image_url)

        # Stock Status Detection
        in_stock = True
        avail_el = soup.select_one("#availability span, #availability")
        if avail_el:
            avail_text = avail_el.get_text(strip=True).lower()
            if any(k in avail_text for k in ["currently unavailable", "out of stock", "temporarily out of stock", "available from these sellers"]):
                in_stock = False
        elif soup.select_one("#outOfStock"):
            in_stock = False

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="INR",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="amazon.in",
            resolution_layer="layer2_amazon_in_dom"
        )
