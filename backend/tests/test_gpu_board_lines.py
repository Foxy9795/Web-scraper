"""Two board lines of one graphics chip (MSI Shadow vs Ventus, ASUS Prime vs Dual) are different products: different photos, different prices."""
import pytest

from app.scraper.entity_matcher import is_exact_entity_match


@pytest.mark.parametrize("a,b", [
    ("MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS Graphics Card", "MSI GeForce RTX 5060 Ti Ventus 2X OC Plus 16GB GDDR7 Graphics Card"),
    ("ASUS Prime GeForce RTX 5060 Ti 16GB GDDR7", "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7"),
])
def test_different_board_lines_do_not_match(a, b):
    assert is_exact_entity_match(a, b)[1] is False


def test_the_same_board_line_still_matches():
    a = "MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS Graphics Card"
    assert is_exact_entity_match(a, a + " - 16GB")[1] is True


def test_a_dual_fan_marketing_phrase_does_not_hide_a_different_line():
    shadow = "MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS Graphics Card - Dual-Fan Thermal Design (2 x STORMFORCE FAN)"
    ventus = "MSI GeForce RTX 5060 Ti Ventus 2X OC Plus 16GB GDDR7 - Dual-Fan Design"
    assert is_exact_entity_match(shadow, ventus)[1] is False


def test_asus_dual_is_still_a_line_of_its_own():
    assert is_exact_entity_match("ASUS Dual GeForce RTX 5060 Ti 16GB", "ASUS Prime GeForce RTX 5060 Ti 16GB")[1] is False
    assert is_exact_entity_match("ASUS Dual GeForce RTX 5060 Ti 16GB", "ASUS DUAL GeForce RTX 5060 Ti 16GB GDDR7")[1] is True

