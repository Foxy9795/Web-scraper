"""
PriceHound Gen 6 — Live Extractor Hardening & Diagnostic Test Suite.
Tests:
1. Multi-block messy JSON-LD (@graph, ItemList, multiple SKU variant arrays, PriceSpecification)
2. Framework state extraction (Next.js __NEXT_DATA__, RSC self.__next_f, Shopify window state, Nuxt, Remix, Magento)
3. Universal Platform parsers (Shopify, WooCommerce, Magento)
4. FailureReason diagnostic classification & collector
5. Vetted proxy manager direct connection behavior
6. Price range extraction in UniversalPriceSanitizer
"""

import pytest
import json
from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.embedded_state_extractor import EmbeddedStateExtractor
from app.scraper.stores.shopify_universal import ShopifyUniversalParser
from app.scraper.stores.woocommerce_universal import WooCommerceUniversalParser
from app.scraper.stores.magento_universal import MagentoUniversalParser
from app.scraper.diagnostic_logger import diagnostic_collector, ScrapeDiagnostic, FailureReason
from app.scraper.proxy_rotator import proxy_manager
from app.scraper.price_sanitizer import UniversalPriceSanitizer


def test_jsonld_messy_multiblock_graph():
    """Verify extraction when JSON-LD is across multiple script tags with comments & @graph."""
    html = '''
    <html>
      <head>
        <script type="application/ld+json">
        // Organization metadata
        {
          "@context": "https://schema.org",
          "@type": "Organization",
          "name": "Acme Store"
        }
        </script>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "BreadcrumbList",
              "itemListElement": []
            },
            {
              "@type": "Product",
              "name": "Apple MacBook Pro 14 M3",
              "image": "https://cdn.example.com/macbook.jpg",
              "offers": {
                "@type": "AggregateOffer",
                "lowPrice": "1599.00",
                "highPrice": "1999.00",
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
    data = extract_schema_jsonld(html, "https://acmestore.com/macbook")
    assert data is not None
    assert data.title == "Apple MacBook Pro 14 M3"
    assert data.price == 1599.00
    # AggregateOffer.highPrice is the most expensive seller/variant, not a list price: it must not become an MRP
    assert data.original_price == 1599.00
    assert data.currency == "USD"


def test_jsonld_itemlist_and_price_spec():
    """Verify extraction of Product inside ItemList with priceSpecification."""
    html = '''
    <script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "ItemList",
      "itemListElement": [
        {
          "@type": "Product",
          "name": "Dell XPS 15 9530",
          "offers": [
            {
              "@type": "Offer",
              "price": "1899.99",
              "priceCurrency": "USD",
              "priceSpecification": {
                "priceType": "https://schema.org/ListPrice",
                "price": "2199.99"
              }
            }
          ]
        }
      ]
    }
    </script>
    '''
    data = extract_schema_jsonld(html, "https://dell.com/xps15")
    assert data is not None
    assert data.title == "Dell XPS 15 9530"
    assert data.price == 1899.99
    assert data.original_price == 2199.99


def test_embedded_rsc_payload_extraction():
    """Verify Next.js 14 App Router React Server Component streaming payload parsing."""
    html = r'''
    <html>
      <body>
        <script>
          self.__next_f.push([1,"7:[\"$\",\"div\",null,{\"productTitle\":\"Sony Alpha A7 IV Camera\",\"currentPrice\":2498.00,\"imageUrl\":\"https://sony.com/a7iv.jpg\"}]"])
        </script>
      </body>
    </html>
    '''
    data = EmbeddedStateExtractor.extract(html, "https://store.sony.com/a7iv", "sony.com")
    assert data is not None
    assert data.title == "Sony Alpha A7 IV Camera"
    assert data.price == 2498.00
    assert data.resolution_layer == "L3_EMBEDDED_RSC"


def test_embedded_shopify_meta_extraction():
    """Verify ShopifyAnalytics meta.product payload extraction."""
    html = '''
    <script>
      var meta = {"product": {"title": "Gymshark Apex Seamless Leggings", "variants": [{"price": 6000, "compare_at_price": 7500, "available": true, "sku": "GS-LEG-01"}], "images": ["//cdn.shopify.com/leggings.jpg"]}};
    </script>
    '''
    data = EmbeddedStateExtractor.extract(html, "https://gymshark.com/products/apex", "gymshark.com")
    assert data is not None
    assert data.title == "Gymshark Apex Seamless Leggings"
    assert data.price == 60.00
    assert data.original_price == 75.00
    assert data.sku == "GS-LEG-01"


def test_shopify_universal_parser_live_shape():
    """Verify ShopifyUniversalParser extracts from CSS and embedded JSON."""
    html = '''
    <h1 class="product__title">Allbirds Wool Runner 2</h1>
    <div class="price__sale">
      <span class="price-item price-item--sale">$98.00</span>
      <s class="price-item price-item--regular">$110.00</s>
    </div>
    <div class="product__media">
      <img src="//cdn.allbirds.com/wool-runner.jpg" />
    </div>
    '''
    parser = ShopifyUniversalParser(domain="allbirds.com")
    data = parser.parse(html, "https://allbirds.com/products/wool-runner")
    assert data is not None
    assert data.title == "Allbirds Wool Runner 2"
    assert data.price == 98.00
    assert data.original_price == 110.00


def test_woocommerce_universal_parser_live_shape():
    """Verify WooCommerceUniversalParser extracts from standard WC classes."""
    html = '''
    <h1 class="product_title entry-title">Organic Dark Roast Coffee Beans</h1>
    <p class="price">
      <del aria-hidden="true"><span class="woocommerce-Price-amount amount"><bdi><span class="woocommerce-Price-currencySymbol">$</span>24.00</bdi></span></del>
      <ins><span class="woocommerce-Price-amount amount"><bdi><span class="woocommerce-Price-currencySymbol">$</span>19.50</bdi></span></ins>
    </p>
    <div class="woocommerce-product-gallery__image">
      <img src="https://example.com/coffee.jpg" />
    </div>
    '''
    parser = WooCommerceUniversalParser(domain="coffeeroasters.com")
    data = parser.parse(html, "https://coffeeroasters.com/coffee-beans")
    assert data is not None
    assert data.title == "Organic Dark Roast Coffee Beans"
    assert data.price == 19.50
    assert data.original_price == 24.00


def test_magento_universal_parser_live_shape():
    """Verify MagentoUniversalParser extracts from data-price-type attributes."""
    html = '''
    <h1 class="page-title"><span>KitchenAid Stand Mixer</span></h1>
    <div class="price-box">
      <span class="old-price"><span data-price-type="oldPrice" class="price-wrapper"><span class="price">$449.99</span></span></span>
      <span class="special-price"><span data-price-type="finalPrice" class="price-wrapper"><span class="price">$379.99</span></span></span>
    </div>
    '''
    parser = MagentoUniversalParser(domain="kitchenware.com")
    data = parser.parse(html, "https://kitchenware.com/mixer")
    assert data is not None
    assert data.title == "KitchenAid Stand Mixer"
    assert data.price == 379.99
    assert data.original_price == 449.99


def test_diagnostic_collector_and_failure_reasons():
    """Verify structured failure reason logging and summary statistics."""
    diag = ScrapeDiagnostic(
        url="https://obscurestore.com/item/1",
        domain="obscurestore.com",
        success=False,
        failure_reason=FailureReason.JSONLD_ABSENT,
        failure_stage="L3_JSONLD",
        status_code=200,
        suggested_action="Add custom DOM selector"
    )
    diagnostic_collector.record(diag)
    summary = diagnostic_collector.get_summary()
    assert summary["total_attempts"] >= 1
    assert "JSONLD_ABSENT" in summary["failure_reason_breakdown"]


@pytest.mark.asyncio
async def test_cascade_keeps_captcha_failure_diagnostics(monkeypatch):
    import app.scraper.cascade as cascade_module
    from app.scraper.cascade import ScraperCascade

    cascade = ScraperCascade()

    async def blocked_result(url, domain):
        return None, "FAILED:CAPTCHA_TRIGGERED:403:PERIMETERX"

    monkeypatch.setattr(cascade, "_execute_cascade", blocked_result)
    monkeypatch.setattr(cascade_module.circuit_breaker, "can_request", lambda _domain: True)
    monkeypatch.setattr(cascade_module.circuit_breaker, "record_failure", lambda *_args, **_kwargs: None)

    before = len(diagnostic_collector._history)
    data, layer = await cascade.scrape("https://shop.example/products/item")

    diagnostic = diagnostic_collector._history[-1]
    assert data is None
    assert layer == "FAILED"
    assert len(diagnostic_collector._history) == before + 1
    assert diagnostic.failure_reason == FailureReason.CAPTCHA_TRIGGERED
    assert diagnostic.status_code == 403
    assert diagnostic.waf_detected == "PERIMETERX"


def test_price_range_parsing():
    """Verify price range strings return low and high bounds."""
    low, high = UniversalPriceSanitizer.parse_price_range("$49.99 - $89.99")
    assert low == 49.99
    assert high == 89.99

    low_inr, high_inr = UniversalPriceSanitizer.parse_price_range("₹1,499 to ₹2,999", currency="INR")
    assert low_inr == 1499.0
    assert high_inr == 2999.0


def test_embedded_shopify_variant_matches_the_requested_id():
    product = {"title": "Canvas Backpack", "currency": "EUR", "variants": [
        {"id": 1, "sku": "small", "price": 2000, "available": True},
        {"id": 2, "sku": "large", "price": 2600},
    ]}
    html = f"<script>var meta = {json.dumps({'product': product})};</script>"
    url = "https://shop.example/products/backpack?variant="
    data = EmbeddedStateExtractor.extract(html, url + "2", "shop.example")
    assert (data.price, data.currency, data.sku, data.in_stock_known) == (26, "EUR", "large", False)
    assert EmbeddedStateExtractor.extract(html, url + "3", "shop.example") is None
