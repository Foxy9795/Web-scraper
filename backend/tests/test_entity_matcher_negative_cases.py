"""
PriceHound Gen 6 — Entity Matcher Negative-Case & Exact Discrimination Test Suite.
Verifies that entity_matcher.py strictly rejects similar-but-different products:
- Exact model discrimination (WH-1000XM5 vs WH-CH720N, XM5 vs XM4)
- Condition discrimination (New vs Refurbished, Renewed, Open-Box, Used)
- Storage & RAM capacity discrimination (128GB vs 512GB, 8GB vs 16GB)
- Hardware vs Accessories & Cases (PS5 console vs Controller, AirPods vs Case)
- Camera Body-Only vs Lens Kit Bundles
- Processor / Chip Tier discrimination (M3 vs M3 Pro vs M3 Max, i5 vs i7)
- Phone Sub-Model Tier discrimination (Pixel 8 vs 8a vs 8 Pro, S24 vs S24 Ultra)
"""

import pytest
from app.scraper.entity_matcher import is_exact_entity_match


def test_reject_headphone_submodel_mismatch():
    """Sony WH-1000XM5 flagship must NEVER match mid-tier WH-CH720N or older XM4."""
    target = "Sony WH-1000XM5 Wireless Industry Leading Noise Canceling Headphones"
    ch720n = "Sony WH-CH720N Wireless Noise Canceling Headphones Black"
    xm4 = "Sony WH-1000XM4 Wireless Premium Noise Canceling Headphones"

    score1, is_match1 = is_exact_entity_match(target, ch720n)
    assert not is_match1, f"Failed: WH-1000XM5 incorrectly matched WH-CH720N (Score: {score1})"

    score2, is_match2 = is_exact_entity_match(target, xm4)
    assert not is_match2, f"Failed: WH-1000XM5 incorrectly matched WH-1000XM4 (Score: {score2})"


def test_reject_condition_refurbished_vs_new():
    """Brand new product searches must strictly reject refurbished/renewed listings."""
    target = "Apple iPhone 15 Pro 128GB Black Titanium"
    renewed = "Apple iPhone 15 Pro 128GB Black Titanium (Renewed Premium)"
    refurbished = "Apple iPhone 15 Pro 128GB - Factory Refurbished"
    open_box = "Apple iPhone 15 Pro 128GB Black Titanium - Open Box"

    _, match_renewed = is_exact_entity_match(target, renewed)
    assert not match_renewed, "Failed: New iPhone matched Renewed listing"

    _, match_refurb = is_exact_entity_match(target, refurbished)
    assert not match_refurb, "Failed: New iPhone matched Refurbished listing"

    _, match_openbox = is_exact_entity_match(target, open_box)
    assert not match_openbox, "Failed: New iPhone matched Open-Box listing"


def test_reject_storage_capacity_mismatch():
    """Different storage capacities must not be merged together."""
    target = "Apple iPad Air 11-inch M2 128GB Space Gray"
    cand_512 = "Apple iPad Air 11-inch M2 512GB Space Gray"
    cand_1tb = "Apple iPad Air 11-inch M2 1TB Space Gray"

    _, match_512 = is_exact_entity_match(target, cand_512)
    assert not match_512, "Failed: 128GB iPad matched 512GB iPad"

    _, match_1tb = is_exact_entity_match(target, cand_1tb)
    assert not match_1tb, "Failed: 128GB iPad matched 1TB iPad"


def test_reject_camera_body_only_vs_lens_bundle():
    """Camera Body Only must strictly reject kit bundles that include lenses."""
    target = "Sony Alpha A7 IV Full-Frame Mirrorless Interchangeable Lens Camera (Body Only)"
    lens_kit = "Sony Alpha A7 IV Full-Frame Mirrorless Camera with 28-70mm Lens Kit"

    score, is_match = is_exact_entity_match(target, lens_kit)
    assert not is_match, f"Failed: Camera Body Only matched Lens Kit (Score: {score})"


def test_reject_apple_silicon_chip_tier_mismatch():
    """M3 base chip must never match M3 Pro or M3 Max configurations."""
    m3_base = "Apple MacBook Pro 14-inch M3 Chip 512GB SSD"
    m3_pro = "Apple MacBook Pro 14-inch M3 Pro Chip 512GB SSD"
    m3_max = "Apple MacBook Pro 14-inch M3 Max Chip 1TB SSD"

    _, match_pro = is_exact_entity_match(m3_base, m3_pro)
    assert not match_pro, "Failed: M3 MacBook matched M3 Pro MacBook"

    _, match_max = is_exact_entity_match(m3_base, m3_max)
    assert not match_max, "Failed: M3 MacBook matched M3 Max MacBook"


def test_reject_intel_cpu_tier_mismatch():
    """Core i5 must never match Core i7."""
    i5 = "Intel Core i5-13600K Desktop Processor"
    i7 = "Intel Core i7-13700K Desktop Processor"

    score, is_match = is_exact_entity_match(i5, i7)
    assert not is_match, f"Failed: i5-13600K matched i7-13700K (Score: {score})"


def test_reject_smartphone_submodel_tier_mismatch():
    """Pixel 8 vs 8a vs 8 Pro and Galaxy S24 vs S24 Ultra must be segregated."""
    pixel_8 = "Google Pixel 8 128GB Obsidian"
    pixel_8a = "Google Pixel 8a 128GB Obsidian"
    pixel_8_pro = "Google Pixel 8 Pro 128GB Obsidian"

    _, match_8a = is_exact_entity_match(pixel_8, pixel_8a)
    assert not match_8a, "Failed: Pixel 8 matched Pixel 8a"

    _, match_8_pro = is_exact_entity_match(pixel_8, pixel_8_pro)
    assert not match_8_pro, "Failed: Pixel 8 matched Pixel 8 Pro"

    s24 = "Samsung Galaxy S24 256GB Onyx Black"
    s24_ultra = "Samsung Galaxy S24 Ultra 256GB Titanium Black"
    _, match_ultra = is_exact_entity_match(s24, s24_ultra)
    assert not match_ultra, "Failed: Galaxy S24 matched Galaxy S24 Ultra"


def test_reject_accessories_and_protective_cases():
    """Hardware searches must never match third-party cases, stands, or accessories."""
    airpods = "Apple AirPods Pro (2nd Generation) with MagSafe USB-C"
    case = "Silicone Protective Case Cover with Keychain for Apple AirPods Pro 2"

    score, is_match = is_exact_entity_match(airpods, case)
    assert not is_match, f"Failed: AirPods Pro matched Silicone Case (Score: {score})"

    ps5 = "PlayStation 5 Digital Edition Console"
    controller = "DualSense Wireless Controller for PlayStation 5 - White"
    _, match_controller = is_exact_entity_match(ps5, controller)
    assert not match_controller, "Failed: PS5 Console matched DualSense Controller"


def test_reject_amd_ryzen_suffix_and_model_divergence():
    """AMD Ryzen 5800XT, 5800X3D, and 5800X must strictly reject each other due to large price gaps."""
    xt_5800 = "AMD Ryzen 7 5800XT 8-Core, 16-Thread Unlocked Desktop Processor"
    x3d_5800 = "AMD Ryzen 7 5800X3D 8-core, 16-Thread Desktop Processor with AMD 3D V-Cache Technology"
    x_5800 = "AMD Ryzen 7 5800X 8-Core, 16-Thread Desktop Processor"
    non_x_5800 = "AMD Ryzen 7 5800 Desktop Processor"

    # 5800XT vs 5800X3D must strictly reject
    _, match_xt_x3d = is_exact_entity_match(xt_5800, x3d_5800)
    assert not match_xt_x3d, "Failed: 5800XT matched 5800X3D"

    # 5800XT vs 5800X must strictly reject
    _, match_xt_x = is_exact_entity_match(xt_5800, x_5800)
    assert not match_xt_x, "Failed: 5800XT matched 5800X"

    # 5800X vs 5800X3D (spaced '5800X 3D') must strictly reject
    _, match_x_x3d_spaced = is_exact_entity_match(x_5800, "AMD Ryzen 7 5800X 3D Processor")
    assert not match_x_x3d_spaced, "Failed: 5800X matched 5800X 3D"

    # 5800X vs 5800 (non-X) must strictly reject
    _, match_x_std = is_exact_entity_match(x_5800, non_x_5800)
    assert not match_x_std, "Failed: 5800X matched 5800 non-X"

    # 5700X3D vs 5700X must strictly reject
    _, match_5700 = is_exact_entity_match("AMD Ryzen 7 5700X3D 8-Core Processor", "AMD Ryzen 7 5700X 8-Core Processor")
    assert not match_5700, "Failed: 5700X3D matched 5700X"

    # 7800X3D vs 7700X must strictly reject
    _, match_7800_7700 = is_exact_entity_match("AMD Ryzen 7 7800X3D Processor", "AMD Ryzen 7 7700X Processor")
    assert not match_7800_7700, "Failed: 7800X3D matched 7700X"

    # Valid candidates: Spacing variations on exact models must match
    _, match_xt_spaced = is_exact_entity_match(xt_5800, "AMD Ryzen 7 5800 XT Processor")
    assert match_xt_spaced, "Failed: 5800XT should match 5800 XT (spaced)"

    _, match_x3d_spaced = is_exact_entity_match(x3d_5800, "AMD Ryzen 7 5800X 3D Processor")
    assert match_x3d_spaced, "Failed: 5800X3D should match 5800X 3D (spaced)"


def test_reject_ram_timings_and_generation_divergence():
    """RAM kits must strictly reject conflicting CAS latencies, clock speeds, and DDR generations."""
    target_ram = "Corsair Vengeance RGB DDR5 32GB (2x16GB) 6000MHz CL30 AMD Expo Memory"
    cl36_ram = "Corsair Vengeance RGB DDR5 32GB (2x16GB) 6000MHz CL36 Desktop Memory"
    ddr4_ram = "Corsair Vengeance DDR4 32GB (2x16GB) 3600MHz CL18 Memory"
    speed_5600 = "Corsair Vengeance RGB DDR5 32GB (2x16GB) 5600MHz CL30 Memory"

    # CL30 vs CL36
    _, match_cl = is_exact_entity_match(target_ram, cl36_ram)
    assert not match_cl, "Failed: CL30 RAM matched CL36 RAM"

    # DDR5 vs DDR4
    _, match_ddr = is_exact_entity_match(target_ram, ddr4_ram)
    assert not match_ddr, "Failed: DDR5 RAM matched DDR4 RAM"

    # 6000MHz vs 5600MHz
    _, match_spd = is_exact_entity_match(target_ram, speed_5600)
    assert not match_spd, "Failed: 6000MHz RAM matched 5600MHz RAM"

    # Valid candidate with C30 shorthand
    _, match_valid = is_exact_entity_match(target_ram, "Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz C30 Memory")
    assert match_valid, "Failed: DDR5-6000 CL30 should match C30 shorthand"


def test_reject_gpu_vram_and_suffix_divergence():
    """GPUs must strictly reject different VRAM capacities and tier suffixes."""
    target_5060ti_16g = "NVIDIA GeForce RTX 5060 Ti 16GB Graphics Card"
    cand_5060ti_8g = "NVIDIA GeForce RTX 5060 Ti 8GB Graphics Card"
    cand_5060_non_ti = "NVIDIA GeForce RTX 5060 16GB Graphics Card"

    # 16GB vs 8GB
    _, match_vram = is_exact_entity_match(target_5060ti_16g, cand_5060ti_8g)
    assert not match_vram, "Failed: RTX 5060 Ti 16GB matched 8GB"

    # Ti vs Non-Ti
    _, match_ti = is_exact_entity_match(target_5060ti_16g, cand_5060_non_ti)
    assert not match_ti, "Failed: RTX 5060 Ti matched RTX 5060"

    # RTX 4070 Ti Super vs RTX 4070 Ti
    _, match_super = is_exact_entity_match("ASUS TUF Gaming GeForce RTX 4070 Ti Super 16GB", "ASUS TUF Gaming GeForce RTX 4070 Ti 12GB")
    assert not match_super, "Failed: RTX 4070 Ti Super matched RTX 4070 Ti"

    # RX 7800 XT vs RX 7800
    _, match_rx = is_exact_entity_match("Sapphire Pulse AMD Radeon RX 7800 XT 16GB", "Sapphire Pulse AMD Radeon RX 7800 16GB")
    assert not match_rx, "Failed: RX 7800 XT matched RX 7800"


def test_reject_motherboard_and_tv_model_divergence():
    """Motherboards and TVs with distinct series/chipset tiers must strictly reject."""
    # B650 vs B650E
    _, match_chipset = is_exact_entity_match("ASUS ROG Strix B650-A Gaming WiFi Motherboard", "ASUS ROG Strix B650E-F Gaming WiFi Motherboard")
    assert not match_chipset, "Failed: B650 matched B650E"

    # LG C3 vs C4
    _, match_c4 = is_exact_entity_match("LG C3 Series 65-Inch Class OLED evo 4K TV", "LG C4 Series 65-Inch Class OLED evo 4K TV")
    assert not match_c4, "Failed: LG C3 matched LG C4"

    # LG C3 vs G3
    _, match_g3 = is_exact_entity_match("LG C3 Series 65-Inch Class OLED evo 4K TV", "LG G3 Series 65-Inch Class OLED evo 4K TV")
    assert not match_g3, "Failed: LG C3 matched LG G3"

