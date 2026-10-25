from typing import Optional
from bs4 import BeautifulSoup
from app.scraper.base_parser import StoreParser, ScrapedData, parse_numeric_price, extract_domain
from app.scraper.jsonld_extractor import extract_schema_jsonld


class EbayParser(StoreParser):
    def matches_domain(self, domain_or_url: str) -> bool:
        return extract_domain(domain_or_url) in ["ebay.com", "ebay.co.uk", "ebay.de"]

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        data = extract_schema_jsonld(html, url)
        if data and data.price > 0:
            data.store_domain = "ebay.com"
            data.resolution_layer = "layer2_ebay_jsonld"
            return data

        soup = BeautifulSoup(html, "lxml")
        title_el = soup.find("h1", class_="x-item-title__mainTitle") or \
                   soup.select_one("div.s-item__title") or \
                   soup.select_one("span.s-item__title") or \
                   soup.select_one("h3.s-item__title") or \
                   soup.find("h1")
        if not title_el:
            return None
        title = title_el.get_text(strip=True).replace("Shop on eBay", "").replace("New Listing", "").strip()
        if not title or title.lower() == "ebay":
            # Try finding non-generic search card
            for s_el in soup.select("div.s-item__title, span.s-item__title"):
                t = s_el.get_text(strip=True).replace("Shop on eBay", "").replace("New Listing", "").strip()
                if t and t.lower() != "ebay" and len(t) > 5:
                    title = t
                    break

        price_el = soup.select_one(".x-price-primary span") or \
                   soup.select_one("span.s-item__price") or \
                   soup.select_one("span.x-bin-price__content") or \
                   soup.select_one("[itemprop='price']")
        price = parse_numeric_price(price_el.get_text()) if price_el else None
        if not price:
            return None

        img_el = soup.select_one("img.ux-image-magnify__image--original") or \
                 soup.select_one(".s-item__image-img") or \
                 soup.select_one(".ux-image-image-container img")
        image_url = img_el.get("src") if img_el else None

        return ScrapedData(
            title=title,
            price=price,
            currency="USD",
            in_stock=True,
            image_url=image_url,
            url=url,
            store_domain="ebay.com",
            resolution_layer="layer2_ebay_dom"
        )

