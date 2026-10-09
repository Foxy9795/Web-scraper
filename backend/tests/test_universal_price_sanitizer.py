"""
PriceHound Gen 6 — Universal Price Sanitizer & Anti-Bug Test Suite.
Exhaustively tests zero-failure invariants for price extraction across eCommerce stores:
1. High-Value Electronics Integer Prices ($1249, $1599, $2499, $3499) -> Never divided by 100
2. Authentic Shopify DTC Cents -> Properly normalized
3. Monthly Financing / EMI Disqualification -> Rejected
4. Unit Pricing (/oz, /lb, /count) -> Rejected
5. Cross-Sell / Carousel Add-on Contamination -> Avoided
6. Discount Snippet First-Match -> Captures actual price, not discount amount
7. Inverted Strikethrough / List Price vs Selling Price -> Enforces list_price > selling_price
8. International Number Formatting -> Correctly parsed
"""

import pytest
from bs4 import BeautifulSoup

from app.scraper.price_sanitizer import UniversalPriceSanitizer
from app.scraper.base_parser import BaseStoreParser, ScrapedData, parse_numeric_price
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor


def test_high_value_electronics_no_cents_division():
    """Ensure expensive items ($1000 - $5000) are never turned into $10-$50."""
    test_cases = [
        ("1249", "USD", "amazon.com", 1249.0),
        ("1599", "USD", "bestbuy.com", 1599.0),
        ("2499.0", "USD", "bhphotovideo.com", 2499.0),
        ("3499", "USD", "newegg.com", 3499.0),
        ("45000", "INR", "amazon.in", 45000.0),
        ("129999", "JPY", "amazon.co.jp", 129999.0),
    ]

    for raw, curr, dom, expected in test_cases:
        parsed = UniversalPriceSanitizer.parse_numeric_price(raw, currency=curr, domain=dom, source_type="jsonld")
        assert parsed == expected, f"Failed for {raw} {curr} on {dom}: got {parsed}, expected {expected}"


def test_jsonld_high_end_products_no_cents_bug():
    """Verify that JSON-LD with integer prices for electronics extracts exact dollar values."""
    jsonld_html = '''
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org/",
          "@type": "Product",
          "name": "Apple MacBook Pro 16-inch M3 Max",
          "image": "https://example.com/macbook.jpg",
          "offers": {
            "@type": "Offer",
            "price": 2499,
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
            "priceSpecification": {
              "@type": "PriceSpecification",
              "price": 2699,
              "priceType": "https://schema.org/ListPrice"
            }
          }
        }
        </script>
      </head>
      <body><h1>Apple MacBook Pro 16-inch M3 Max</h1></body>
    </html>
    '''
    scraped = extract_schema_jsonld(jsonld_html, "https://www.bestbuy.com/site/apple-macbook-pro/123.p")
    assert scraped is not None
    assert scraped.price == 2499.0
    assert scraped.original_price == 2699.0
    assert scraped.currency == "USD"


def test_authentic_shopify_cents_normalization():
    """Ensure verified Shopify stores with raw integer cents (3800 -> $38.00) are normalized."""
    parsed = UniversalPriceSanitizer.parse_numeric_price(
        3800, currency="USD", domain="allbirds.com", source_type="shopify_variant"
    )
    assert parsed == 38.0

    parsed_analytics = UniversalPriceSanitizer.parse_numeric_price(
        14000, currency="USD", domain="gymshark.com", source_type="shopify_analytics"
    )
    assert parsed_analytics == 140.0


def test_monthly_financing_disqualification():
    """Ensure monthly installments ($29/mo) and financing options are disqualified."""
    assert UniversalPriceSanitizer.parse_numeric_price("$29.00/mo") is None
    assert UniversalPriceSanitizer.parse_numeric_price("From $14.50 / month with Klarna") is None
    assert UniversalPriceSanitizer.parse_numeric_price("As low as $15/mo") is None

    # Mixed string with full price and monthly option: "$348.00 (or $29/mo)"
    parsed_mixed = UniversalPriceSanitizer.parse_numeric_price("$348.00 (or $29/mo)")
    assert parsed_mixed == 348.0


def test_unit_price_disqualification():
    """Ensure unit pricing ($0.45/oz) is disqualified."""
    assert UniversalPriceSanitizer.parse_numeric_price("$0.45/oz") is None
    assert UniversalPriceSanitizer.parse_numeric_price("$4.16/count") is None
    assert UniversalPriceSanitizer.parse_numeric_price("$0.25 / fl oz") is None


def test_buybox_carousel_isolation():
    """Ensure buy-box extraction ignores carousels, accessories, and warranty addons."""
    html = '''
    <div id="main-content">
      <div id="centerCol">
        <h1 id="title">LG 65-Inch 4K OLED evo C3 Series Smart TV</h1>
        <div id="corePriceDisplay_desktop_feature_div">
          <span class="a-price aok-align-center apexPriceToPay">
            <span class="a-offscreen">$1,596.99</span>
          </span>
          <span class="a-price a-text-price basisPrice">
            <span class="a-offscreen">$2,499.99</span>
          </span>
        </div>
      </div>

      <!-- Frequently Bought Together Carousel with cheap accessory -->
      <div id="fbt-module" class="carousel">
        <h2>Frequently Bought Together</h2>
        <div class="accessory-item">
          <span class="a-price"><span class="a-offscreen">$9.99</span></span>
          <span>4K High-Speed HDMI Cable</span>
        </div>
        <div class="protection-plan">
          <span class="a-price"><span class="a-offscreen">$49.99</span></span>
          <span>3-Year TV Protection Plan</span>
        </div>
      </div>
    </div>
    '''
    soup = BeautifulSoup(html, "html.parser")
    selling, original = UniversalPriceSanitizer.extract_buybox_prices(
        soup=soup,
        currency="USD",
        domain="amazon.com"
    )
    assert selling == 1596.99
    assert original == 2499.99


def test_snippet_discount_first_match():
    """Ensure snippets with discount claims extract the real price, not the discount amount."""
    snippet1 = "Save $50 on AMD Ryzen 7 7800X3D Desktop Processor originally $449.00 now $369.99 with free shipping."
    p1 = UniversalPriceSanitizer.extract_best_price_from_snippet(snippet1, "AMD Ryzen 7 7800X3D", currency="USD")
    assert p1 == 369.99

    snippet2 = "Up to $100 off Apple AirPods Max Wireless Over-Ear Headphones, Special Price: $449.00"
    p2 = UniversalPriceSanitizer.extract_best_price_from_snippet(snippet2, "Apple AirPods Max", currency="USD")
    assert p2 == 449.0


def test_validate_price_mrp_pair():
    """Ensure MSRP invariant: original_price > selling_price."""
    # Normal case
    s, o = UniversalPriceSanitizer.validate_price_mrp_pair(369.99, 449.00)
    assert s == 369.99 and o == 449.00

    # Inverted case: the selling price is kept as read, the impossible list price is dropped (never swapped)
    s_inv, o_inv = UniversalPriceSanitizer.validate_price_mrp_pair(449.00, 369.99)
    assert s_inv == 449.00 and o_inv == 449.00

    # A list price 100x the selling price is a scale error, not a discount
    s_big, o_big = UniversalPriceSanitizer.validate_price_mrp_pair(69.99, 6999.0)
    assert s_big == 69.99 and o_big == 69.99

    # Equal case (no discount: retains MRP equal to selling price)
    s_eq, o_eq = UniversalPriceSanitizer.validate_price_mrp_pair(369.99, 369.99)
    assert s_eq == 369.99 and o_eq == 369.99


def test_international_number_formatting():
    """Ensure European and localized number formats parse accurately."""
    assert UniversalPriceSanitizer.parse_numeric_price("1.299,99 €", currency="EUR") == 1299.99
    assert UniversalPriceSanitizer.parse_numeric_price("1 299,99 €", currency="EUR") == 1299.99
    assert UniversalPriceSanitizer.parse_numeric_price("₹ 45,999.00", currency="INR") == 45999.0
    assert UniversalPriceSanitizer.parse_numeric_price("¥14,000", currency="JPY") == 14000.0
