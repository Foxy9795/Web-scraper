import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld


class WalmartParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "walmart.com"

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price > 0:
            data.currency = "USD"
            data.store_domain = "walmart.com"
            data.resolution_layer = "layer2_walmart_jsonld"
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("h1", id="main-title") or \
                   soup.select_one("h1[itemprop='name']") or \
                   soup.select_one("span[data-automation-id='product-title']") or \
                   soup.select_one("a span.w_iUH7") or \
                   soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)
        title = re.sub(r"^In\s+\d+\+?\s+people's\s+carts\s+", "", title, flags=re.I).strip()

        price: Optional[float] = None
        price_el = soup.select_one("span[itemprop='price']") or \
                   soup.select_one("div[data-automation-id='product-price'] span.w_iUH7") or \
                   soup.select_one("div[data-automation-id='product-price']") or \
                   soup.select_one("span.ld_Ec") or \
                   soup.select_one(".price-characteristic")
        if price_el:
            price = parse_numeric_price(price_el.get_text())

        if not price:
            # Check card regex fallback
            decimal_prices = re.findall(r"\$\s*([\d,]+\.\d{2})", html)
            if decimal_prices:
                price = float(decimal_prices[0].replace(",", ""))

        if not price:
            return None

        strike_el = soup.select_one("span[data-automation-id='was-price']") or soup.select_one(".was-price")
        original_price = parse_numeric_price(strike_el.get_text()) if strike_el else None

        img_el = soup.select_one("img[data-testid='hero-image']") or \
                 soup.select_one("img[data-testid='productTileImage']") or \
                 soup.select_one("img.w-100") or \
                 soup.select_one("img")
        image_url = img_el.get("src") if img_el else None

        # Stock Status Detection
        in_stock = True
        page_text = soup.get_text().lower()
        if any(k in page_text for k in ["out of stock", "sold out", "currently unavailable", "get in-stock alert"]):
            in_stock = False

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="USD",
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain="walmart.com",
            resolution_layer="layer2_walmart_dom"
        )

