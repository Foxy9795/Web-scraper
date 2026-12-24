"""Alternate Germany & Europe direct product-page parser (alternate.de, .at, .nl, .be)."""
import re
from typing import Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.stock_signals import page_says_unavailable

DOMAINS = ("alternate.de", "alternate.at", "alternate.nl", "alternate.be")


class Parser(BaseStoreParser):
    def __init__(self):
        super().__init__(domain="alternate.de")

    def parse(self, html: str, url: str) -> Optional[ScrapedData]:
        path = (urlparse(url or "").path or "").lower()
        # Only parse direct product pages; category/model pages (/Apple/iPhone-17-Pro) are rejected by trust.py.
        if "/product/" not in path and "/html/product/" not in path:
            return None

        soup = BeautifulSoup(html or "", "lxml")
        if soup.select("a.card.productBox, div.listing"):
            return None

        data = super().parse(html, url) or ScrapedData(url=url, store_domain="alternate.de", currency="EUR")
        data.currency = data.currency or "EUR"

        if not data.title:
            title_el = soup.select_one("h1, .product-title, [data-testid*='title']")
            if title_el:
                data.title = title_el.get_text(" ", strip=True)
            elif soup.title:
                data.title = re.sub(r"\s*\|\s*ALTERNATE.*$", "", soup.title.get_text(" ", strip=True)).strip()

        if page_says_unavailable(soup, ("derzeit nicht verfügbar", "ausverkauft", "nicht lieferbar", "tijdelijk niet op voorraad")):
            data.in_stock = False
            data.in_stock_known = True

        if not data.price:
            for el in soup.select(".product-price, .price, [data-testid*='price'], .price-current, span[itemprop='price']"):
                if UniversalPriceSanitizer.is_disqualified_node(el) or UniversalPriceSanitizer.is_strikethrough_node(el):
                    continue
                p = parse_numeric_price(UniversalPriceSanitizer.extract_element_price_text(el), "EUR")
                if p and p > 0:
                    data.price = p
                    data.winning_selector = "alternate:price"
                    data.price_source = "PAGE_DOM"
                    break

        if not data.original_price:
            old_p = soup.select_one(".old-price, .price-old, del, strike")
            if old_p and not UniversalPriceSanitizer.is_disqualified_node(old_p):
                orig = parse_numeric_price(UniversalPriceSanitizer.extract_element_price_text(old_p), "EUR")
                if orig and data.price and orig > data.price:
                    data.original_price = orig

        data.price, data.original_price = UniversalPriceSanitizer.validate_price_mrp_pair(data.price, data.original_price)
        if data.price or (data.title and data.in_stock is False):
            return data
        return None
