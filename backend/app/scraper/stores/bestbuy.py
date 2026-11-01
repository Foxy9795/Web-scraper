from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price, extract_image_url


class BestBuyParser(BaseStoreParser):
    """
    Dedicated selector parser for Best Buy (bestbuy.com).
    """

    def __init__(self):
        super().__init__(domain="bestbuy.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one(".sku-title h1, h1.heading-5, h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one(".priceView-hero-price.priceView-customer-price span[aria-hidden='true'], .priceView-customer-price span")
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.image_url:
            img_el = soup.select_one("img.primary-image, img[data-track='Product-Image']")
            if img_el:
                data.image_url = extract_image_url(img_el, data.url or "")
                if data.image_url:
                    data.image_candidates.append(data.image_url)
