import pytest
from app.services.ghost_pricing import analyze_ghost_pricing
from app.services.price_match import generate_price_match_dossier
from app.services.geo_arbitrage import calculate_geo_arbitrage
from app.services.spec_intelligence import extract_spec_intelligence
from app.services.depreciation import calculate_tco_and_depreciation


def test_ghost_pricing_analysis():
    res = analyze_ghost_pricing(
        product_title="Sony WH-1000XM5 Wireless Headphones",
        base_price=399.99,
        currency="USD",
        store_name="Best Buy",
        pdp_url="https://www.bestbuy.com/site/sony-wh-1000xm5"
    )
    assert res is not None
    assert "personas" in res
    assert len(res["personas"]) == 4
    assert res["lowest_price"] <= res["base_price"] or res["lowest_price"] > 0
    assert any(p["is_lowest"] for p in res["personas"])


def test_price_match_dossier_generation():
    listings = [
        {"store_name": "Best Buy", "store_domain": "bestbuy.com", "converted_price": 499.99, "url": "https://bestbuy.com/p1"},
        {"store_name": "Amazon", "store_domain": "amazon.com", "converted_price": 449.99, "url": "https://amazon.com/p1"},
        {"store_name": "Target", "store_domain": "target.com", "converted_price": 479.99, "url": "https://target.com/p1"}
    ]
    dossier = generate_price_match_dossier(
        product_title="Apple iPad Air M2 11-inch",
        brand="Apple",
        model_or_sku="MU9D3LL/A",
        listings=listings,
        user_currency="USD"
    )
    assert dossier["is_eligible"] is True
    assert dossier["total_claims_found"] >= 1
    assert dossier["best_savings_amount"] == 50.0 # 499.99 - 449.99
    assert "claim_script" in dossier["primary_claim"]
    assert "MU9D3LL/A" in dossier["primary_claim"]["claim_script"] or "Apple" in dossier["primary_claim"]["claim_script"]


def test_price_match_rejects_stale_and_anomalous_listings():
    """Stale, out of stock, and anomalous listings must not be cited in price match claims."""
    listings = [
        {"store_name": "Best Buy", "store_domain": "bestbuy.com", "converted_price": 499.99, "url": "https://bestbuy.com/p1", "data_source": "scraped_live", "in_stock": True},
        {"store_name": "Amazon", "store_domain": "amazon.com", "converted_price": 299.99, "url": "https://amazon.com/p1", "data_source": "stale", "in_stock": True}, # Stale
        {"store_name": "Target", "store_domain": "target.com", "converted_price": 199.99, "url": "https://target.com/p1", "data_source": "flagged_anomaly", "in_stock": True}, # Anomaly
        {"store_name": "Walmart", "store_domain": "walmart.com", "converted_price": 349.99, "url": "https://walmart.com/p1", "data_source": "scraped_live", "in_stock": False} # Out of stock
    ]
    dossier = generate_price_match_dossier(
        product_title="Apple iPad Air M2 11-inch",
        brand="Apple",
        model_or_sku="MU9D3LL/A",
        listings=listings,
        user_currency="USD"
    )
    # Only 1 valid live listing remains (Best Buy), so is_eligible must be False
    assert dossier["is_eligible"] is False
    assert len(dossier["all_claims"]) == 0


def test_geo_arbitrage_calculation():
    res = calculate_geo_arbitrage(
        product_title="Sony Alpha 7 IV Mirrorless Camera",
        base_price_usd=2498.0,
        user_currency="USD",
        category="Cameras"
    )
    assert res is not None
    assert "markets" in res
    assert len(res["markets"]) >= 7
    # Check Japan market exists
    jp_market = next(m for m in res["markets"] if m["country_code"] == "JP")
    assert jp_market["currency"] == "JPY"
    assert jp_market["vat_refund"] > 0


def test_spec_intelligence_extraction():
    res = extract_spec_intelligence(
        product_title="Samsung 990 PRO 2TB PCIe 4.0 NVMe M.2 SSD",
        price=169.99,
        currency="USD",
        category="Storage",
        description="2048 GB V-NAND TLC technology"
    )
    assert res is not None
    assert "unit_metrics" in res
    assert len(res["unit_metrics"]) >= 1
    storage_metric = res["unit_metrics"][0]
    assert storage_metric["unit"] == "$ / GB"
    assert storage_metric["raw_value"] < 0.15 # < $0.15/GB


def test_depreciation_tco_calculation():
    res = calculate_tco_and_depreciation(
        product_title="Apple MacBook Pro 16 M3 Max",
        brand="Apple",
        price=3499.00,
        currency="USD",
        category="Laptops"
    )
    assert res is not None
    assert res["category_model"] == "Apple Ecosystem Premium Retention"
    assert len(res["timeline"]) == 7
    assert res["optimal_exit_month"] == 22
    assert res["one_year_resale_value"] > 2000.0
