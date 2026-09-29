"""
test_variant_matrix.py — Unit Tests for Multi-Variant Extraction & Pricing Matrix.
"""

import pytest
from app.services.variant_matrix import extract_variant_attributes, compute_variant_matrix


def test_extract_variant_attributes():
    t1 = "Apple MacBook Air 15-inch M3 16GB RAM 512GB SSD - Midnight"
    attrs1 = extract_variant_attributes(t1)
    assert attrs1.get("capacity") == "512GB"
    assert attrs1.get("ram") == "16GB RAM"
    assert attrs1.get("color") == "Midnight"

    t2 = "Nike Dunk Low Retro Men Shoes Size 10.5 US White Black"
    attrs2 = extract_variant_attributes(t2)
    assert attrs2.get("size") == "US 10.5"


def test_compute_variant_matrix():
    listings = [
        {"title": "iPhone 16 Pro 128GB Desert Titanium", "price": 999.0, "store_name": "Apple", "url": "https://apple.com"},
        {"title": "iPhone 16 Pro 256GB Desert Titanium", "price": 1099.0, "store_name": "Best Buy", "url": "https://bestbuy.com"},
        {"title": "iPhone 16 Pro 512GB Desert Titanium", "price": 1299.0, "store_name": "Amazon", "url": "https://amazon.com"},
    ]
    res = compute_variant_matrix("iPhone 16 Pro", listings, user_currency="USD")
    assert res["has_variants"] is True
    assert res["total_variants_found"] == 3
    assert res["baseline_price"] == 999.0
    # 512GB delta relative to baseline (1299 - 999 = 300)
    v_512 = next(v for v in res["variants"] if "512GB" in v["variant_key"])
    assert v_512["price_delta"] == 300.0
