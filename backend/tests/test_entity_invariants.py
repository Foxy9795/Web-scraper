"""Phase 2: general different-product invariants for the entity matcher (scraper/entity_invariants.py) and two matcher bug fixes."""
import pytest

from app.scraper.entity_invariants import conflict
from app.scraper.entity_matcher import is_exact_entity_match
from tests.fixtures.entity_pairs import PAIRS as TUNED
from tests.fixtures.entity_pairs_fresh import PAIRS as FRESH
from tests.fixtures.entity_pairs_holdout import PAIRS as HOLDOUT


def _verdict(t, c, b):
    return is_exact_entity_match(t, c, b)[1]


# ── corpus guards (regression guards: the rules were tuned on these sets) ─────────────────────────
@pytest.mark.parametrize("name,pairs,min_recall", [("tuned", TUNED, 24), ("holdout-after-fixes", HOLDOUT, 19), ("fresh-after-fixes", FRESH, 14)])
def test_corpus_has_no_false_positives_and_keeps_recall(name, pairs, min_recall):
    false_pos = [(t[:50], c[:50]) for t, c, b, same in pairs if not same and _verdict(t, c, b)]
    recall = sum(1 for t, c, b, same in pairs if same and _verdict(t, c, b))
    assert false_pos == [], f"{name}: wrong products accepted: {false_pos}"
    assert recall >= min_recall, f"{name}: recall {recall} < {min_recall}"


# ── individual rules ──────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("target,candidate,fragment", [
    ("Sony WH-1000XM5 Headphones", "Sony WH-1000XM5 Replacement Ear Pads", "accessory"),
    ("Galaxy S24 Ultra 256GB", "Galaxy S23 Ultra 256GB", "numbers"),
    ("Anker PowerCore 20000mAh Charger", "Anker PowerCore 10000mAh Charger", "numbers"),
    ("Levi's 501 Original Jeans Men's", "Levi's 501 Original Jeans Women's", "audience"),
    ("Apple iPhone 15 128GB", "Apple iPhone 15 Pro 128GB", "variant"),
    ("Logitech Wired Gaming Mouse", "Logitech Wireless Gaming Mouse", "wired"),
    ("Nike Air Force 1 Men's", "Nike Air Force 1 LV8 Men's", "edition code"),
    ("Logitech MX Master 3S Mouse", "Logitech MX Anywhere 3S Mouse", "replaced"),
    ("The Pragmatic Programmer Hardcover", "The Pragmatic Programmer Kindle eBook", "format"),
    ("Herman Miller Aeron Chair Size B", "Herman Miller Aeron Chair Size C", "size"),
    ("Chanel Coco Mademoiselle Eau de Parfum 50ml", "Chanel Coco Mademoiselle Eau de Toilette 50ml", "attribute"),
    ("Sony FE 24-70mm f/2.8 GM II Lens", "Sony FE 24-70mm f/2.8 GM Lens (first generation)", "numbers"),
    ("Garmin Forerunner 265 Watch", "Garmin Forerunner 265S Watch", "edition code"),
    ("ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition", "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 White OC Edition Graphics Card", "board edition"),
])
def test_each_rule_fires_on_its_evidence(target, candidate, fragment):
    reason = conflict(target, candidate, None)
    assert reason is not None and fragment in reason, reason
    assert _verdict(target, candidate, None) is False


@pytest.mark.parametrize("target,candidate", [
    ("Sony WH-1000XM5 Wireless Headphones", "WH-1000XM5 Headphones | Sony"),                       # candidate is merely less descriptive
    ("Western Digital WD Blue SN580 1TB NVMe SSD", "WD Blue SN580 NVMe SSD 1TB M.2 PCIe Gen4"),     # 'digital' is a brand word, not a variant
    ("Nike Vomero 18 Men's Road Running Shoes", "Nike Air Zoom Vomero 18 Running Shoes"),           # 'air' is a product line
    ("AMD Ryzen 7 5800XT Processor", "AMD Ryzen 7 5800 XT Processor"),                              # spacing
    ("KitchenAid Artisan Series 5 Quart Mixer", "KitchenAid Artisan 5-Qt Mixer"),                    # unit spelling
    ("Garmin Forerunner 265 GPS Smartwatch Black", "Garmin Forerunner 265 Smartwatch, Black Bezel and Case"),   # 'Bezel and Case' is not a case
])
def test_harmless_differences_are_not_conflicts(target, candidate):
    assert conflict(target, candidate, None) is None
    assert _verdict(target, candidate, None) is True


# ── bugs found in entity_matcher itself ───────────────────────────────────────────────────────────
def test_a_title_matches_itself_even_with_several_model_codes():
    """are_model_codes_conflicting compared a title's codes with each other ('4ever' vs '4in1'), so identical titles were rejected."""
    t = "Graco 4Ever DLX 4-in-1 Car Seat Fairmont"
    assert is_exact_entity_match(t, t, "Graco") == (is_exact_entity_match(t, t, "Graco")[0], True)
    assert _verdict(t, "Graco 4Ever DLX 4-in-1 Convertible Car Seat, Fairmont", "Graco") is True


def test_plus_ssd_is_not_a_model_code():
    assert _verdict("Samsung 970 EVO Plus 1TB NVMe M.2 SSD", "SAMSUNG 970 EVO Plus SSD 1TB NVMe M.2 Internal Solid State Drive", "Samsung") is True
    assert _verdict("Samsung 970 EVO Plus 1TB NVMe M.2 SSD", "Samsung 980 PRO 1TB NVMe M.2 SSD", "Samsung") is False


def test_laptop_gpu_number_is_not_the_cpu_model():
    """'Ryzen 9, RTX 4060, 2023' used to yield cpu model 4060 / 2023, making the same laptop mismatch itself."""
    a = "Asus ROG Zephyrus G14 GA402 Ryzen 9 RTX 4060 16GB 1TB"
    b = "ASUS ROG Zephyrus G14 (2023) Gaming Laptop, Ryzen 9, RTX 4060, 16GB, 1TB SSD GA402"
    assert _verdict(a, b, "Asus") is True


def test_phone_tier_uses_whole_words():
    """'fe' in 'coffee', 'pro' in 'protein', '+' in 'Fitness + Health' assigned phone tiers to non-phones."""
    assert _verdict("Fitbit Charge 6 Fitness Tracker Obsidian", "Fitbit Charge 6 Advanced Fitness + Health Tracker - Obsidian/Black", "Fitbit") is True
    assert _verdict("Organic Whey Protein Powder Chocolate 2lb", "Organic Whey Protein Powder, Chocolate, 2 lb", None) is True


def test_spec_tokens_are_not_edition_codes():
    """Noise level ("0dB") and interface versions ("HDMI 2.1b", "DisplayPort 2.1b") are specs, not edition codes: the same card listed by two stores matched."""
    short = "ASUS Dual GeForce RTX 5060 Ti OC 16GB GDDR7 Graphics Card"
    long = ("ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition (PCIe 5.0, 16GB GDDR7, DLSS 4, HDMI 2.1b, DisplayPort 2.1b, "
            "2.5-Slot Design, Axial-tech Fan Design, 0dB Technology, and More)")
    assert conflict(short, long) is None
    # a genuinely different card still conflicts (different memory generation / cooler line)
    assert conflict("GIGABYTE GeForce RTX 5060 Ti WINDFORCE 2X OC 16GB GDDR6", "GIGABYTE GeForce RTX 5060 Ti WINDFORCE MAX OC 16GB GDDR7")


def test_conflict_reason_is_explained_in_words():
    from app.scraper.entity_invariants import explain_conflict
    assert explain_conflict(None) is None
    assert "different model numbers" in explain_conflict("different numbers: [2.0] vs [7.0]")
    assert explain_conflict("wired vs wireless") == "One is wired and the other is wireless."
    assert "accessory" in explain_conflict("accessory/condition word only on one side: ['case']")
