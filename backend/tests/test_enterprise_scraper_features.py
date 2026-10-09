import json
import pytest
import pytest_asyncio
from unittest.mock import patch, AsyncMock
from bs4 import BeautifulSoup

from app.scraper.enterprise_pdp_matrix import EnterprisePdpMatrixExtractor, ProductMatrixResult
from app.scraper.geo_inventory_resolver import GeoInventoryResolver
from app.scraper.volume_tier_pricing import VolumeTierPricingExtractor
from app.scraper.bot_evasion_vault import BotEvasionVault
from app.scraper.enterprise_mobile_resolvers import EnterpriseMobileResolvers
from app.services.scraper_sse_stream import scraper_event_bus
from app.scraper.base_parser import ScrapedData


def test_enterprise_matrix_shopify_json():
    shopify_html = """
    <html>
    <head><title>Test Shopify Store</title></head>
    <body>
        <script id="ProductJson-product-template" type="application/json">
        {
            "id": 88472910,
            "title": "Ultra Performance Running Shoe",
            "variants": [
                {
                    "id": 401,
                    "sku": "RUN-BLK-10",
                    "title": "Black / 10",
                    "price": 12000,
                    "compare_at_price": 14000,
                    "available": true,
                    "option1": "Black",
                    "option2": "10",
                    "featured_image": {"src": "https://cdn.shopify.com/s/files/run_black.jpg"}
                },
                {
                    "id": 402,
                    "sku": "RUN-WHT-11",
                    "title": "White / 11",
                    "price": 11500,
                    "compare_at_price": 14000,
                    "available": false,
                    "option1": "White",
                    "option2": "11",
                    "featured_image": {"src": "https://cdn.shopify.com/s/files/run_white.jpg"}
                }
            ]
        }
        </script>
    </body>
    </html>
    """
    matrix = EnterprisePdpMatrixExtractor.extract_matrix(shopify_html, "https://example-shop.com/products/running-shoe")
    assert matrix is not None
    assert matrix.product_title == "Ultra Performance Running Shoe"
    assert matrix.total_variants == 2
    assert matrix.in_stock_variants == 1
    assert matrix.min_price == 115.0
    assert matrix.max_price == 120.0
    assert len(matrix.variants) == 2
    assert matrix.variants[0].sku == "RUN-BLK-10"
    assert matrix.variants[0].in_stock is True
    assert matrix.variants[1].in_stock is False


def test_enterprise_matrix_woocommerce_variations():
    variations_data = [
        {
            "variation_id": 901,
            "sku": "WOO-SM",
            "display_price": 49.99,
            "display_regular_price": 59.99,
            "is_in_stock": True,
            "attributes": {"attribute_pa_size": "Small"},
            "image": {"url": "https://woo.local/img_sm.jpg"}
        },
        {
            "variation_id": 902,
            "sku": "WOO-LG",
            "display_price": 54.99,
            "display_regular_price": 59.99,
            "is_in_stock": True,
            "attributes": {"attribute_pa_size": "Large"},
            "image": {"url": "https://woo.local/img_lg.jpg"}
        }
    ]
    woo_html = f"""
    <html>
    <body>
        <h1 class="product_title">WooCommerce Cotton Hoodie</h1>
        <form class="variations_form" data-product_variations='{json.dumps(variations_data)}'>
        </form>
    </body>
    </html>
    """
    matrix = EnterprisePdpMatrixExtractor.extract_matrix(woo_html, "https://woo-store.com/product/cotton-hoodie")
    assert matrix is not None
    assert matrix.product_title == "WooCommerce Cotton Hoodie"
    assert matrix.total_variants == 2
    assert matrix.min_price == 49.99
    assert matrix.max_price == 54.99
    assert matrix.variants[0].sku == "WOO-SM"
    assert matrix.variants[1].sku == "WOO-LG"


def test_enterprise_matrix_schema_org_has_variant():
    schema_html = """
    <html>
    <head>
        <script type="application/ld+json">
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Flagship Acoustic Headphones",
            "hasVariant": [
                {
                    "@type": "Product",
                    "sku": "HEAD-SILVER",
                    "name": "Silver Edition",
                    "offers": {
                        "@type": "Offer",
                        "price": 349.99,
                        "priceCurrency": "USD",
                        "availability": "https://schema.org/InStock"
                    }
                },
                {
                    "@type": "Product",
                    "sku": "HEAD-MIDNIGHT",
                    "name": "Midnight Edition",
                    "offers": {
                        "@type": "Offer",
                        "price": 379.99,
                        "priceCurrency": "USD",
                        "availability": "https://schema.org/OutOfStock"
                    }
                }
            ]
        }
        </script>
    </head>
    <body><h1>Flagship Acoustic Headphones</h1></body>
    </html>
    """
    matrix = EnterprisePdpMatrixExtractor.extract_matrix(schema_html, "https://audiostore.com/flagship-headphones")
    assert matrix is not None
    assert matrix.total_variants == 2
    assert matrix.in_stock_variants == 1
    assert matrix.min_price == 349.99
    assert matrix.max_price == 379.99


def test_geo_inventory_headers_and_cookies():
    # Walmart
    wm = GeoInventoryResolver.get_geo_headers_and_cookies("walmart.com", "90210")
    assert wm["cookies"]["postalCode"] == "90210"

    # Target
    tgt = GeoInventoryResolver.get_geo_headers_and_cookies("target.com", "10001", store_id="3991")
    assert tgt["cookies"]["guest_zip"] == "10001"
    assert tgt["cookies"]["preferred_store_id"] == "3991"

    # Best Buy
    bby = GeoInventoryResolver.get_geo_headers_and_cookies("bestbuy.com", "98101")
    assert "98101" in bby["cookies"]["zipCode"]

    # Reliance Digital (Indian PIN code)
    rel = GeoInventoryResolver.get_geo_headers_and_cookies("reliancedigital.in", "560001")
    assert rel["headers"]["x-pincode"] == "560001"
    assert rel["cookies"]["pincode"] == "560001"


def test_geo_inventory_fulfillment_parsing():
    html = """
    <html>
    <body>
        <div data-test="product-price">$199.99</div>
        <div class="store-pickup">
            <span>Store pickup today at Downtown Metro store. Ready in 2 hours.</span>
        </div>
        <div data-test="shipping">
            <span>Standard delivery: Arrives Friday, Oct 10 with free shipping.</span>
        </div>
    </body>
    </html>
    """
    quote = GeoInventoryResolver.parse_geo_fulfillment(html, "https://bestbuy.com/item/123", postal_code="94102")
    assert quote is not None
    assert quote.effective_price == 199.99
    assert quote.in_stock_for_pickup is True
    assert quote.in_stock_for_delivery is True
    assert len(quote.fulfillment_options) >= 2

    types = [f.fulfillment_type for f in quote.fulfillment_options]
    assert "STORE_PICKUP" in types
    assert "SHIPPING" in types


def test_volume_tier_pricing_extraction():
    html = """
    <html>
    <body>
        <div class="bulk-pricing">
            <table>
                <tr class="tier-row"><td>1 - 4</td><td>$49.99</td></tr>
                <tr class="tier-row"><td>5 - 9</td><td>$44.99</td></tr>
                <tr class="tier-row"><td>10+</td><td>$39.99</td></tr>
            </table>
        </div>
        <div>Minimum Order Quantity: 1</div>
    </body>
    </html>
    """
    soup = BeautifulSoup(html, "lxml")
    profile = VolumeTierPricingExtractor.extract_profile(soup, html, currency="USD")
    assert profile.has_volume_pricing is True
    assert len(profile.tiers) == 3
    assert profile.tiers[0].min_quantity == 1
    assert profile.tiers[0].unit_price == 49.99
    assert profile.tiers[1].min_quantity == 5
    assert profile.tiers[1].unit_price == 44.99
    assert profile.tiers[1].savings_percent == 10.0
    assert profile.tiers[2].min_quantity == 10
    assert profile.tiers[2].unit_price == 39.99
    assert profile.tiers[2].savings_percent == 20.0


def test_map_concealment_detection():
    html = """
    <html>
    <body>
        <h1>Premium OLED Television</h1>
        <div class="price-box">
            <span class="map-notice">Add to cart to see price</span>
        </div>
    </body>
    </html>
    """
    soup = BeautifulSoup(html, "lxml")
    profile = VolumeTierPricingExtractor.extract_profile(soup, html)
    assert profile.requires_cart_for_price is True
    assert profile.cart_trigger_message is not None
    assert "add to cart to see price" in profile.cart_trigger_message.lower()


def test_bot_evasion_vault_client_hints():
    hints = BotEvasionVault.get_client_hints_headers("https://www.target.com", os_type="windows")
    assert "User-Agent" in hints
    assert "Sec-Ch-Ua" in hints
    assert "Sec-Ch-Ua-Platform" in hints
    assert hints["Sec-Ch-Ua-Mobile"] == "?0"
    assert hints["Sec-Fetch-Mode"] == "navigate"


def test_bot_evasion_challenge_classifier():
    # Cloudflare Turnstile
    cf_res = BotEvasionVault.classify_anti_bot_challenge(
        status_code=403,
        headers={"cf-mitigated": "challenge", "cf-ray": "8939a2b7f"},
        body_text="<html>Just a moment... Enable JavaScript and cookies to continue.</html>"
    )
    assert cf_res is not None
    assert cf_res[0] == "CLOUDFLARE_TURNSTILE"

    # Datadome
    dd_res = BotEvasionVault.classify_anti_bot_challenge(
        status_code=403,
        headers={"x-datadome": "protected"},
        body_text="<html><script src='https://ct.datadome.js'></script></html>"
    )
    assert dd_res is not None
    assert dd_res[0] == "DATADOME"

    # Kasada
    kas_res = BotEvasionVault.classify_anti_bot_challenge(
        status_code=429,
        headers={},
        body_text="<html><script src='/149e9513-01fa-4fb0-a84e-568686141418/ips.js'></script></html>"
    )
    assert kas_res is not None
    assert kas_res[0] == "KASADA"

    # Akamai
    ak_res = BotEvasionVault.classify_anti_bot_challenge(
        status_code=403,
        headers={"server": "AkamaiGHost", "akamai-grn": "0.1234"},
        body_text="<html>Access Denied: You don't have permission to access.</html>"
    )
    assert ak_res is not None
    assert ak_res[0] == "AKAMAI_BOT_MANAGER"


@pytest.mark.asyncio
async def test_scraper_event_bus_broadcast():
    q = await scraper_event_bus.subscribe()
    try:
        test_payload = {
            "product_id": 9999,
            "product_title": "Enterprise Test Item",
            "price": 149.99,
            "currency": "USD"
        }
        await scraper_event_bus.publish("price_update", test_payload)

        msg = await q.get()
        assert "event: price_update" in msg
        assert "Enterprise Test Item" in msg
        assert "149.99" in msg
    finally:
        await scraper_event_bus.unsubscribe(q)


@pytest.mark.asyncio
async def test_scraper_matrix_gateway_api(client, auth_headers):
    from app.scraper.enterprise_pdp_matrix import ProductVariantItem
    mock_matrix = ProductMatrixResult(
        product_title="API Matrix Test Shoe",
        base_url="https://example.com/shoe",
        store_domain="example.com",
        currency="USD",
        total_variants=2,
        in_stock_variants=2,
        min_price=80.0,
        max_price=90.0,
        options_summary={"Size": ["9", "10"]},
        variants=[
            ProductVariantItem(
                variant_id="V1",
                sku="SHOE-9",
                title="Size 9",
                price=80.0,
                in_stock=True
            ),
            ProductVariantItem(
                variant_id="V2",
                sku="SHOE-10",
                title="Size 10",
                price=90.0,
                in_stock=True
            ),
        ]
    )

    with patch.object(EnterprisePdpMatrixExtractor, "extract_matrix", return_value=mock_matrix), \
         patch("app.api.scraper_gateway.is_safe_url_host_async", return_value=True), \
         patch("app.scraper.cascade.ScraperCascade.scrape", new_callable=AsyncMock) as mock_scrape:
        mock_scrape.return_value = (
            ScrapedData(title="API Matrix Test Shoe", price=80.0, in_stock=True),
            "L1_FAST_HTTP"
        )

        resp = await client.post(
            "/api/v1/scraper/matrix",
            headers=auth_headers,
            json={"url": "https://example.com/shoe", "target_currency": "USD"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["product_title"] == "API Matrix Test Shoe"
        assert data["total_variants"] == 2


@pytest.mark.asyncio
async def test_scraper_geo_quote_gateway_api(client, auth_headers):
    from app.scraper.geo_inventory_resolver import GeoInventoryQuote, FulfillmentOption

    mock_quote = GeoInventoryQuote(
        url="https://walmart.com/ip/5548291",
        store_domain="walmart.com",
        postal_code="75001",
        effective_price=39.98,
        currency="USD",
        in_stock_for_delivery=True,
        in_stock_for_pickup=True,
        nearest_pickup_store="Dallas Supercenter",
        fulfillment_options=[
            FulfillmentOption(
                fulfillment_type="STORE_PICKUP",
                is_available=True,
                estimated_arrival="Today",
                cost=0.0,
                store_name="Dallas Supercenter"
            )
        ]
    )

    with patch.object(GeoInventoryResolver, "resolve_fulfillment", new_callable=AsyncMock, return_value=mock_quote), \
         patch("app.api.scraper_gateway.is_safe_url_host_async", return_value=True):
        resp = await client.post(
            "/api/v1/scraper/geo-quote",
            headers=auth_headers,
            json={"url": "https://walmart.com/ip/5548291", "postal_code": "75001"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["postal_code"] == "75001"
        assert data["nearest_pickup_store"] == "Dallas Supercenter"
        assert data["effective_price"] == 39.98


def test_semantic_buybox_graph_extraction():
    from app.scraper.semantic_buybox_engine import SemanticBuyBoxGraphEngine

    sample_html = """
    <html>
    <body>
        <h1>Anker Soundcore Space Q45 Headphones</h1>
        <div class="buybox-panel">
            <div class="price-block">
                <del class="was-price">$149.99</del>
                <span data-test="price" class="current-sale-price">$99.99</span>
            </div>
            <div class="actions">
                <button type="submit" class="btn-primary">Add to Cart</button>
            </div>
        </div>
        <div class="recommendations">
            <span class="other-price">$19.99</span>
        </div>
    </body>
    </html>
    """
    res = SemanticBuyBoxGraphEngine.extract_buybox(sample_html, "https://example.com/anker-q45")
    assert res is not None
    assert res.title == "Anker Soundcore Space Q45 Headphones"
    assert res.price == 99.99
    assert res.original_price == 149.99
    assert res.currency == "USD"
    assert res.in_stock is True
    assert res.confidence_score >= 0.8
    assert res.graph_tree_distance <= 4
    assert res.cta_label is not None
    assert "add to cart" in res.cta_label.lower()


def test_buybox_marketplace_seller_and_offers():
    from app.scraper.buybox_marketplace_engine import BuyBoxMarketplaceEngine

    sample_html = """
    <html>
    <body>
        <div id="tabular-buybox">
            <span>Ships from: Amazon.com</span>
            <span>Sold by: AnkerDirect Official</span>
            <span>98% positive over past 12 months (14,290 ratings)</span>
        </div>
        <div id="aod-offer">
            <span class="seller-name">AudioWorld Store</span>
            <span class="price">$104.99</span>
            <span>Condition: Used - Like New</span>
        </div>
        <div id="aod-offer">
            <span class="seller-name">Warehouse Deals</span>
            <span class="price">$89.99</span>
            <span>Condition: Refurbished</span>
        </div>
    </body>
    </html>
    """
    rep = BuyBoxMarketplaceEngine.extract_buybox_report(sample_html, "https://amazon.com/dp/B0B5VHRX7F")
    assert rep.buybox_winner_name == "AnkerDirect Official"
    assert rep.ships_from == "Amazon.com"
    assert rep.fulfillment_model == "FULFILLED_BY_RETAILER"
    assert rep.seller_positive_rating == 98.0
    assert rep.seller_total_ratings == 14290
    assert len(rep.competing_offers) == 2
    assert rep.competing_offers[0].seller_name == "AudioWorld Store"
    assert rep.competing_offers[0].price == 104.99


def test_promotion_stacking_clip_coupon():
    from app.scraper.promotion_stacking_engine import PromotionStackingEngine

    html = """
    <html>
    <body>
        <div class="couponBadge">
            <span class="coupon-text">Save $20.00 with coupon</span>
        </div>
    </body>
    </html>
    """
    breakdown = PromotionStackingEngine.evaluate_promotions(
        html=html,
        base_price=120.0,
        shipping_cost=5.00,
        currency="USD"
    )
    assert breakdown.has_active_promotion is True
    assert breakdown.coupon_type == "CLIP_COUPON"
    assert breakdown.discount_amount == 20.0
    assert breakdown.net_effective_price == 100.0
    assert breakdown.shipping_cost == 5.00
    assert breakdown.true_landed_price == 105.0


def test_promotion_stacking_promo_code():
    from app.scraper.promotion_stacking_engine import PromotionStackingEngine

    html = """
    <html>
    <body>
        <div class="promo-banner">
            <span>Use code SAVE15 for 15% off at checkout</span>
        </div>
    </body>
    </html>
    """
    breakdown = PromotionStackingEngine.evaluate_promotions(
        html=html,
        base_price=200.0,
        shipping_cost=0.0,
        currency="USD"
    )
    assert breakdown.has_active_promotion is True
    assert breakdown.coupon_code == "SAVE15"
    assert breakdown.discount_percent == 15.0
    assert breakdown.discount_amount == 30.0
    assert breakdown.net_effective_price == 170.0
    assert breakdown.true_landed_price == 170.0


@pytest.mark.asyncio
async def test_scraper_buybox_gateway_api(client, auth_headers):
    from app.scraper.semantic_buybox_engine import SemanticBuyBoxResult
    from app.scraper.buybox_marketplace_engine import BuyBoxIntelligenceReport
    from app.scraper.promotion_stacking_engine import PromotionalBreakdown

    mock_semantic = SemanticBuyBoxResult(
        title="Institutional BuyBox Pro",
        price=199.99,
        original_price=249.99,
        currency="USD",
        in_stock=True,
        confidence_score=0.95,
        graph_tree_distance=2,
        cta_label="Add to Cart"
    )

    with patch("app.scraper.semantic_buybox_engine.SemanticBuyBoxGraphEngine.extract_buybox", return_value=mock_semantic), \
         patch("app.api.scraper_gateway.is_safe_url_host_async", return_value=True), \
         patch("app.scraper.cascade.ScraperCascade.scrape", new_callable=AsyncMock) as mock_scrape:
        mock_scrape.return_value = (
            ScrapedData(title="Institutional BuyBox Pro", price=199.99, in_stock=True),
            "L1_FAST_HTTP"
        )

        resp = await client.post(
            "/api/v1/scraper/buybox",
            headers=auth_headers,
            json={"url": "https://example.com/product/123", "target_currency": "USD"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["product_title"] == "Institutional BuyBox Pro"
        assert data["base_price"] == 199.99
        assert "buybox_winner" in data
        assert "promotion_and_landed_pricing" in data


@pytest.mark.asyncio
async def test_scraper_autonoma_gateway_api(client, auth_headers):
    with patch("app.api.scraper_gateway.is_safe_url_host_async", return_value=True), \
         patch("app.scraper.cascade.ScraperCascade.scrape", new_callable=AsyncMock) as mock_scrape:
        mock_scrape.return_value = (
            ScrapedData(title="Master Autonoma Gear", price=299.00, in_stock=True, store_domain="gear.com"),
            "L1_FAST_HTTP"
        )

        resp = await client.post(
            "/api/v1/scraper/autonoma",
            headers=auth_headers,
            json={"url": "https://gear.com/product/master", "postal_code": "90210", "target_currency": "USD"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["store"] == "gear.com"
        assert data["pricing"]["base_price"] == 299.00
        assert "variant_combinatorics" in data
        assert "hyper_local_fulfillment" in data
        assert "buybox_and_marketplace" in data
        assert "provenance" in data

