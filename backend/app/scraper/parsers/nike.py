from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain, extract_image_url
from app.scraper.jsonld_extractor import extract_schema_jsonld


class NikeParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) in ["nike.com", "nike.in"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.store_domain = extract_domain(url)
            data.resolution_layer = "layer2_nike_jsonld"
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one("span[data-test='product-price-strikethrough'], span.strikethrough, span.is--original-price, div[data-test='product-price']")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find(id="pdp_product_title") or soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True)

        # In Nike DOM: product-price-reduced is the current discounted price
        reduced_el = soup.select_one("[data-test='product-price-reduced'], span.is--current-price")
        standard_el = soup.select_one("[data-test='product-price'], .product-price, .css-b9fpep")
        strike_el = soup.select_one("[data-test='product-price-strikethrough'], span.strikethrough, span.is--original-price")

        if reduced_el:
            price = parse_numeric_price(reduced_el.get_text())
            original_price = parse_numeric_price(standard_el.get_text()) if standard_el else None
        else:
            price = parse_numeric_price(standard_el.get_text()) if standard_el else None
            original_price = parse_numeric_price(strike_el.get_text()) if strike_el else None

        if not price:
            return None

        img_el = soup.select_one("img[data-sub-type='image']") or soup.select_one("img.css-vi5580")
        image_url = extract_image_url(img_el, url)

        domain = extract_domain(url)
        currency = "INR" if "nike.in" in domain or "/in/" in url else "USD"

        # Stock status
        btn_el = soup.select_one("button[aria-label='Add to Bag'], button[data-test='add-to-cart-btn']")
        in_stock = True
        if btn_el and ("sold out" in btn_el.get_text().lower() or btn_el.has_attr("disabled")):
            in_stock = False
        elif soup.select_one("div[data-test='out-of-stock'], div.sold-out-badge"):
            in_stock = False

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency=currency,
            in_stock=in_stock,
            image_url=image_url,
            url=url,
            store_domain=domain,
            resolution_layer="layer2_nike_dom"
        )
