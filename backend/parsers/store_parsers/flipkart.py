import re
from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.price_sanitizer import UniversalPriceSanitizer


class FlipkartParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) == "flipkart.com"

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price and data.price > 0:
            data.currency = "INR"
            data.store_domain = "flipkart.com"
            data.resolution_layer = "layer2_flipkart_jsonld"
            if not data.original_price:
                soup_pre = BeautifulSoup(html, "html.parser")
                strike_el = soup_pre.select_one("div.yRaY8j.A68qe2, div.yRaY8j, div._3I9_wc._2p6lqe, div._3I9_wc")
                if strike_el:
                    data.original_price = parse_numeric_price(strike_el.get_text(strip=True))
            if data.price and data.original_price:
                data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)
            return data

        soup = BeautifulSoup(html, "html.parser")
        title_el = (
            soup.find("span", class_="VU-ZEz")
            or soup.find("h1", class_="VU-ZEz")
            or soup.find("span", class_="B_NuCI")
            or soup.find("h1", class_="_6EBuv-")
            or soup.find("h1")
        )
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            og_t = soup.select_one("meta[property='og:title']")
            if og_t and og_t.get("content"):
                title = re.sub(r"\s*\|\s*Flipkart.*$", "", og_t.get("content").strip(), flags=re.IGNORECASE)

        if not title:
            return None

        # 1. Price & Original Price
        price_sels = [
            "div.Nx9bqj.CxhGGd",
            "div.Nx9bqj",
            "div._30jeq3._16Jk6d",
            "div._30jeq3"
        ]
        strike_sels = [
            "div.yRaY8j.A68qe2",
            "div.yRaY8j",
            "div._3I9_wc._2p6lqe",
            "div._3I9_wc"
        ]

        price, original_price = UniversalPriceSanitizer.extract_buybox_prices(
            soup=soup,
            custom_price_selectors=price_sels,
            custom_strike_selectors=strike_sels,
            currency="INR",
            domain="flipkart.com"
        )
        if not price or price <= 0:
            meta_p = soup.select_one("meta[itemprop='price'], meta[property='product:price:amount']")
            if meta_p and meta_p.get("content"):
                price = UniversalPriceSanitizer.parse_numeric_price(meta_p.get("content"), currency="INR", domain="flipkart.com")

        if not price or price <= 0:
            return None

        # 3. Product Image
        img_el = (
            soup.find("img", class_="DByuf4 IZexXJ")
            or soup.find("img", class_="_396cs4 _2amPTt")
            or soup.find("img", class_="_396cs4")
            or soup.select_one("img[src*='rukminim']")
            or soup.select_one("meta[property='og:image']")
        )
        image_url = None
        if img_el:
            raw_src = img_el.get("src") or img_el.get("content")
            if raw_src:
                from app.services.image_resolver import upgrade_cdn_image_url
                image_url = upgrade_cdn_image_url(raw_src)

        # 4. Stock Detection
        stock_text = soup.get_text()
        out_of_stock = any(k in stock_text for k in ["Currently Out of Stock", "Sold Out", "Temporarily Unavailable"])

        return ScrapedData(
            title=title,
            price=price,
            original_price=original_price,
            currency="INR",
            in_stock=not out_of_stock,
            image_url=image_url,
            url=url,
            store_domain="flipkart.com",
            resolution_layer="layer2_flipkart_dom"
        )

