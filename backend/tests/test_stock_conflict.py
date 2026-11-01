"""Structured data says OutOfStock but the visible page has a working buy button: neither is stated as fact, stock stays unknown (advisor + stock regression, 2026-11-01)."""
import json

from app.scraper.cascade import ScraperCascade
from app.scraper.stores import get_parser_for_url

URL = "https://shop.example.com/p/widget-pro-3000"


def _page(availability: str, extra_body: str) -> str:
    ld = {"@context": "https://schema.org", "@type": "Product", "name": "Widget Pro 3000", "image": "https://shop.example.com/i.jpg",
          "offers": {"@type": "Offer", "price": "49.00", "priceCurrency": "USD", "availability": f"https://schema.org/{availability}"}}
    filler = "<p>" + "A solid widget for every workshop. " * 20 + "</p>"
    return f"<html><head><title>Widget Pro 3000</title><script type='application/ld+json'>{json.dumps(ld)}</script></head><body><h1>Widget Pro 3000</h1><span class='price'>$49.00</span>{filler}{extra_body}</body></html>"


def _read(html: str):
    cascade = ScraperCascade()
    data, _tag = cascade._extract_product_from_html(html, URL, "shop.example.com", get_parser_for_url(URL), "L1_HTTPX")
    return data


def test_schema_out_of_stock_with_a_working_buy_button_is_unknown():
    data = _read(_page("OutOfStock", "<button type='submit' id='add-to-cart'>Add to cart</button>"))
    assert data is not None and data.price == 49.0
    assert data.stock_status == "unknown" and data.availability_detail == "stock_conflict"


def test_schema_out_of_stock_without_a_buy_button_stays_out_of_stock():
    data = _read(_page("OutOfStock", "<p>Sold out. Check back soon.</p>"))
    assert data is not None and data.stock_status == "out_of_stock"


def test_a_buy_button_in_a_recommendations_carousel_is_not_a_conflict():
    carousel = "<section class='related-products carousel'><h2>You may also like</h2><button type='submit' id='add-to-cart-other'>Add to cart</button></section>"
    data = _read(_page("OutOfStock", "<p>Sold out. Check back soon.</p>" + carousel))
    assert data is not None and data.stock_status == "out_of_stock"      # the only buy button belongs to another product
