import pytest
from app.scraper.jsonld_extractor import extract_schema_jsonld


def test_schema_jsonld_direct_product():
    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org/",
          "@type": "Product",
          "name": "Bose QuietComfort Ultra Headphones",
          "image": "https://example.com/bose.jpg",
          "offers": {
            "@type": "Offer",
            "price": "429.00",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock"
          },
          "aggregateRating": {
            "@type": "AggregateRating",
            "ratingValue": "4.8",
            "reviewCount": "1250"
          }
        }
        </script>
      </head>
      <body></body>
    </html>
    """
    data = extract_schema_jsonld(html, "https://brand.com/bose-qc-ultra")
    assert data is not None
    assert data.title == "Bose QuietComfort Ultra Headphones"
    assert data.price == 429.00
    assert data.currency == "USD"
    assert data.in_stock is True
    assert data.rating == 4.8
    assert data.review_count == 1250


def test_schema_jsonld_nested_graph():
    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "WebSite",
              "name": "Acme Brand"
            },
            {
              "@type": "Product",
              "name": "Smart Thermostat Pro",
              "offers": {
                "@type": "Offer",
                "price": "199.99",
                "priceCurrency": "USD"
              }
            }
          ]
        }
        </script>
      </head>
      <body></body>
    </html>
    """
    data = extract_schema_jsonld(html, "https://acme.com/thermostat")
    assert data is not None
    assert data.title == "Smart Thermostat Pro"
    assert data.price == 199.99
