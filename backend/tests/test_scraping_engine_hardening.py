"""Hardening tests for JSON-LD variant/URL matching, PlatformApis SSRF & image normalization, and RSC flight variant/image decoding."""
import json
import pytest

from app.scraper.jsonld_extractor import extract_schema_jsonld
from app.scraper.platform_apis import (
    PlatformApis,
    parse_magento_products,
    parse_shopify_product_js,
    parse_woocommerce_product,
)
from app.scraper.rsc_flight_decoder import decode_product


def test_jsonld_prefers_variant_matching_page_query_url_and_inherits_brand():
    payload = {
        "@context": "https://schema.org",
        "@type": "ProductGroup",
        "name": "Trail Runner",
        "brand": {"@type": "Brand", "name": "Apex"},
        "image": "https://cdn.example.com/runner-default.jpg",
        "hasVariant": [
            {
                "@type": "Product",
                "name": "Trail Runner - Red",
                "sku": "SKU-A",
                "url": "https://shop.example.com/p/runner?variant=111",
                "offers": {"@type": "Offer", "price": "99.00", "priceCurrency": "USD", "availability": "https://schema.org/InStock"},
            },
            {
                "@type": "Product",
                "name": "Trail Runner - Blue",
                "sku": "SKU-B",
                "url": "https://shop.example.com/p/runner?variant=222",
                "isVariantOf": {
                    "@type": "ProductGroup",
                    "brand": {"@type": "Brand", "name": "Apex"},
                    "image": "https://cdn.example.com/runner-default.jpg",
                },
                "offers": {"@type": "Offer", "price": "129.00", "priceCurrency": "USD", "availability": "https://schema.org/InStock"},
            },
        ],
    }
    html = f'<script type="application/ld+json">{json.dumps(payload)}</script>'
    res = extract_schema_jsonld(html, "https://shop.example.com/p/runner?variant=222")
    assert res is not None
    assert res.price == 129.0
    assert res.sku == "SKU-B"
    assert res.brand == "Apex"
    assert res.image_url == "https://cdn.example.com/runner-default.jpg"


@pytest.mark.asyncio
async def test_platform_apis_blocks_ssrf_urls():
    assert await PlatformApis.try_resolve("http://127.0.0.1:8010/products/test") is None
    assert await PlatformApis.try_resolve("http://169.254.169.254/products/test") is None


def test_platform_apis_normalize_images_across_shopify_woo_magento():
    shopify_data = parse_shopify_product_js(
        {
            "handle": "hoodie",
            "title": "Cozy Hoodie",
            "featured_image": "//cdn.shopify.com/s/files/1/hoodie_300x300.jpg",
            "images": [{"src": "https://images.unsplash.com/photo-123"}],
            "variants": [{"id": 1, "price": 4999, "available": True}],
        },
        "USD",
        "https://store.example.com/products/hoodie",
    )
    assert shopify_data is not None
    assert shopify_data.image_url == "https://cdn.shopify.com/s/files/1/hoodie.jpg"
    assert shopify_data.image_candidates == ["https://cdn.shopify.com/s/files/1/hoodie.jpg"]

    woo_data = parse_woocommerce_product(
        {
            "slug": "coffee-mug",
            "name": "Coffee Mug",
            "prices": {"price": "1999", "regular_price": "2499", "currency_code": "USD", "currency_minor_unit": 2},
            "images": [{"src": "/wp-content/uploads/mug-300x300.jpg"}],
            "is_in_stock": True,
        },
        "https://woo.example.com/product/coffee-mug/",
    )
    assert woo_data is not None
    assert woo_data.image_url == "https://woo.example.com/wp-content/uploads/mug.jpg"

    mag_data = parse_magento_products(
        {
            "data": {
                "products": {
                    "items": [
                        {
                            "name": "Gaming Mouse",
                            "sku": "GM-1",
                            "url_key": "gaming-mouse",
                            "stock_status": "IN_STOCK",
                            "image": {"url": "//cdn.mag.example.com/media/mouse.jpg"},
                            "price_range": {
                                "minimum_price": {
                                    "final_price": {"value": 59.99, "currency": "USD"},
                                    "regular_price": {"value": 79.99, "currency": "USD"},
                                }
                            },
                        }
                    ]
                }
            }
        },
        "gaming-mouse",
        "https://mag.example.com/gaming-mouse.html",
    )
    assert mag_data is not None
    assert mag_data.image_url == "https://cdn.mag.example.com/media/mouse.jpg"


def test_rsc_flight_decoder_extracts_images_list_and_matches_url_sku():
    flight = (
        '1:["$","div",null,{"items":['
        '{"title":"Pro Keyboard","sku":"KB-BLK","price":129.99,"currency":"USD","inStock":true,"images":[{"url":"https://cdn.example.com/kb-blk.jpg"}]},'
        '{"title":"Pro Keyboard","sku":"KB-WHT","price":139.99,"currency":"USD","inStock":true,"images":[{"url":"https://cdn.example.com/kb-wht.jpg"}]}'
        "]}]\n"
    )
    html = f"<script>self.__next_f.push([1,{json.dumps(flight)}])</script>"
    res = decode_product(
        html,
        page_title="Pro Keyboard",
        url="https://next.example.com/p/pro-keyboard?sku=KB-WHT",
        domain="next.example.com",
    )
    assert res is not None
    assert res.sku == "KB-WHT"
    assert res.price == 139.99
    assert res.image_url == "https://cdn.example.com/kb-wht.jpg"
