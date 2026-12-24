"""
Per-domain product-page price selectors for stores whose pages carry the price only in their own markup (no priced JSON-LD, no microdata).

A table entry names the CSS selector of the buy box's price (and optionally its struck-through list price) as seen in a saved, browser-rendered page of
that store. Parsing is the shared BaseStoreParser pipeline (JSON-LD, meta, embedded state first); the table only supplies the CSS step, so a page whose
structured data does state a price is still read from that. The selector is never applied to a related-products block: the first match must sit outside
a carousel/recommendation container (price_sanitizer.RELATED_CONTAINER_KEYWORDS).
"""
import re
from typing import Dict, Optional, Tuple, Type

from bs4 import BeautifulSoup

from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.price_sanitizer import RELATED_CONTAINER_KEYWORDS

# domain -> (price selector, list-price selector or None, ISO currency or None to keep the domain-inferred one)
SELECTOR_TABLE: Dict[str, Tuple[str, Optional[str], Optional[str]]] = {
    "lazada.com.ph": (".pdp-v2-product-price-content-salePrice-amount", ".pdp-v2-product-price-content-originalPrice-amount", "PHP"),
    "oliveyoung.co.kr": ("[data-qa-name='text-product-discount-price']", "[data-qa-name='text-product-original-price']", "KRW"),
    "patagonia.com": (".product-price .price-value, .pdp-price span, span.price", None, "USD"),
    "coolblue.nl": (".sales-price__current", ".sales-price__former", "EUR"),
    "coolblue.be": (".sales-price__current", ".sales-price__former", "EUR"),
    "darty.com": (".price-final, .product_price, span.price, span.product-price", None, "EUR"),
    "fnac.com": (".userPrice, .f-priceBox__price, .price-main", None, "EUR"),
    "pichau.com.br": (".price-template span, .product-price, div.price", None, "BRL"),
    "hornbach.de": (".article-details__price, span[data-testid='price']", None, "EUR"),
    "bstn.com": (".price-box .price, [data-price-type='finalPrice']", None, "EUR"),
    "digitec.ch": ("[data-testid='product-price'] span, .productPrice, [data-test='product-price']", None, "CHF"),
    "galaxus.ch": ("[data-testid='product-price'] span, .productPrice, [data-test='product-price']", None, "CHF"),
    "spar.at": (".product-price__price, .price-display, .price", None, "EUR"),
    "pingodoce.pt": (".product-price, .price-final, span.price", None, "EUR"),
    "wells.pt": (".product-price .price, .sales span, span.price", None, "EUR"),
    "decathlon.es": (".prc__active-price, .current-price, span.price", None, "EUR"),
    "druni.es": (".product-price, span.price, .current-price", None, "EUR"),
    "indianshelf.in": (".product-price, span.float-start.h5, .price-display", None, "INR"),
    "coop.no": (".product-price, .item-price, span.price", None, "NOK"),
}


class SelectorTableParser(BaseStoreParser):
    price_selector = ""
    original_selector: Optional[str] = None
    currency: Optional[str] = None

    @staticmethod
    def _in_related_block(node) -> bool:
        """Whole-token match of the shared related-container keywords on the node's ancestors ('sims' must not fire on a hashed CSS-module class like 'page_right-section__simsA')."""
        for el in [node, *node.parents]:
            attrs = el.attrs if getattr(el, "attrs", None) else {}
            cls = attrs.get("class", [])
            raw = " ".join([" ".join(cls) if isinstance(cls, list) else str(cls), str(attrs.get("id", "")), str(attrs.get("data-testid", ""))]).lower()
            padded = "-" + re.sub(r"[\s_]+", "-", raw) + "-"
            if el.name not in ("html", "body", "main", "[document]") and raw.strip() and any(f"-{kw.strip('-_').replace('_', '-')}-" in padded for kw in RELATED_CONTAINER_KEYWORDS):
                return True
        return False

    def _first_outside_related(self, soup: BeautifulSoup, selector: str):
        for node in soup.select(selector):
            # a 'from' price ("17,000원 ~": the cheapest of several options) is not the price of the product on the page
            if not self._in_related_block(node) and "~" not in node.get_text():
                return node
        return None

    def _parse_css_fallback(self, soup: BeautifulSoup, data: ScrapedData):
        if not data.title:
            h1 = soup.find("h1")
            if h1:
                data.title = h1.get_text(strip=True)
        if not data.price:
            node = self._first_outside_related(soup, self.price_selector)
            price = parse_numeric_price(node.get_text(" ", strip=True)) if node else None
            if price and price > 0:
                data.price = price
                if self.currency:
                    data.currency = self.currency
                if self.original_selector:
                    old = self._first_outside_related(soup, self.original_selector)
                    original = parse_numeric_price(old.get_text(" ", strip=True)) if old else None
                    if original and original > price:
                        data.original_price = original
                data.winning_selector = f"css:{self.price_selector}"


def _build(domain: str, price: str, original: Optional[str], currency: Optional[str]) -> Type[SelectorTableParser]:
    return type(f"SelectorTable_{domain.replace('.', '_')}", (SelectorTableParser,), {"price_selector": price, "original_selector": original, "currency": currency})


SELECTOR_TABLE_PARSERS: Dict[str, Type[BaseStoreParser]] = {d: _build(d, *spec) for d, spec in SELECTOR_TABLE.items()}
