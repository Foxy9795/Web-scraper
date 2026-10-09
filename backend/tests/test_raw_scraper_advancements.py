"""
test_raw_scraper_advancements.py — Verification Suite for God-Level Raw Scraping Advancements.

Tests:
1. DomTrapDisarmer:
   - Invisibility CSS traps (display:none, visibility:hidden, opacity:0, font-size:0)
   - Accessibility node preservation (.a-offscreen, .sr-only)
   - Bidi-override direction:rtl text normalization
   - Honeypot crawler bait neutralization
2. CharsetNormalizer:
   - UTF-8 with BOM signature sniffing
   - Header Content-Type charset normalization
   - Preamble meta tag charset detection (Shift_JIS, Windows-1252)
   - Guaranteed non-failing unicode conversion across global character sets
3. RscFlightPayloadDecoder:
   - Next.js 13/14/15 App Router RSC stream parsing
   - Deep nested flight props parsing
   - Product extraction (title, pricing, MRP, stock status, CDN image, SKU)
   - Consensus integration in html_product_engine
"""

import json
import pytest
from bs4 import BeautifulSoup

from app.scraper.dom_trap_disarmer import DomTrapDisarmer
from app.scraper.charset_normalizer import CharsetNormalizer
from app.scraper.rsc_flight_decoder import RscFlightPayloadDecoder
from app.scraper.html_product_engine import extract_from_html
from app.scraper.base_parser import ScrapedData


# ── 1. DomTrapDisarmer Tests ──────────────────────────────────────────────────────────

def test_dom_trap_disarmer_removes_invisible_decoys():
    html = """
    <html>
    <body>
        <div id="product-container">
            <span class="price-honeypot" style="display: none;">$0.01</span>
            <span class="price-decoy" style="visibility:hidden">$999,999.00</span>
            <span class="price-zero" style="font-size: 0px;">$1.00</span>
            <span class="price-offscreen" style="position: absolute; left: -9999px;">$5.00</span>
            <span class="actual-price">$149.99</span>
        </div>
    </body>
    </html>
    """
    clean_html = DomTrapDisarmer.disarm_html(html)
    assert "$0.01" not in clean_html
    assert "$999,999.00" not in clean_html
    assert "$1.00" not in clean_html
    assert "$5.00" not in clean_html
    assert "$149.99" in clean_html


def test_dom_trap_disarmer_preserves_accessibility_nodes():
    html = """
    <html>
    <body>
        <div class="a-price">
            <span class="a-offscreen">$79.99</span>
            <span aria-hidden="true">
                <span class="a-price-symbol">$</span>
                <span class="a-price-whole">79</span>
                <span class="a-price-fraction">99</span>
            </span>
        </div>
        <div class="sr-only">Screen reader content</div>
    </body>
    </html>
    """
    clean_html = DomTrapDisarmer.disarm_html(html)
    assert "$79.99" in clean_html
    assert "Screen reader content" in clean_html


def test_dom_trap_disarmer_normalizes_bidi_override_rtl():
    html = """
    <html>
    <body>
        <span style="unicode-bidi: bidi-override; direction: rtl;">99.94$</span>
        <span style="unicode-bidi: bidi-override; direction: rtl;">kcots nI</span>
    </body>
    </html>
    """
    clean_html = DomTrapDisarmer.disarm_html(html)
    assert "$49.99" in clean_html
    assert "In stock" in clean_html


def test_dom_trap_disarmer_removes_honeypot_anchors():
    html = """
    <html>
    <body>
        <a href="/pdp/valid-product">Legitimate Link</a>
        <a href="/crawler-trap-ban" tabindex="-1">Bot Trap 1</a>
        <a href="/honeypot/trap" style="display:none">Bot Trap 2</a>
    </body>
    </html>
    """
    clean_html = DomTrapDisarmer.disarm_html(html)
    assert "/pdp/valid-product" in clean_html
    assert "/crawler-trap-ban" not in clean_html
    assert "/honeypot/trap" not in clean_html


# ── 2. CharsetNormalizer Tests ────────────────────────────────────────────────────────

def test_charset_normalizer_utf8_bom():
    raw_content = b"\xef\xbb\xbf<html><body><h1>Flagship OLED TV</h1><p>\xc2\xa3499.99</p></body></html>"
    decoded = CharsetNormalizer.decode_response(raw_content)
    assert "Flagship OLED TV" in decoded
    assert "£499.99" in decoded


def test_charset_normalizer_header_charset():
    # Windows-1252 encoded euro sign '\x80'
    raw_content = b"<html><body><p>Price: \x80199.99</p></body></html>"
    headers = {"Content-Type": "text/html; charset=windows-1252"}
    decoded = CharsetNormalizer.decode_response(raw_content, headers=headers)
    assert "€199.99" in decoded


def test_charset_normalizer_meta_charset_shift_jis():
    # Japanese Shift-JIS encoded string for yen '円' (0x89 0x7e)
    raw_content = b'<html><head><meta charset="Shift_JIS"></head><body>\x89\x7e 12,800</body></html>'
    decoded = CharsetNormalizer.decode_response(raw_content, domain="amazon.co.jp")
    assert "12,800" in decoded
    assert "円" in decoded


def test_charset_normalizer_fallback_guarantee():
    # Random invalid byte sequence
    corrupt_bytes = b"<html><body>\xff\xfe\xaa\xbb\xcc Invalid bytes \x80\x81\x82</body></html>"
    decoded = CharsetNormalizer.decode_response(corrupt_bytes)
    assert isinstance(decoded, str)
    assert "Invalid bytes" in decoded


# ── 3. RscFlightPayloadDecoder Tests ──────────────────────────────────────────────────

def test_rsc_flight_decoder_extracts_nested_product():
    # Simulates Next.js 14 App Router React Server Component stream chunk
    flight_html = r"""
    <!DOCTYPE html>
    <html>
    <head><title>App Router Store</title></head>
    <body>
        <div id="root"></div>
        <script>
        self.__next_f.push([1,"1:[\"$\",\"main\",null,{\"children\":[{\"props\":{\"product\":{\"id\":\"SKU-9021\",\"title\":\"Acoustic Studio Pro Headphones\",\"pricing\":{\"current\":279.99,\"regular\":349.99},\"inventory\":{\"isInStock\":true},\"image\":\"https://cdn.store.com/headphones.jpg\"}}}]}]\n"])
        </script>
    </body>
    </html>
    """
    res = RscFlightPayloadDecoder.decode_rsc_stream(flight_html, url="https://store.com/p/studio-pro", domain="store.com")
    assert res is not None
    assert res.title == "Acoustic Studio Pro Headphones"
    assert res.price == 279.99
    assert res.original_price == 349.99
    assert res.in_stock is True
    assert res.sku == "SKU-9021"
    assert res.image_url == "https://cdn.store.com/headphones.jpg"
    assert res.resolution_layer == "L3_EMBEDDED_RSC"


def test_rsc_flight_decoder_consensus_integration():
    # Tests that html_product_engine consensus integrates rsc_flight candidate
    flight_html = r"""
    <!DOCTYPE html>
    <html>
    <head><title>Modern Headless Retailer</title></head>
    <body>
        <h1>Modern Headless Retailer</h1>
        <script>
        self.__next_f.push([1,"1:{\"productDetails\":{\"title\":\"Mechanical Gaming Keyboard RGB\",\"price\":89.99,\"inStock\":true,\"sku\":\"KB-RGB-88\"}}\n"])
        </script>
    </body>
    </html>
    """
    res = extract_from_html(flight_html, "https://keyboards.io/p/rgb-mech", "keyboards.io")
    assert res is not None
    assert res.price == 89.99
    assert "Mechanical Gaming Keyboard" in res.title


# ── 4. OpenGraph & Microdata Extractor Tests ──────────────────────────────────────────

def test_opengraph_metadata_extraction():
    from app.scraper.opengraph_microdata_extractor import OpenGraphMicrodataExtractor

    html = """
    <html>
    <head>
        <meta property="og:title" content="Sony Wireless Noise-Cancelling Headphones">
        <meta property="og:price:amount" content="349.99">
        <meta property="og:price:currency" content="USD">
        <meta property="product:original_price:amount" content="399.99">
        <meta property="og:image" content="https://img.store.com/sony_wh1000xm5.jpg">
        <meta property="product:availability" content="in stock">
        <meta property="product:retailer_item_id" content="WH1000XM5-BLK">
    </head>
    <body><h1>Fallback Body</h1></body>
    </html>
    """
    res = OpenGraphMicrodataExtractor.extract(html, "https://electronics.com/p/sony-xm5", "electronics.com")
    assert res is not None
    assert res.title == "Sony Wireless Noise-Cancelling Headphones"
    assert res.price == 349.99
    assert res.original_price == 399.99
    assert res.currency == "USD"
    assert res.in_stock is True
    assert res.sku == "WH1000XM5-BLK"
    assert "sony_wh1000xm5.jpg" in res.image_url


def test_html5_microdata_extraction():
    from app.scraper.opengraph_microdata_extractor import OpenGraphMicrodataExtractor

    html = """
    <html>
    <body>
        <div itemscope itemtype="http://schema.org/Product">
            <h1 itemprop="name">Espresso Coffee Machine Deluxe</h1>
            <span itemprop="price" content="699.00">$699.00</span>
            <meta itemprop="priceCurrency" content="EUR">
            <link itemprop="availability" href="http://schema.org/InStock">
            <span itemprop="sku">COFFEE-DLX-01</span>
            <img itemprop="image" src="https://kitchen.eu/espresso.jpg">
        </div>
    </body>
    </html>
    """
    res = OpenGraphMicrodataExtractor.extract(html, "https://kitchen.eu/espresso", "kitchen.eu")
    assert res is not None
    assert res.title == "Espresso Coffee Machine Deluxe"
    assert res.price == 699.00
    assert res.currency == "EUR"
    assert res.in_stock is True
    assert res.sku == "COFFEE-DLX-01"
    assert "espresso.jpg" in res.image_url


def test_swiss_apostrophe_thousands_separator_pricing():
    from app.scraper.price_sanitizer import UniversalPriceSanitizer

    assert UniversalPriceSanitizer.parse_numeric_price("CHF 1'299.00") == 1299.00
    assert UniversalPriceSanitizer.parse_numeric_price("1’499.50 CHF") == 1499.50


def test_ja4_browser_header_ordering():
    from app.scraper.smart_header_generator import SmartHeaderGenerator

    headers = SmartHeaderGenerator.get_browser_headers("example.com", platform="windows")
    keys = list(headers.keys())

    # sec-ch-ua MUST come before User-Agent to match real Chromium HTTP/2 frame sequence
    assert "sec-ch-ua" in keys
    assert "User-Agent" in keys
    assert keys.index("sec-ch-ua") < keys.index("User-Agent")
    assert keys.index("Upgrade-Insecure-Requests") < keys.index("User-Agent")
