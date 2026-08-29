import pytest
from app.scraper.universal_engines import (
    UniversalPlatformDetector,
    parse_shopify_product_json,
    parse_woocommerce_html
)


def test_shopify_json_parsing():
    json_data = {
        "product": {
            "title": "Minimalist Leather Backpack",
            "images": [{"src": "https://cdn.shopify.com/backpack.jpg"}],
            "variants": [
                {
                    "price": "149.00",
                    "compare_at_price": "199.00",
                    "available": True
                }
            ]
        }
    }
    scraped = parse_shopify_product_json(json_data, "https://brandstore.com/products/leather-backpack")
    assert scraped is not None
    assert scraped.title == "Minimalist Leather Backpack"
    assert scraped.price == 149.00
    assert scraped.original_price == 199.00
    assert scraped.in_stock is True
    assert scraped.resolution_layer == "layer1_httpx_shopify"


def test_woocommerce_html_parsing():
    html = """
    <html>
      <body class="woocommerce">
        <h1 class="product_title entry-title">Artisan Coffee Beans 1kg</h1>
        <p class="price">
          <del><span class="woocommerce-Price-amount amount"><bdi>$34.00</bdi></span></del>
          <ins><span class="woocommerce-Price-amount amount"><bdi>$28.50</bdi></span></ins>
        </p>
      </body>
    </html>
    """
    assert UniversalPlatformDetector.detect_platform(html, "https://coffee.com/shop/beans") == "woocommerce"
    scraped = parse_woocommerce_html(html, "https://coffee.com/shop/beans")
    assert scraped is not None
    assert scraped.title == "Artisan Coffee Beans 1kg"
    assert scraped.price == 28.50
    assert scraped.original_price == 34.00
