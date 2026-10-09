"""
test_cross_store_arbitrage.py — Comprehensive Test Suite for Institutional Arbitrage,
TLS Adaptive Fingerprint Rotation, Entity Disambiguation, and Price Velocity Dynamics.
"""

import pytest
import time
from unittest.mock import patch, AsyncMock
from app.services.cross_store_arbitrage import detect_cross_store_arbitrage
from app.scraper.adaptive_fingerprint_rotator import AdaptiveFingerprintRotator, SUPPORTED_PROFILES
from app.scraper.cross_store_entity_disambiguator import (
    CrossStoreEntityDisambiguator,
    ConditionTier,
    DisambiguatedEntity,
    ProductEquivalenceReport
)
from app.scraper.price_velocity_engine import (
    PriceVelocityEngine,
    VelocityTrend,
    PriceVelocityMetrics,
    PriceAnomalyReport,
    TrueLandedPriceReport
)
from app.scraper.base_parser import ScrapedData


# ============================================================================
# 1. Legacy Cross-Store Arbitrage Service Tests
# ============================================================================

def test_cross_store_arbitrage_detection():
    listings = [
        {"store_name": "Best Buy", "current_price": 139.99, "currency": "USD", "url": "https://bestbuy.com/p1", "in_stock": True},
        {"store_name": "Amazon", "current_price": 179.99, "currency": "USD", "url": "https://amazon.com/p1", "in_stock": True},
        {"store_name": "Target", "current_price": 169.99, "currency": "USD", "url": "https://target.com/p1", "in_stock": True}
    ]

    arb = detect_cross_store_arbitrage(
        product_title="Apple AirPods Pro 2",
        listings=listings,
        user_currency="USD"
    )

    assert arb is not None
    assert arb["has_arbitrage"] is True
    assert arb["lowest_price"] == 139.99
    assert arb["lowest_store"] == "Best Buy"
    assert arb["max_savings_amount"] == 40.0
    assert "cheaper at Best Buy vs Amazon" in arb["headline"]


def test_cross_store_arbitrage_no_gap():
    listings = [
        {"store_name": "Best Buy", "current_price": 149.99, "currency": "USD", "url": "https://bestbuy.com/p1", "in_stock": True},
        {"store_name": "Amazon", "current_price": 150.00, "currency": "USD", "url": "https://amazon.com/p1", "in_stock": True}
    ]

    arb = detect_cross_store_arbitrage(
        product_title="Apple AirPods Pro 2",
        listings=listings,
        user_currency="USD",
        min_savings_amount=5.0
    )

    assert arb is None


# ============================================================================
# 2. Adaptive TLS Fingerprint Rotator Unit Tests
# ============================================================================

def test_adaptive_fingerprint_rotator_preference_and_penalization():
    domain = "walmart.com"
    # Walmart prefers safari17_0
    initial_profile = AdaptiveFingerprintRotator.get_optimal_profile(domain)
    assert initial_profile == "safari17_0"

    # Simulate 3 consecutive 403 / challenges on safari17_0
    for _ in range(3):
        AdaptiveFingerprintRotator.record_outcome(domain, "safari17_0", status_code=403, is_challenge=True)

    # Next profile selected should NOT be safari17_0 because consecutive_failures >= 3
    new_profile = AdaptiveFingerprintRotator.get_optimal_profile(domain)
    assert new_profile != "safari17_0"
    assert new_profile in SUPPORTED_PROFILES

    # Telemetry should reflect the challenge counts
    telemetry = AdaptiveFingerprintRotator.get_domain_telemetry(domain)
    assert telemetry["domain"] == "walmart.com"
    assert telemetry["profiles"]["safari17_0"]["failure_count"] >= 3
    assert telemetry["profiles"]["safari17_0"]["challenge_count"] >= 3

    # Reset with a successful response
    AdaptiveFingerprintRotator.record_outcome(domain, "safari17_0", status_code=200, is_challenge=False)
    assert AdaptiveFingerprintRotator._domain_history["walmart.com"]["safari17_0"].consecutive_failures == 0


def test_adaptive_fingerprint_rotator_unknown_domain():
    domain = "unregistered-boutique.org"
    prof = AdaptiveFingerprintRotator.get_optimal_profile(domain)
    assert prof in SUPPORTED_PROFILES
    AdaptiveFingerprintRotator.record_outcome(domain, prof, status_code=200)
    telem = AdaptiveFingerprintRotator.get_domain_telemetry(domain)
    assert telem["profiles"][prof]["success_count"] == 1


# ============================================================================
# 3. Cross-Store Entity Disambiguator Tests
# ============================================================================

def test_disambiguator_brand_and_condition_extraction():
    # Apple New
    e1 = CrossStoreEntityDisambiguator.disambiguate("Apple iPhone 15 Pro 128GB Natural Titanium Unlocked")
    assert e1.brand == "apple"
    assert e1.condition == ConditionTier.NEW
    assert e1.storage_capacity == "128GB"
    assert e1.color == "Natural Titanium"
    assert e1.is_bundle is False

    # Apple Refurbished
    e2 = CrossStoreEntityDisambiguator.disambiguate("Restored Apple iPhone 15 Pro (Grade A Refurbished) 128GB - Natural Titanium")
    assert e2.brand == "apple"
    assert e2.condition == ConditionTier.REFURBISHED
    assert e2.storage_capacity == "128GB"

    # Open Box
    e3 = CrossStoreEntityDisambiguator.disambiguate("Sony WH-1000XM5 Wireless Headphones Black - Open Box")
    assert e3.brand == "sony"
    assert e3.condition == ConditionTier.OPEN_BOX
    assert e3.color == "Black"

    # Pre-Owned / Used
    e4 = CrossStoreEntityDisambiguator.disambiguate("Nintendo Switch OLED Console White Pre-Owned")
    assert e4.brand == "nintendo"
    assert e4.condition == ConditionTier.USED


def test_disambiguator_ram_vs_storage_and_bundles():
    title = "Dell XPS 15 Laptop Intel i9 32GB RAM 1TB SSD Space Gray + Sleeve Case Bundle"
    entity = CrossStoreEntityDisambiguator.disambiguate(title)

    assert entity.brand == "dell"
    assert entity.ram_capacity == "32GB"
    assert entity.storage_capacity == "1TB"
    assert entity.is_bundle is True
    assert len(entity.canonical_sku_hash) == 16


def test_disambiguator_pairwise_equivalence_and_mismatch():
    listing_a = CrossStoreEntityDisambiguator.disambiguate("Sony WH-1000XM5 Wireless Noise-Canceling Headphones - Black")
    listing_b = CrossStoreEntityDisambiguator.disambiguate("Sony - WH-1000XM5 Wireless Noise-Cancelling Over-the-Ear Headphones - Black")
    listing_c = CrossStoreEntityDisambiguator.disambiguate("Refurbished Sony WH-1000XM5 Headphones - Black")
    listing_d = CrossStoreEntityDisambiguator.disambiguate("Bose QuietComfort 45 Bluetooth Headphones - Black")

    # A vs B: Equivalent identical products
    rep_ab = CrossStoreEntityDisambiguator.compare_entities(listing_a, listing_b)
    assert rep_ab.is_equivalent is True
    assert rep_ab.similarity_score >= 0.85
    assert rep_ab.condition_match is True

    # A vs C: Condition mismatch (New vs Refurbished)
    rep_ac = CrossStoreEntityDisambiguator.compare_entities(listing_a, listing_c)
    assert rep_ac.is_equivalent is False
    assert rep_ac.condition_match is False
    assert any("CONDITION_MISMATCH" in m for m in rep_ac.mismatch_reasons)

    # A vs D: Brand & Model mismatch (Sony vs Bose)
    rep_ad = CrossStoreEntityDisambiguator.compare_entities(listing_a, listing_d)
    assert rep_ad.is_equivalent is False
    assert rep_ad.brand_match is False


# ============================================================================
# 4. Price Velocity & Algorithmic Anomaly Engine Tests
# ============================================================================

def test_price_velocity_metrics_and_trends():
    now = time.time()
    # History with a sharp 30% drop over the last 12 hours
    history = [
        (now - 86400, 100.0),
        (now - 43200, 100.0),
        (now - 14400, 70.0),
    ]
    metrics = PriceVelocityEngine.compute_velocity(price_history=history, current_price=70.0)

    assert metrics.change_percent_24h == -30.0
    assert metrics.change_amount_24h == -30.0
    assert metrics.trend == VelocityTrend.FLASH_CRASH
    assert metrics.historical_min == 70.0
    assert metrics.historical_max == 100.0
    assert metrics.volatility_index > 0.15


def test_price_anomaly_and_deceptive_markdown():
    now = time.time()
    history = [
        (now - 86400 * 5, 200.0),
        (now - 86400 * 4, 195.0),
        (now - 86400 * 3, 205.0),
        (now - 86400 * 2, 200.0),
        (now - 86400 * 1, 198.0),
    ]

    # Flash Crash / Error drop from $200 down to $19 (90% drop)
    anomaly_rep = PriceVelocityEngine.detect_anomalies(
        current_price=19.0,
        original_mrp=200.0,
        price_history=history
    )
    assert anomaly_rep.is_anomaly is True
    assert anomaly_rep.anomaly_type == "ALGORITHMIC_CRASH"
    assert anomaly_rep.z_score < -2.5

    # Deceptive Discount (Claimed MSRP $350 when product never exceeded $205 in recent history)
    deceptive_rep = PriceVelocityEngine.detect_anomalies(
        current_price=190.0,
        original_mrp=350.0,
        price_history=history
    )
    assert deceptive_rep.is_anomaly is True
    assert deceptive_rep.anomaly_type == "ARTIFICIALLY_INFLATED_MSRP"
    assert "Deceptive discount detected" in (deceptive_rep.warning_message or "")


def test_true_landed_price_calculation():
    # Base $100 + $10 shipping - $15 coupon - $5 tier discount = $90 Net Landed
    landed = PriceVelocityEngine.calculate_landed_price(
        base_price=100.0,
        shipping_cost=10.0,
        coupon_discount=15.0,
        volume_tier_discount=5.0,
        original_mrp=120.0,
        currency="USD"
    )

    assert landed.base_price == 100.0
    assert landed.shipping_cost == 10.0
    assert landed.coupon_discount == 15.0
    assert landed.volume_tier_discount == 5.0
    assert landed.net_landed_price == 90.0
    assert landed.savings_vs_mrp == 30.0 # 120 - 90
    assert landed.savings_percent == 25.0


# ============================================================================
# 5. API Integration Test for POST /api/v1/scraper/arbitrage (Rule 5 Compliant)
# ============================================================================

@pytest.mark.asyncio
async def test_scraper_arbitrage_api_validation(client, auth_headers):
    # Less than 2 URLs raises 422 schema validation error
    resp = await client.post(
        "/api/v1/scraper/arbitrage",
        headers=auth_headers,
        json={"urls": ["https://amazon.com/dp/B012345678"], "target_currency": "USD"}
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_scraper_arbitrage_api_success(client, auth_headers):
    # Mock ScraperCascade.scrape to return distinct competitive prices for 3 URLs
    mock_responses = {
        "https://bestbuy.com/site/apple-iphone-15/123.p": ScrapedData(
            title="Apple iPhone 15 128GB Black",
            price=729.99,
            original_price=799.99,
            currency="USD",
            in_stock=True,
            shipping_cost=0.0,
            store_domain="bestbuy.com"
        ),
        "https://amazon.com/dp/B0C9X12345": ScrapedData(
            title="Apple iPhone 15 (128 GB) - Black",
            price=799.99,
            original_price=799.99,
            currency="USD",
            in_stock=True,
            shipping_cost=0.0,
            store_domain="amazon.com"
        ),
        "https://walmart.com/ip/apple-iphone-15/987654": ScrapedData(
            title="Restored Apple iPhone 15 128GB Black Refurbished",
            price=649.99,
            original_price=799.99,
            currency="USD",
            in_stock=True,
            shipping_cost=5.0,
            store_domain="walmart.com"
        )
    }

    async def mock_scrape_side_effect(url: str, *args, **kwargs):
        data = mock_responses.get(url)
        return (data, "L1_FAST_HTTP")

    with patch("app.api.scraper_gateway.is_safe_url_host_async", return_value=True), \
         patch("app.scraper.cascade.ScraperCascade.scrape", new_callable=AsyncMock) as mock_scrape:
        mock_scrape.side_effect = mock_scrape_side_effect

        urls = list(mock_responses.keys())
        resp = await client.post(
            "/api/v1/scraper/arbitrage",
            headers=auth_headers,
            json={"urls": urls, "target_currency": "USD"}
        )

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["status"] == "success"
        assert payload["target_currency"] == "USD"

        summary = payload["arbitrage_summary"]
        assert summary["comparison_count"] == 3
        # Lowest net landed price should be Walmart at 649.99 + 5.0 shipping = 654.99
        assert summary["best_store"] == "walmart.com"
        assert summary["lowest_net_landed_price"] == 654.99
        assert summary["highest_net_landed_price"] == 799.99
        assert summary["absolute_spread"] == round(799.99 - 654.99, 2)
        assert summary["arbitrage_grade"] == "STRONG_ARBITRAGE"

        # Condition consistency should detect the Refurbished Walmart listing vs New Best Buy/Amazon
        assert summary["condition_consistency"] == "MIXED_CONDITIONS"
        assert any("Condition divergence" in w for w in summary["mismatch_warnings"])

        # Competitor matrix verification
        matrix = payload["competitor_matrix"]
        assert len(matrix) == 3
        winner_entry = next(m for m in matrix if m["is_winner"])
        assert winner_entry["store"] == "walmart.com"
        assert winner_entry["net_landed_price"] == 654.99
        assert winner_entry["disambiguated"]["condition"] == "REFURBISHED"
