from bs4 import BeautifulSoup
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price


class NikeParser(BaseStoreParser):
    """
    Dedicated selector parser for Nike (nike.com).
    """

    def __init__(self):
        super().__init__(domain="nike.com")

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            title_el = soup.select_one("h1#pdp_product_title, h1[data-test='product-title'], h1")
            if title_el:
                data.title = title_el.get_text(strip=True)

        if not data.price:
            price_el = soup.select_one(
                "div[data-test='product-price-reduced'], "
                "div[data-test='product-price'], "
                "div.product-price, "
                "span.is--current-price"
            )
            if price_el:
                p = parse_numeric_price(price_el.get_text(strip=True))
                if p:
                    data.price = p

        if not data.original_price:
            orig_el = soup.select_one(
                "div[data-test='product-price']:not([data-test='product-price-reduced']), "
                "span[data-test='product-price-strikethrough'], "
                "span.strikethrough, "
                "div.product-price--strikethrough, "
                "span.is--original-price"
            )
            if orig_el:
                orig = parse_numeric_price(orig_el.get_text(strip=True))
                if orig and data.price and orig > data.price:
                    data.original_price = orig

        if not data.image_url:
            img_el = soup.select_one("img[data-test='product-image'], img.css-vi856f, img")
            if img_el:
                data.image_url = img_el.get("src")
                if data.image_url:
                    data.image_candidates.append(data.image_url)

        # Stock checking
        btn_el = soup.select_one("button[aria-label='Add to Bag'], button[data-test='add-to-cart-btn']")
        if btn_el and ("sold out" in btn_el.get_text(strip=True).lower() or btn_el.has_attr("disabled")):
            data.in_stock = False
        elif soup.select_one("div[data-test='out-of-stock'], div.sold-out-badge"):
            data.in_stock = False
