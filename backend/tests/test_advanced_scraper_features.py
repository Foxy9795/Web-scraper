"""
PriceHound Gen 6 — Advanced Scraper Features & Anti-Bot Evasion Test Suite.
Tests:
1. Browser Stealth Script generation
2. Smart Header & Client Hints Generator
3. Domain Circuit Breaker state transitions
4. Resilient Schema Extractor (JSON-LD @graph, Microdata, OpenGraph)
5. Popup Dismisser selectors
"""

import pytest
import asyncio
from bs4 import BeautifulSoup

from app.scraper.browser_stealth_scripts import get_stealth_init_script
from app.scraper.smart_header_generator import SmartHeaderGenerator
from app.scraper.polite_scraper import DomainCircuitBreaker, CircuitState
from app.scraper.resilient_schema_extractor import ResilientSchemaExtractor
from app.scraper.popup_dismisser import COMMON_DISMISS_SELECTORS


def test_stealth_init_script_payload():
    """Verify stealth script contains crucial anti-detection definitions."""
    script = get_stealth_init_script()
    assert "navigator.webdriver" in script
    assert "window.chrome" in script
    assert "UNMASKED_VENDOR_WEBGL" in script
    assert "AudioContext" in script


def test_smart_header_generator():
    """Verify smart header generation contains proper Client Hints and User-Agent."""
    headers_win = SmartHeaderGenerator.get_browser_headers("bestbuy.com", platform="windows")
    assert "User-Agent" in headers_win
    assert "sec-ch-ua" in headers_win
    assert "Windows" in headers_win["sec-ch-ua-platform"]

    headers_mac = SmartHeaderGenerator.get_browser_headers("amazon.com", platform="macos")
    assert "macOS" in headers_mac["sec-ch-ua-platform"]
    assert "rtt" in headers_mac  # Amazon optimization


def test_domain_circuit_breaker_lifecycle():
    """CLOSED -> OPEN -> HALF_OPEN -> CLOSED on the live breaker (the duplicate module that used to be tested here was deleted)."""
    now = [1000.0]
    cb = DomainCircuitBreaker(failure_threshold=2, initial_cooldown_seconds=10.0, clock=lambda: now[0])
    domain = "teststore.com"

    assert cb.can_request(domain) is True and cb.get_status(domain)["state"] == CircuitState.CLOSED
    cb.record_failure(domain, "403 Forbidden")
    assert cb.can_request(domain) is True                       # one failure: still closed
    cb.record_failure(domain, "429 Rate Limited")
    assert cb.can_request(domain) is False and cb.get_status(domain)["state"] == CircuitState.OPEN

    now[0] += 11.0                                              # cooldown elapsed
    assert cb.can_request(domain) is True                       # the single probe
    assert cb.get_status(domain)["state"] == CircuitState.HALF_OPEN
    cb.record_success(domain)
    status = cb.get_status(domain)
    assert status["state"] == CircuitState.CLOSED and status["failure_count"] == 0 and status["success_count"] == 1


def test_resilient_schema_extractor_jsonld_graph():
    """Verify extraction of multi-graph JSON-LD with list price."""
    html = '''
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "WebPage",
              "name": "Product Page"
            },
            {
              "@type": "Product",
              "name": "Sony WH-1000XM5 Wireless Headphones",
              "image": ["https://example.com/sony.jpg"],
              "offers": {
                "@type": "Offer",
                "price": "349.99",
                "highPrice": "399.99",
                "priceCurrency": "USD",
                "availability": "https://schema.org/InStock"
              }
            }
          ]
        }
        </script>
      </head>
      <body></body>
    </html>
    '''
    data = ResilientSchemaExtractor.extract_all_metadata(html, "https://bestbuy.com/p/123", "bestbuy.com")
    assert data is not None
    assert data.title == "Sony WH-1000XM5 Wireless Headphones"
    assert data.price == 349.99
    assert data.original_price == 399.99
    assert data.currency == "USD"
    assert data.in_stock is True


def test_resilient_schema_extractor_microdata():
    """Verify extraction of HTML5 Microdata."""
    html = '''
    <div itemscope itemtype="http://schema.org/Product">
      <span itemprop="name">Bose QuietComfort 45</span>
      <span itemprop="price">$279.00</span>
      <img itemprop="image" src="https://example.com/bose.jpg" />
    </div>
    '''
    data = ResilientSchemaExtractor.extract_all_metadata(html, "https://bose.com/qc45", "bose.com")
    assert data is not None
    assert data.title == "Bose QuietComfort 45"
    assert data.price == 279.00


def test_popup_dismisser_selectors():
    """Verify common cookie banner and modal selectors are loaded."""
    assert len(COMMON_DISMISS_SELECTORS) >= 15
    assert "#onetrust-accept-btn-handler" in COMMON_DISMISS_SELECTORS
    assert ".klaviyo-close-form" in COMMON_DISMISS_SELECTORS
