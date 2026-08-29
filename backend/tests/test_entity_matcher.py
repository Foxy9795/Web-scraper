import pytest
from app.scraper.entity_matcher import is_exact_entity_match, EntitySignature, are_brands_compatible


def test_series_x_vs_series_s_rejection():
    """Guarantees Walmart & Flipkart Series S listings are strictly rejected for Series X."""
    target = "Xbox Series X - Gaming Console - 1TB SSD - Includes Wireless Controller - 4K Gaming - 120FPS - Carbon Black"
    
    # Conflicting candidates
    assert is_exact_entity_match(target, "Microsoft Xbox Series S 512GB Digital Console", "Microsoft")[1] is False
    assert is_exact_entity_match(target, "Xbox Series S 1TB White", None)[1] is False
    assert is_exact_entity_match(target, "xbox-series-s-console-ssd-512-gb", None)[1] is False
    assert is_exact_entity_match(target, "Xbox Series S Starter Bundle", None)[1] is False

    # Valid candidates
    score, valid = is_exact_entity_match(target, "Xbox Series X 1TB Console (Black)", None)
    assert valid is True
    assert score >= 0.35

    score2, valid2 = is_exact_entity_match(target, "Microsoft Xbox Series X Video Game Console Black", "Microsoft")
    assert valid2 is True
    assert score2 >= 0.35


def test_controller_vs_console_segregation():
    """Guarantees GameStop controllers are never matched with consoles and vice versa."""
    console_target = "Xbox Series X - Gaming Console - 1TB SSD"
    controller_cand1 = "Xbox Wireless Controller – Carbon Black for Xbox Series X|S"
    controller_cand2 = "Microsoft Xbox Wireless Controller - Carbon Black"

    # Consoles must reject accessories
    assert is_exact_entity_match(console_target, controller_cand1, None)[1] is False
    assert is_exact_entity_match(console_target, controller_cand2, "Microsoft")[1] is False
    assert is_exact_entity_match(console_target, "Xbox Series X Controller Charging Station", None)[1] is False
    assert is_exact_entity_match(console_target, "DualSense Wireless Controller for PS5", "Sony")[1] is False

    # Accessories must reject consoles
    controller_target = "Xbox Wireless Controller – Carbon Black"
    assert is_exact_entity_match(controller_target, console_target, None)[1] is False
    assert is_exact_entity_match(controller_target, "Microsoft Xbox Series X 1TB Console", "Microsoft")[1] is False

    # Accessories must match authentic accessories
    score, valid = is_exact_entity_match(controller_target, "Microsoft Xbox Wireless Controller - Carbon Black for Xbox Series X", "Microsoft")
    assert valid is True
    assert score >= 0.35


def test_gpu_model_and_vram_invariants():
    """Guarantees RTX 3060 12GB rejects 8GB, 3050, 3060 Ti, and 4060."""
    target = "MSI GeForce RTX 3060 Ventus 2X 12G OC Graphic Card"

    assert is_exact_entity_match(target, "MSI GeForce RTX 3060 Ventus 2X 8G OC Graphic Card", "MSI")[1] is False
    assert is_exact_entity_match(target, "MSI GeForce RTX 3060 Ti Gaming X 8G Graphic Card", "MSI")[1] is False
    assert is_exact_entity_match(target, "MSI GeForce RTX 3050 Ventus 2X 8G OC Graphic Card", "MSI")[1] is False
    assert is_exact_entity_match(target, "MSI GeForce RTX 4060 Ventus 2X 8G OC Graphic Card", "MSI")[1] is False

    score, valid = is_exact_entity_match(target, "MSI RTX 3060 Ventus 2X 12GB OC GDDR6", "MSI")
    assert valid is True
    assert score >= 0.35


def test_brand_ecosystem_compatibility():
    """Tests Microsoft <-> Xbox, Sony <-> PlayStation, and cross-brand rejections."""
    target = "Microsoft Xbox Series X Console"
    cand_xbox = "Xbox Series X 1TB Console"
    cand_ps5 = "Sony PlayStation 5 Console"

    # Microsoft matches Xbox
    assert is_exact_entity_match(target, cand_xbox, "Microsoft")[1] is True
    # Microsoft Xbox rejects Sony PS5
    assert is_exact_entity_match(target, cand_ps5, "Microsoft")[1] is False

    # Nike Vomero matches Vomero and rejects Puma Nitro
    shoe_target = "Nike Vomero 18 Men's Road Running Shoes"
    assert is_exact_entity_match(shoe_target, "Nike Air Zoom Vomero 18 Running Shoes", "Nike")[1] is True
    assert is_exact_entity_match(shoe_target, "Puma ForeverRun Nitro Running Shoes", "Nike")[1] is False
