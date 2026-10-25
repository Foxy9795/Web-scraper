"""A phone's long marketing title ("Breakthrough Battery Life", "A19 Pro Chip") must not be read as a battery accessory or an edition code."""
from app.scraper.entity_matcher import is_exact_entity_match

TARGET = "Apple iPhone 17 Pro (256GB, Cosmic Orange)"


def test_same_phone_with_marketing_words_matches():
    cand = "Apple iPhone 17 Pro 256 GB: 15.93 cm (6.3″) Display with Promotion up to 120Hz, A19 Pro Chip, Breakthrough Battery Life, Cosmic Orange"
    assert is_exact_entity_match(TARGET, cand, "Apple")[1] is True


def test_other_models_sizes_and_batteries_still_rejected():
    for cand in (
        "Apple iPhone 17 Pro Max 256 GB: 17.42 cm (6.9″) Display with Promotion, A19 Pro Chip, Best Battery Life in Any iPhone Ever",
        "Apple iPhone 17 Pro Replacement Battery 4000mAh",
        "Apple iPhone 17 Pro 512 GB Cosmic Orange",
        "Apple iPhone 17e 256 GB: 15.40 cm (6.1″) Super Retina XDR Display, A19 Chip, All-Day Battery Life",
    ):
        assert is_exact_entity_match(TARGET, cand, "Apple")[1] is False, cand


def test_title_differences_name_the_words_and_different_makers_are_flagged():
    from app.services.title_diff import different_brand_heads, title_differences
    a = "ASUS Prime GeForce RTX 5060 Ti 16GB GDDR7 OC Edition Gaming Graphics Card"
    b = "MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS Graphics Card"
    d = title_differences(a, b)
    assert "asus" in d["only_here"] and "msi" in d["only_there"] and "shadow" in d["only_there"]
    assert different_brand_heads(a, b) is True
    assert different_brand_heads("Apple iPhone 17 Pro", "Apple iPhone 17 Pro 256GB") is False
