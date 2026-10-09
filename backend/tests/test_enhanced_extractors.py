"""
Tests for enhanced extractors: OpenGraph, Microdata, EmbeddedState, and Consensus.
Verifies robust extraction from headless storefronts, nested price dictionaries,
name-attribute meta tags, and script tags with trailing statements.
Zero fabrication: tests verify exact extracted values.
"""
import pytest
from app.scraper.opengraph_microdata_extractor import OpenGraphMicrodataExtractor
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
from app.scraper.resilient_schema_extractor import ResilientSchemaExtractor
from app.scraper.html_product_engine import extract_from_html


def test_opengraph_name_attributes_and_currency():
    html = """
    <html>
      <head>
        <meta name="product:price:amount" content="129.99">
        <meta name="product:price:currency" content="CAD">
        <meta name="product:title" content="Premium Wireless Headphones">
        <meta name="product:availability" content="in stock">
      </head>
      <body>
        <h1>Premium Wireless Headphones</h1>
      </body>
    </html>
    """
    res = OpenGraphMicrodataExtractor.extract(html, "https://example.ca/product/headphones", "example.ca")
    assert res is not None
    assert res.price == 129.99
    assert res.currency == "CAD"
    assert res.title == "Premium Wireless Headphones"
    assert res.in_stock is True


def test_opengraph_title_fallback_to_h1():
    html = """
    <html>
      <head>
        <meta name="product:price:amount" content="49.50">
        <meta name="og:price:currency" content="USD">
      </head>
      <body>
        <h1>Retro Mechanical Keyboard</h1>
      </body>
    </html>
    """
    res = OpenGraphMicrodataExtractor.extract(html, "https://example.com/item/keyboard", "example.com")
    assert res is not None
    assert res.price == 49.50
    assert res.title == "Retro Mechanical Keyboard"


def test_embedded_state_nested_price_dict():
    html = """
    <html>
      <head>
        <script>
          window.__INITIAL_STATE__ = {
            "catalog": {
              "product": {
                "name": "Smart 4K Ultra HD TV 55 Inch",
                "price": {"amount": 49999.0, "currency": "INR"},
                "mrp": {"amount": 69999.0},
                "inStock": true,
                "sku": "TV-55-4K"
              }
            }
          };
          console.log("Analytics loaded");
        </script>
      </head>
      <body></body>
    </html>
    """
    res = EmbeddedStateExtractor.extract(html, "https://example.in/p/smart-tv", "example.in")
    assert res is not None
    assert res.price == 49999.0
    assert res.original_price == 69999.0
    assert res.currency == "INR"
    assert res.title == "Smart 4K Ultra HD TV 55 Inch"
    assert res.in_stock is True
    assert res.sku == "TV-55-4K"


def test_embedded_state_selling_price_and_discounted():
    html = """
    <html>
      <head>
        <script>
          window.__PRELOADED_STATE__ = {
            "pdp": {
              "item": {
                "productTitle": "Ergonomic Mesh Office Chair",
                "sellingPrice": 8499,
                "regularPrice": 12999,
                "currencyCode": "INR",
                "available": true
              }
            }
          };
          var tracker = 1;
        </script>
      </head>
      <body></body>
    </html>
    """
    res = EmbeddedStateExtractor.extract(html, "https://example.in/furniture/mesh-chair", "example.in")
    assert res is not None
    assert res.price == 8499.0
    assert res.original_price == 12999.0
    assert res.currency == "INR"
    assert res.title == "Ergonomic Mesh Office Chair"


def test_resilient_schema_opengraph_with_name_and_currency():
    html = """
    <html>
      <head>
        <meta name="og:price:amount" content="79.99">
        <meta name="og:price:currency" content="EUR">
        <meta name="og:title" content="Leather Crossbody Bag">
      </head>
      <body>
        <h1>Leather Crossbody Bag</h1>
      </body>
    </html>
    """
    res = ResilientSchemaExtractor.extract_all_metadata(html, "https://example.de/bags/crossbody", "example.de")
    assert res is not None
    assert res.price == 79.99
    assert res.currency == "EUR"
    assert res.title == "Leather Crossbody Bag"


def test_html_product_engine_consensus_includes_opengraph():
    html = """
    <html>
      <head>
        <meta name="product:price:amount" content="199.00">
        <meta name="product:price:currency" content="USD">
        <meta name="product:title" content="Pro Noise Cancelling Earbuds">
      </head>
      <body>
        <h1>Pro Noise Cancelling Earbuds</h1>
        <div class="product-info">
          <span class="price">$199.00</span>
        </div>
      </body>
    </html>
    """
    res = extract_from_html(html, "https://audio-store.com/earbuds-pro", "audio-store.com")
    assert res is not None
    assert res.price == 199.00
    assert res.title == "Pro Noise Cancelling Earbuds"
