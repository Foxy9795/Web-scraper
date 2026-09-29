import pytest
from app.scraper.universal_store_engine import UniversalStoreEngine
from app.scraper.entity_matcher import is_exact_entity_match


def test_json_ld_extraction_with_entity_validation():
    """Verifies that JSON-LD PDP extraction works and enforces exact entity match."""
    html = """
    <html>
    <head>
        <script type="application/ld+json">
        {
            "@context": "https://schema.org/",
            "@type": "Product",
            "name": "Xbox Series X - Gaming Console - 1TB SSD",
            "image": "https://m.media-amazon.com/images/I/61-jjE67uqL._AC_SL1500_.jpg",
            "offers": {
                "@type": "Offer",
                "priceCurrency": "USD",
                "price": "499.99",
                "availability": "https://schema.org/InStock"
            }
        }
        </script>
    </head>
    <body></body>
    </html>
    """
    # 1. Matching target title
    data = UniversalStoreEngine.parse_product_page_html(
        html,
        "https://www.bestbuy.com/site/xbox-series-x/6428324.p",
        target_title="Xbox Series X Console 1TB",
        target_brand="Microsoft"
    )
    assert data is not None
    assert data.price == 499.99
    assert data.currency == "USD"
    assert data.in_stock is True

    # 2. Conflicting target title (e.g. searching for PlayStation 5 or Series S must be rejected)
    data_rejected = UniversalStoreEngine.parse_product_page_html(
        html,
        "https://www.bestbuy.com/site/xbox-series-x/6428324.p",
        target_title="Sony PlayStation 5 Console",
        target_brand="Sony"
    )
    assert data_rejected is None


def test_next_data_extraction():
    """Verifies Next.js __NEXT_DATA__ hydration parsing."""
    html = """
    <html>
    <body>
        <script id="__NEXT_DATA__" type="application/json">
        {
            "props": {
                "pageProps": {
                    "product": {
                        "title": "Nike Vomero 18 Men's Road Running Shoes",
                        "price": "160.00",
                        "imageUrl": "https://static.nike.com/a/images/t_PDP_1728_v1/f_auto/vomero18.jpg"
                    }
                }
            }
        }
        </script>
    </body>
    </html>
    """
    data = UniversalStoreEngine.parse_product_page_html(
        html,
        "https://www.nike.com/t/vomero-18-mens-running-shoes",
        target_title="Nike Vomero 18 Running Shoes",
        target_brand="Nike"
    )
    assert data is not None
    assert data.price == 160.00
    assert "vomero18.jpg" in data.image_url


def test_dom_selector_extraction_and_rejection():
    """Verifies standard DOM selector parsing with entity mismatch rejection."""
    html = """
    <html>
    <body>
        <h1 id="productTitle">Xbox Series S 512GB All-Digital Console</h1>
        <span class="a-price"><span class="a-offscreen">$299.99</span></span>
    </body>
    </html>
    """
    # Target is Series X -> must reject Series S DOM content!
    data = UniversalStoreEngine.parse_product_page_html(
        html,
        "https://www.amazon.com/dp/B08G9J44ZN",
        target_title="Xbox Series X - Gaming Console - 1TB SSD",
        target_brand="Microsoft"
    )
    assert data is None


def test_resilient_schema_extractor_nested_graph():
    """Verifies that ResilientSchemaExtractor handles complex @graph JSON-LD structures with nested Product nodes."""
    from app.scraper.resilient_schema_extractor import ResilientSchemaExtractor

    html = """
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
                    "name": "Bose QuietComfort Ultra Headphones",
                    "offers": {
                        "@type": "Offer",
                        "priceCurrency": "USD",
                        "price": "429.00",
                        "availability": "https://schema.org/InStock"
                    }
                }
            ]
        }
        </script>
    </head>
    <body></body>
    </html>
    """

    data = ResilientSchemaExtractor.extract_all_metadata(html, "https://example.com/bose-qc-ultra", "example.com")
    assert data is not None
    assert data.title == "Bose QuietComfort Ultra Headphones"
    assert data.price == 429.00
    assert data.currency == "USD"
