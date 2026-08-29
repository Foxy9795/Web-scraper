import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer


class AmazonUSParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        d = extract_domain(domain_or_url)
        return d in ["amazon.com", "amzn.to"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        # 1. Try JSON-LD first
        data = extract_schema_jsonld(html, url)
        if data and data.price > 0:
            data.currency = "USD"
            data.store_domain = "amazon.com"
            data.resolution_layer = "layer2_amazon_us_jsonld"
            return data

        # 2. DOM Parsing
        soup = BeautifulSoup(html, "html.parser")
        
        # Title
        title_el = soup.find(id="productTitle") or soup.find("h1", id="title")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        # Price & List Price (scoped strictly to buybox, avoiding carousels/accessories)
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
            "#priceblock_saleprice",
            "#regularprice_savings"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="USD",
            domain="amazon.com"
        )

        if not price or price <= 0:
            return None

        # Image
        image_url: Optional[str] = None
        img_el = soup.find(id="landingImage") or soup.find(id="imgBlkFront")
        if img_el:
            image_url = img_el.get("src") or img_el.get("data-old-hires")
            if image_url:
                # Strip dimension modifiers like ._AC_UL320_.
                image_url = re.sub(r"\._[A-Za-z0-9_,]+_\.", ".", image_url)

        # Ratings
        rating: Optional[float] = None
        review_count: Optional[int] = None
        rating_el = soup.select_one("#acrPopover") or soup.select_one("span.a-icon-alt")
        if rating_el:
            r_match = re.search(r"(\d+(?:\.\d+)?)", rating_el.get_text())
            if r_match:
                try:
                    rating = float(r_match.group(1))
                except ValueError:
                    pass

        rev_el = soup.find(id="acrCustomerReviewText")
        if rev_el:
            rev_count_val = parse_numeric_price(rev_el.get_text())
            if rev_count_val:
                review_count = int(rev_count_val)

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
            currency="USD",
            in_stock=in_stock,
            rating=rating,
            review_count=review_count,
            image_url=image_url,
            url=url,
            store_domain="amazon.com",
            resolution_layer="layer2_amazon_us_dom"
        )
