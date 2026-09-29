import pytest
from app.scraper.schemer_extractor import schemer_extractor, SchemerExtractor


def test_schemer_extractor_basic():
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Sony WH-1000XM5 Wireless Headphones | Best Buy</title>
        <meta property="og:title" content="Sony WH-1000XM5 Wireless Headphones" />
        <meta property="og:image" content="https://pisces.bbystatic.com/image2/BestBuy_US/images/products/6505/6505727_sd.jpg" />
    </head>
    <body>
        <main>
            <h1>Sony WH-1000XM5 Wireless Headphones</h1>
            <div class="product-price">
                <span class="price-value">$399.99</span>
            </div>
            <div class="availability-status">In Stock</div>
        </main>
    </body>
    </html>
    """
    url = "https://www.bestbuy.com/site/sony-wh-1000xm5/6505727.p"
    domain = "bestbuy.com"

    data = schemer_extractor.extract(html, url, domain)
    assert data is not None
    assert "Sony WH-1000XM5" in data.title
    assert data.price == 399.99
    assert data.currency == "USD"
    assert data.in_stock is True
    assert data.resolution_layer == "L3_SCHEMER_EXTRACTIVE"
    assert data.winning_selector == "schemer:extractive_span_pointer"


def test_schemer_extractor_zero_fabrication_integrity():
    """Verifies that if a price is fabricated and not in the raw HTML, extraction fails honestly."""
    html = "<html><body><h1>Ghost Item</h1><p>No price listed here.</p></body></html>"
    data = schemer_extractor.extract(html, "https://example.com/ghost", "example.com")
    assert data is None


def test_schemer_extractor_out_of_stock():
    html = """
    <html>
    <body>
        <h1>Rare Vintage Watch</h1>
        <div class="price">$1,250.00</div>
        <p class="status">Currently unavailable</p>
    </body>
    </html>
    """
    data = schemer_extractor.extract(html, "https://example.com/watch", "example.com")
    assert data is not None
    assert data.price == 1250.00
    assert data.in_stock is False
